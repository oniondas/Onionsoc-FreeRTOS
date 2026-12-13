# Onionsoc-FreeRTOS

FreeRTOS running on [OnionSoC](https://github.com/oniondas/Onion-SOC), a RISC-V
microcontroller designed from scratch (RV32IM + Zba/Zbb, 5-stage pipeline,
caches, a CLIC interrupt controller, and a PMU with sleep and stop modes).

This README is also a walk-through of **how an RTOS port is built**. Each part
is short and shows the real code, and the figures show what happens inside
the chip. If you know C and roughly what an interrupt is, you can follow it.
At the end you should be able to write a port for a chip of your own.

The FreeRTOS kernel (V11.3.3, MIT) is used unmodified. Everything else here,
including the port, the task-aware drivers, the demo, the benchmarks and the
tests, was written for this chip. All of it runs on the full SoC RTL in
simulation, and on a real Arty A7 FPGA board, where the cycle counts match a
simulation of the same binary
([docs/BOARD.md](docs/BOARD.md)).

| Contents | |
|---|---|
| [1. The big picture](#1-the-big-picture) | which layer does what |
| [2. What a port has to provide](#2-what-a-port-has-to-provide) | the contract with the kernel |
| [3. The task frame](#3-the-task-frame) | where a sleeping task's registers live |
| [4. Starting the first task](#4-starting-the-first-task) | the "fake interrupt return" trick |
| [5. The context switch](#5-the-context-switch) | one interrupt does all switching |
| [6. Critical sections without disabling interrupts](#6-critical-sections-without-disabling-interrupts) | CLIC levels and thresholds |
| [7. An interrupt stack for free](#7-an-interrupt-stack-for-free) | `mscratchcswl` |
| [8. From an interrupt to a task](#8-from-an-interrupt-to-a-task) | how a driver wakes a task |
| [9. The tick and tickless idle](#9-the-tick-and-tickless-idle) | timekeeping, and sleeping safely |
| [10. Results](#10-results) | measured on the RTL |
| [11. Lessons and traps](#11-lessons-and-traps) | the bugs this port ran into |
| [12. Build, run, read further](#12-build-run-read-further) | |

---

## 1. The big picture

<p align="center"><img src="docs/figures/layers.svg" width="860" alt="Software layers: tasks, rtos_drv, kernel, port, driver layer, hardware"></p>

An RTOS lets you write firmware as several independent loops called **tasks**.
Each task runs as if it had the CPU to itself and blocks while it waits for
something. The kernel decides which task runs next.

The kernel cannot do this on its own, because it is portable C and knows
nothing about this chip. Three pieces connect it to the hardware:

* **The port** (`port/`, about 1 KB of code) is the only chip-specific part of
  the RTOS. It saves and restores registers, takes the timer interrupt, and
  masks interrupts.
* **The task-aware drivers** (`lib/rtos_drv.c`) turn the chip's asynchronous
  drivers into blocking calls. `rtos_i2c_transfer()` puts the calling task to
  sleep and wakes it when the transfer is done.
* **The OnionSoC driver layer** (the `soc/` submodule) talks to the registers.
  It knows nothing about the RTOS.

Tasks only ever call the kernel and `rtos_drv`. They never touch a register.

## 2. What a port has to provide

FreeRTOS asks the port for a small set of functions and macros. This is the
whole contract, with where each one lives here:

| The kernel needs | Why | Here |
|---|---|---|
| `pxPortInitialiseStack()` | build a new task's first frame so it can be "resumed" | [port.c](port/port.c) |
| `xPortStartScheduler()` | set up the tick and the switch interrupt, then jump into the first task | [port.c](port/port.c), [portasm.S](port/portasm.S) |
| `portYIELD()` | switch to another task now | `vPortYield()` → CLIC ID 31 |
| `portYIELD_FROM_ISR()` | switch when the interrupt returns | pend CLIC ID 31 |
| `portENTER_CRITICAL()` / `EXIT` | stop interrupts that call the kernel | raise `mintthresh` |
| `portSET_INTERRUPT_MASK_FROM_ISR()` | the same, from inside an interrupt | raise `mintthresh`, return the old value |
| a tick interrupt calling `xTaskIncrementTick()` | timeouts, delays, time slicing | machine timer, `port_tick_isr()` |
| `portSUPPRESS_TICKS_AND_SLEEP()` (optional) | sleep through idle ticks | `vPortSuppressTicksAndSleep()` |
| `portGET_HIGHEST_PRIORITY()` (optional) | pick the next task in O(1) | `31 - clz(bitmap)`, one Zbb instruction |
| types, stack direction, alignment | | [portmacro.h](port/portmacro.h) |

The rest of this README goes through these one by one.

## 3. The task frame

A task that is not running is just memory: its stack, plus a block of saved
registers called its **frame**. Switching tasks means saving the frame of the
task that stops and loading the frame of the task that starts.

<p align="center"><img src="docs/figures/frame.svg" width="860" alt="128-byte task frame on the task stack, pointed to by the TCB"></p>

Every frame on this port has the same 128-byte layout. The design choices are:

* **28 registers, not 31.** `x0` is always zero. `gp` and `tp` hold the same
  value in every task, so saving them would waste 8 bytes and 4 instructions.
* **`mepc` and `mcause` are part of the frame.** `mepc` is where the task
  resumes. `mcause` matters because of the CLIC: its `mpil`, `mpie` and `mpp`
  fields are what `mret` uses to restore the interrupt level, the interrupt
  enable and the privilege mode. A task that was preempted must get those back
  exactly.
* **Two pad words.** These bring the frame to 32 words, so `sp` stays 16-byte
  aligned as the RISC-V calling convention requires.
* **The frame's address goes in the first word of the TCB** (`pxTopOfStack`).
  The assembly can find it with two loads: `lw t0, pxCurrentTCB; lw sp, 0(t0)`.

A brand-new task has never run, so the port builds a frame that looks as if
the task had been interrupted just before its first instruction:

```c
StackType_t *pxPortInitialiseStack(StackType_t *top, TaskFunction_t code, void *params) {
    StackType_t *sp = (StackType_t *)((uint32_t)(top + 1) & ~15u) - FRAME_WORDS;
    for (int i = 0; i < FRAME_WORDS; i++) sp[i] = 0;
    sp[F_MEPC]   = (StackType_t)code;              // "resume" at the task function
    sp[F_MCAUSE] = (3u << 28) | (1u << 27);        // mpp = M, mpie = 1, mpil = 0
    sp[F_X(1)]   = (StackType_t)prvTaskExitError;  // ra: a task must never return
    sp[F_X(10)]  = (StackType_t)params;            // a0: the task's argument
    return sp;
}
```

## 4. Starting the first task

There is no instruction that says "start a task". The trick is to load a
frame and execute `mret`, the return-from-interrupt instruction. `mret`
jumps to `mepc` and restores the level and interrupt enable from `mcause`.
After it, the CPU is running the first task at level 0 with interrupts on,
exactly as if it were returning to a task it had interrupted.

```asm
xPortStartFirstTask:
    csrci mstatus, 8             # MIE off while sp points at a half-loaded frame
    csrw  mintthresh, zero
    lw    t0, pxCurrentTCB
    lw    sp, 0(t0)              # sp = the task's frame
.Lrestore:                       # shared with the context switch
    lw    t0, 0(sp)
    lw    t1, 4(sp)
    csrw  mepc, t0
    csrw  mcause, t1             # mpil = 0, mpie = 1: level 0, MIE on after mret
    lw    x1, 8(sp)
    ...                          # x5 .. x31
    addi  sp, sp, 128
    mret
```

Before this, `xPortStartScheduler()` points `mscratch` at the interrupt stack
(see part 7), installs the port's trap entry, attaches the switch interrupt
and the tick, and arms the first tick.

## 5. The context switch

This is the heart of the port. There is a single rule: **all switching happens
in one interrupt handler, `freertos_yield_isr`, which runs at the lowest CLIC
level (1).**

<p align="center"><img src="docs/figures/switch.svg" width="860" alt="Context switch step by step"></p>

Why do it this way, instead of switching wherever the kernel asks?

* **Every frame then describes a task, never an interrupt.** Level 1 is the
  lowest interrupt level, so the CLIC only takes it when no other handler is
  running. The registers it saves therefore always belong to a task.
* **Interrupts don't switch, they ask.** A driver interrupt that wakes a task
  only sets the pending bit of CLIC ID 31 and returns. If five interrupts wake
  five tasks in a burst, there is still one switch at the end, after the last
  of them returns. Cortex-M ports use the same scheme with PendSV. A plain
  RISC-V CLINT can't do it, because it has no levels; the CLIC can.
* **Tasks use the same path.** `portYIELD()` from a task pends the same
  interrupt, so there is one save routine and one restore routine to get right.

The handler itself:

```asm
freertos_yield_isr:              # hardware vectored, level 1
    addi  sp, sp, -128           # frame on the old task's own stack
    sw    x1, 8(sp)
    ...                          # x5 .. x31
    csrr  t0, mepc
    csrr  t1, mcause
    sw    t0, 0(sp)
    sw    t1, 4(sp)
    lw    t0, pxCurrentTCB
    sw    sp, 0(t0)              # pxCurrentTCB->pxTopOfStack = sp

    li    t0, KERNEL_THRESH      # mask levels 1-4 only ...
    csrw  mintthresh, t0
    csrsi mstatus, 8             # ... so levels 5-7 can still interrupt the switch
    call  vTaskSwitchContext     # kernel sets pxCurrentTCB to the next task
    csrci mstatus, 8
    csrw  mintthresh, zero
    lw    t0, pxCurrentTCB
    lw    sp, 0(t0)
    j     .Lrestore              # pop the new task's frame and mret (part 4)
```

There is one subtle part. Pending the interrupt is a store to a CLIC register,
and the CPU takes the interrupt a few cycles later. FreeRTOS assumes the switch
has already happened when `portYIELD()` returns. So `vPortYield()` waits for
the pending bit to clear, which happens when the switch is taken:

```c
void vPortYield(void) {
    portCLIC_IP(portYIELD_ID) = 1;
    if (uxPortCriticalNesting == 0 && !xPortIsInsideInterrupt() && (csr_read(mstatus) & MSTATUS_MIE))
        while (portCLIC_IP(portYIELD_ID) & 1) { }    // returns only after we are switched back in
}
```

Inside a critical section or an interrupt the switch cannot be taken yet. There
the bit stays pending, and the switch runs as soon as it can: when the threshold
drops back to 0 or the last interrupt returns. That is exactly the behaviour
the kernel expects.

## 6. Critical sections without disabling interrupts

The kernel's lists of tasks must not be changed by an interrupt while a task is
part-way through changing them. The textbook answer is to turn interrupts off
(`mstatus.MIE = 0`), and that is what the stock RISC-V port does. It works,
but it delays *every* interrupt, including ones that have nothing to do with
the kernel.

<p align="center"><img src="docs/figures/levels.svg" width="860" alt="CLIC levels 0-7 and the threshold a critical section sets"></p>

The CLIC has 8 levels and a threshold register, `mintthresh`. It takes an
interrupt only if the interrupt's level is above both the current level and
the threshold. So this port splits the levels:

* **Levels 1-4 belong to the kernel.** Their handlers may call `...FromISR()`
  functions. A critical section sets `mintthresh` to level 4, which masks them.
* **Levels 5-7 are never masked by the kernel.** They must not call FreeRTOS,
  but their latency does not depend on what the kernel is doing.

```c
static inline uint32_t ulPortRaiseThreshold(void) {           // portmacro.h
    uint32_t old;
    __asm__ volatile("csrrw %0, 0x347, %1" : "=r"(old)          // one instruction,
                     : "r"(portLEVEL_TO_THRESH(configKERNEL_MAX_LEVEL)) : "memory");
    return old;                                                 // no read-modify-write race
}
void vPortEnterCritical(void) { ulPortRaiseThreshold(); uxPortCriticalNesting++; }
void vPortExitCritical(void)  { if (--uxPortCriticalNesting == 0) vPortSetThreshold(0); }
```

**The maths.** The CLIC compares 8-bit levels. With `cliccfg.mnlbits = 8` all
three implemented bits are level bits, and the unimplemented low bits read as
1. Level L is therefore `(L << 5) | 0x1F`, and level 4 is `0x9F`.

**Why one global nesting count is enough.** A switch only happens in the
level-1 interrupt, which a critical section masks. No task can be switched out
while the count is above 0, so the count never needs saving per task.

**Measured.** A level-7 interrupt that arrives during a long critical section
starts in **20 cycles**. With interrupts disabled instead it waited
**2 017 cycles**.

## 7. An interrupt stack for free

If interrupts ran on whatever task stack they landed on, every task stack would
need room for the deepest interrupt nesting: 6 tasks × (frames for levels 2-7).
The usual fix is for the trap entry to switch to a separate stack, which costs
several instructions and a branch.

The CLIC has a CSR made for this, `mscratchcswl`. A `csrrw sp, mscratchcswl, sp`
swaps `sp` with `mscratch` **only if the trap moved the CPU between level 0 and
a non-zero level**. In other words, it swaps exactly when an interrupt lands on
a task:

```asm
freertos_common_entry:
    csrrw sp, mscratchcswl, sp   # task -> interrupt stack (nested: no swap)
    ...                          # save, then claim interrupts with mnxti in a loop
    csrrw sp, mscratchcswl, sp   # back to the task's stack
    mret
```

A nested interrupt (level 2 → 5) or an exception (level unchanged) doesn't swap
and keeps the stack it found. As a result task stacks never hold interrupt
frames, and the 1 KB interrupt stack is sized once for the whole system.

## 8. From an interrupt to a task

This is what makes an RTOS useful: a task waits for hardware without spinning.

<p align="center"><img src="docs/figures/isr_path.svg" width="860" alt="Path from an I2C interrupt to the waiting sensor task"></p>

The driver layer already has asynchronous calls with a completion callback.
`rtos_drv` adds three things around them: a mutex so that two tasks can't use
the bus at once, a callback that notifies the waiting task, and a blocking wait.

```c
static void wake_cb(void *arg, drv_err_t status) {        // runs in the interrupt
    wait_t *w = arg;
    BaseType_t woke = pdFALSE;
    w->status = status;
    vTaskNotifyGiveIndexedFromISR(w->task, RTOS_DRV_NOTIFY_INDEX, &woke);
    portYIELD_FROM_ISR(woke);                             // pend CLIC ID 31 if needed
}

drv_err_t rtos_i2c_transfer(uint8_t addr, const uint8_t *w, size_t nw, uint8_t *r, size_t nr) {
    wait_t wt = { xTaskGetCurrentTaskHandle(), DRV_OK };
    xSemaphoreTake(i2c_mtx, portMAX_DELAY);               // one task on the bus at a time
    drv_err_t e = i2c_transfer_async(addr, w, nw, r, nr, wake_cb, &wt, RTOS_LVL_I2C);
    if (e == DRV_OK) {
        ulTaskNotifyTakeIndexed(RTOS_DRV_NOTIFY_INDEX, pdTRUE, portMAX_DELAY);   // sleep here
        e = wt.status;
    }
    xSemaphoreGive(i2c_mtx);
    return e;
}
```

Two details are worth knowing:

* **Task notifications, not semaphores.** A notification is a counter inside
  the TCB, so nothing extra is allocated and a give from an interrupt is cheap.
  Index 1 is used so that it never collides with notifications the
  application uses on index 0.
* **The wait record lives on the task's stack.** That is safe because the task
  cannot return from the function until the callback has run.

## 9. The tick and tickless idle

**The tick.** `mtime` counts core clocks, so one 1 ms tick is
P = 100 MHz / 1 kHz = **100 000 clocks**. Each tick sets the next compare
value to `next += P`, *not* `now + P`. Interrupt latency then never adds up,
and the tick is as accurate as the crystal. The handler costs about
150 cycles, which is **0.15 %** of the CPU.

**Tickless idle.** With a plain tick, an idle chip still wakes 1 000 times a
second only to find nothing to do. When the kernel knows the next task is due
in N ticks, the port sleeps through all of them:

<p align="center"><img src="docs/figures/tickless.svg" width="860" alt="Ticking idle versus tickless idle timelines"></p>

```c
void vPortSuppressTicksAndSleep(TickType_t want) {
    irq_global_disable();                            // MIE off; WFI still wakes on pending
    if (eTaskConfirmSleepModeStatus() == eAbortSleep) { irq_global_enable(); return; }
    uint32_t n = want > MAX_IDLE_TICKS ? MAX_IDLE_TICKS : want;
    uint64_t d0 = next_tick;                         // the tick already armed
    set_cmp(d0 + (uint64_t)(n - 1u) * TICK_PERIOD);  // wake at the last idle tick
    if (port_stop_ok()) pmu_stop(); else wfi();      // stop: clocks off for bus, SRAM, caches
    uint64_t t = timer_now();
    uint32_t c = (t >= d0) ? (uint32_t)(t - d0) / TICK_PERIOD + 1u : 0;   // ticks really passed
    if (c > n) c = n;
    next_tick = d0 + (uint64_t)c * TICK_PERIOD;
    set_cmp(next_tick);
    if (c) vTaskStepTick(c);
    irq_global_enable();                             // whatever woke us runs now
}
```

* **Anything can end the sleep early**, for example a button press. The formula
  `c = floor((t - d0) / P) + 1` counts the ticks that really passed, so kernel
  time stays correct whatever the reason for waking.
* **Stop vs sleep.** PMU stop also clocks off peripherals that cannot wake the
  chip, so `port_stop_ok()` only allows it when no DMA, I2C or SPI transfer is
  in flight. Otherwise the port uses plain `WFI`, which stops the core only.
* **Overflow bound.** The division is 32-bit, so N·P must stay below 2³¹.
  That gives N ≤ 21 473 ticks, about 21 s at 1 kHz.

Measured over 70 ms with one task due every 10 ms, ticking idle woke 70 times
and tickless idle woke 7 times. The stop domain was clocked off 99.7 % of the
time.

## 10. Results

RTL simulation of the full SoC at 100 MHz, release build. The board run
([docs/BOARD.md](docs/BOARD.md)) gives the same cycle counts for the same
binary.

| Measurement | Cycles |
|---|---:|
| `taskYIELD()` between two tasks | 220 |
| give a notification → higher-priority task running | 540 |
| give a semaphore → higher-priority task running | 515 |
| interrupt pended → waiting task running | 640-770 |
| level-7 interrupt during a kernel critical section | 20 (2 017 with MIE off) |
| tick interrupt | ~150 (0.15 % of the CPU) |
| button pin → task output on pin, demo, cold caches | 1 450-1 950 |

| Size (release) | Bytes |
|---|---:|
| whole demo, code | 22 532 |
| FreeRTOS kernel, code | 9 692 |
| this port, code | 980 |
| heap peak, six tasks | 7 088 |

The demo runs six tasks: a UART shell, an I2C sensor reader, a monitor fed by
a queue, a DMA copier, a GPIO button handler at the highest priority, and an
LED blinker at the lowest. Every number, with how it was measured, is in
[docs/RESULTS.md](docs/RESULTS.md).

**The honest weak spot.** About a third of the cycles of a context switch are
D-cache conflict misses. OnionSoC v2.2 has a 4 KB direct-mapped D-cache, and
two tasks' stacks or TCBs that map to the same lines evict each other on every
switch. Moving code around changes switch latency by up to 40 %. Better port
code can't fix this; the hardware has to change (a 2-way D-cache, plus Zicbom
cache maintenance so DMA doesn't need a full `FENCE.I`).

## 11. Lessons and traps

These are the problems this port actually hit. Most of them apply to any port.

1. **`portYIELD()` must be synchronous.** Pending a software interrupt takes
   effect a few cycles later. Without the wait loop in `vPortYield()`, a task
   ran on past its yield and the alternation test failed.
2. **Create tasks that must start together with the scheduler suspended.**
   Otherwise the first one runs before the second exists.
3. **The CLIC fetches its vector table through the I-cache.** After writing a
   vector entry, run `FENCE.I`, or the old handler address can still be used.
4. **The threshold also gates wake-up from `WFI`.** A pending interrupt only
   wakes the core if its level is above `max(level, mintthresh)`. Tickless idle
   therefore masks with `MIE`, not the threshold. With MIE off, `WFI` still
   wakes on a pending interrupt, and the interrupt is taken right after
   `irq_global_enable()`.
5. **`mcycle` stops while the core sleeps.** Run-time statistics based on it
   undercount badly. They use `mtime`, which keeps running.
6. **Check `mcause` layout on a CLIC.** `mpil` (bits 23:16) and `mpie` (bit 27)
   live in `mcause`, not only in `mstatus`. A port written for a CLINT that
   skips saving `mcause` returns tasks at the wrong level.
7. **Unused code is big.** The first build had 46 KB of code and, with the
   heap and stacks, did not fit in the 64 KB SRAM.
   `-ffunction-sections -fdata-sections -Wl,--gc-sections`, plus removing a
   single 64-bit division (which pulled in `__divdi3`), brought it to 23 KB.
8. **Simulation speed matters for RTOS tests.** Timeouts and ticks need
   millions of cycles. Driving the clock from Python ran at about 15 000
   cycles/s. A clock inside the SystemVerilog testbench (`--timing`) runs about
   10 times faster.

**FreeRTOS or your own kernel?** For a real product, use FreeRTOS: it is tested,
documented, and recognised, and this port shows that the chip-specific part is
only about 1 KB. Writing your own scheduler teaches you the same lessons as a
port does, and it is a good exercise. It is not a better result.

## 12. Build, run, read further

Requirements: `riscv64-unknown-elf-gcc`, Verilator 5.0 or newer, and Python 3
with cocotb 1.9 (cocotb 2.x does not work with Verilator 5.0).

```sh
git clone --recurse-submodules https://github.com/oniondas/Onionsoc-FreeRTOS.git
cd Onionsoc-FreeRTOS
make -C apps/rtosdemo            # debug build;  make -C apps/rtosdemo release
python3 tb/run.py                # bench (debug + release) and demo on the full SoC, ~9 min
python3 scripts/rtos_size.py apps/rtosdemo
python3 docs/figures/figures.py  # regenerate the figures in this README
```

```
port/        the port: portmacro.h, port.c, portasm.S          <- start here
config/      FreeRTOSConfig.h (debug and -DRTOS_RELEASE builds)
lib/         rtos_drv (task-aware UART, I2C, SPI, DMA, GPIO), hooks
include/     string.h / stdlib.h shims (the firmware is built without a C library)
apps/        rtosdemo (six tasks), rtosbench (measurements)
tb/          cocotb tests on the full SoC (Verilator)
scripts/     rtos_size.py: code and RAM per component
docs/        README.md (design detail), RESULTS.md (all measurements), figures/
soc/         submodule: OnionSoC (RTL, start-up code, driver layer, testbench)
kernel/      submodule: FreeRTOS-Kernel V11.3.3
rtos.mk      include from an application Makefile
```

**Suggested reading order:** `port/portmacro.h`, then `port/port.c`, then
`port/portasm.S`, then `lib/rtos_drv.c`, then `apps/rtosdemo/main.c`. The
comments in each file explain the reasoning line by line.

**Further reading**

* [FreeRTOS porting guide](https://www.freertos.org/Documentation/02-Kernel/03-Supported-devices/01-FreeRTOS-porting-guide)
* [Using FreeRTOS on RISC-V](https://www.freertos.org/Using-FreeRTOS-on-RISC-V) (the stock port this one departs from)
* [RISC-V CLIC specification](https://github.com/riscv/riscv-fast-interrupt) (draft; OnionSoC implements a subset)
* [OnionSoC](https://github.com/oniondas/Onion-SOC): the chip, its RTL and its driver layer
* [*Mastering the FreeRTOS Real Time Kernel*](https://www.freertos.org/Documentation/02-Kernel/07-Books-and-manual/01-RTOS_book), R. Barry (free)

## Licence

Apache-2.0 (this repository). The FreeRTOS kernel in `kernel/` is MIT
licensed by its authors.
