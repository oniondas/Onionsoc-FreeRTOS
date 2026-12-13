# Onionsoc-FreeRTOS

FreeRTOS on [OnionSoC](https://github.com/oniondas/Onion-SOC), a RISC-V
microcontroller designed from scratch (RV32IM + Zba/Zbb, 5-stage pipeline,
caches, CLIC interrupt controller, PMU with sleep and stop modes).

This repository holds the firmware side: a FreeRTOS port written for the
OnionSoC v2.2 CLIC, blocking task-aware wrappers around the OnionSoC driver
layer, a six-task demo, a measurement suite, and tests that run it all on the
full SoC RTL in simulation. The FreeRTOS kernel (V11.3.3, MIT) is used
unmodified.

## What the port does

* **Context switch in one place**: a software interrupt at the lowest CLIC
  level, so a switch always saves a task and never an interrupt frame (the
  Cortex-M PendSV scheme).
* **Critical sections raise the CLIC threshold** (`mintthresh`) instead of
  disabling interrupts. Levels 5-7 are never delayed by the kernel: 20-cycle
  latency inside a critical section, against 2 017 with interrupts off.
* **Interrupts run on their own stack**, switched by the CLIC's `mscratchcswl`
  in one instruction, so task stacks need no room for interrupt nesting.
* **Drift-free tick** from the machine timer, and **tickless idle** that drops
  into PMU stop (bus, memories and peripherals clocked off) when no transfer is
  in flight: 7 wake-ups instead of 70 over a 70 ms test.

## Results (RTL simulation, 100 MHz)

| | cycles |
|---|---:|
| task switch (`taskYIELD`) | 220 |
| notify → higher-priority task running | 540 |
| interrupt → waiting task | 640-770 |
| level-7 interrupt inside a kernel critical section | 20 |
| tick cost | ~150 (0.15 % of the CPU at 1 kHz) |

The demo is 22.5 KB of code (kernel 9.7 KB, port under 1 KB) and peaks at 7 KB
of heap. About a third of the switch cost is D-cache conflict misses in the
4 KB direct-mapped cache; the measurements show it and explain why
([docs/RESULTS.md](docs/RESULTS.md)).

## Layout

```
port/        the OnionSoC port: portmacro.h, port.c, portasm.S
config/      FreeRTOSConfig.h (debug and -DRTOS_RELEASE builds)
lib/         rtos_drv (task-aware UART, I2C, SPI, DMA, GPIO), hooks
include/     string.h / stdlib.h shims (firmware is built without a C library)
apps/        rtosdemo (six tasks), rtosbench (measurements)
tb/          cocotb tests on the full SoC (Verilator)
scripts/     rtos_size.py: code and RAM per component
docs/        README.md (design, with the reasoning and maths), RESULTS.md
soc/         submodule: OnionSoC (RTL, start-up code, driver layer, testbench)
kernel/      submodule: FreeRTOS-Kernel V11.3.3
rtos.mk      include from an application Makefile
```

## Build and run

Requirements: `riscv64-unknown-elf-gcc`, Verilator 5.0 or newer, Python 3 with
cocotb 1.9.

```sh
git clone --recurse-submodules https://github.com/oniondas/Onionsoc-FreeRTOS.git
cd Onionsoc-FreeRTOS
make -C apps/rtosdemo            # debug build;  make -C apps/rtosdemo release
python3 tb/run.py                # bench (debug + release) and demo on the full SoC, ~9 min
python3 scripts/rtos_size.py apps/rtosdemo
```

## Licence

Apache-2.0 (this repository). The FreeRTOS kernel in `kernel/` is MIT
licensed by its authors.
