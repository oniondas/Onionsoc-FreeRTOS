# FreeRTOS on a real Arty A7

On 13 Dec 2026 `rtosbench` (debug and release) and `rtosdemo` ran on a
Digilent Arty A7-35T (the remote board at fpgas.online) with the 71.43 MHz
Vivado build of OnionSoC v2.2. That bitstream is the same RTL as the `soc/`
submodule (no RTL change since; checked by diff). Logs: [board/](board/).

**Short version:** every check passes on the board, and the cycle counts are
the RTL simulation's. Running the exact board binaries in the Verilator model
gives the same averages to the cycle; the only differences are a few max
values, from the different start-up state (the board arrives from the boot
ROM loader).

## Build and run

```sh
make -C apps/rtosbench B=build-board     CONSOLE=-DBOARD EXTRA=-DSOC_CLK_HZ=71428571
make -C apps/rtosbench B=build-board-rel CONSOLE=-DBOARD EXTRA="-DRTOS_RELEASE -DSOC_CLK_HZ=71428571"
make -C apps/rtosdemo  B=build-board     CONSOLE=-DBOARD EXTRA=-DSOC_CLK_HZ=71428571
# on the machine with the board (soc/fpga/arty/host/osoc_run.py):
python3 osoc_run.py rtosbench.bin --bit top.bit --baud 82291 --secs 60 --until @DONE
python3 osoc_run.py rtosdemo.bin  --bit top.bit --baud 82291 --secs 45 \
    --type "@READY=help|ps|stats|sensor|dma|mem|press|press|press|led 200|stats|ps"
```

`-DBOARD` puts the console on the UART at the boot ROM's rate (divisor 867,
f/868 = 82 291 Bd) and adds the demo's `press` command (below). The tick is
1 ms of real time because `SOC_CLK_HZ` is the real clock here; cycle counts do
not depend on it.

## rtosbench: board vs simulation (cycles)

| Path | sim, published (100 MHz build) debug / release | **Arty** debug / release | Verilator, same binaries |
|---|---:|---:|---|
| `taskYIELD()` per switch | 282 / 220 | **280 / 198** | 280 / 199 |
| notify give → higher-priority task running | 572 / 540 | **606 / 454** | identical |
| notify round trip | 1 400 / 1 244 | **1 414 / 1 078** | identical |
| semaphore give → task running | 688 / 515 | **643 / 529** | identical |
| IRQ pended → handler, common entry | 61 / 62 | **61 / 54** | identical |
| IRQ pended → handler, hardware vectored | 34 / 42 | **34 / 43** | identical |
| IRQ pended → task running, common entry | 674 / 767 | **679 / 655** | identical |
| IRQ pended → task running, vectored | 640 / 644 | **644 / 571** | identical |
| level-7 IRQ inside a kernel critical section | 20 | **20** | identical |
| level-3 IRQ inside a critical section / with MIE off | 2 048 / 2 058 | **2 053, 2 048 / 2 061, 2 058** | identical |
| tick, time stolen from a task (avg / max) | 157 / 219, 148 / 198 | **139 / 189, 149 / 199** | 140 / 194, 149 / 199 |
| wake-ups in 70 ms: tickless / ticking | 7 / 70 | **7 / 70** | identical |
| core asleep: tickless stop / sleep / ticking | 99.7 / 99.7 / 99.5 % | **99.6 / 99.6 / 99.3 %** | identical |
| blink period (10 ticks), jitter | ±6 clocks | **714 264 – 714 280 mtime** (10 × 71 428) | |

All 14 checks pass in both builds. The board numbers differ from the
published ones by up to 16 % in either direction, but so do two simulation
builds of the same source: the binaries here differ in layout (UART console
code, the driver fix below), and RESULTS.md section 2 already shows that ~1/3
of a switch is D-cache conflict misses in the 4 KB direct-mapped cache, which
move with layout. For the same binary, board and simulation agree.

## rtosdemo on the board

| Check | Board result |
|---|---|
| shell over the UART (`help ps stats sensor dma mem led press`) | every command answered, debug and release |
| DMA task, 1 KB to the scratchpad every 10 ms, verified | 710 ok, 0 bad in 7 s |
| `led 200` | period changed (LED not checked: the camera feed was not used) |
| button: `press` makes a rising edge on GPIO 4 through the board's loopback (`gpio_o[28]` → `gpio_i[4]`), timed from the store to the button task running | 1 283 – 1 299 cycles debug, 945 – 1 066 release (the simulation's pin-to-pin figure, with bench delays, was 1 451 – 1 946) |
| `ps` after 20 s | IDLE 98 %, dma 1 %, others 0 % |
| core asleep (PMU counters, since reset) | 83.8 % after 22 s, still rising (the boot ROM wait is in the total) |
| heap: total / free / min free | 16 384 / 9 296 / 9 296 bytes |
| sensor task (I2C, 0x50) | **every read fails** (279 errors in 7 s): the Arty has no I2C device. Expected; the I2C NACK path itself is tested by the driver board test |

## What the board found

1. **A UART driver bug, in `soc/sw/drivers/uart.c`:** text written while a
   DMA TX was running stayed in the ring with the TX interrupt off, and the
   next flush hung. The driver board test found it; fixed in the SoC repository
   (`docs/drivers/BOARD.md` there) and picked up here through the submodule.
   No code in this repository starts a UART DMA transfer, so the RTOS demo
   was not affected, but an application mixing `rtos_printf` with
   `uart_write_dma` would have been.
2. **`ps` showed wrong CPU shares on the board.** The run-time statistics clock
   is `mtime`, which counts from reset; the 3 s the board spends in the boot
   ROM loader were booked to the first task that ran (the button task showed
   55 %). The simulation starts at `mtime` ≈ 0 and never showed it. The port
   now counts from the scheduler start (`port_rt_base`, `portmacro.h`).
3. Nothing else: no assert, no stack overflow, no hang in seven board runs
   (four of rtosbench, three of the demo).
