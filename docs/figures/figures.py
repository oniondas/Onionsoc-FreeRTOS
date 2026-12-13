#!/usr/bin/env python3
"""Figures for the Onionsoc-FreeRTOS README.

Drawn with the OnionSoC figure kit (soc/docs/figures/svgdraw.py): explicit coordinates,
orthogonal wires that always end on a block, a wire or a flag, Okabe-Ito accents
(blue = calls and data, vermillion = interrupts and control, green = return paths).
Regenerate: python3 docs/figures/figures.py   Lint: make -C docs/figures check
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "soc", "docs", "figures"))
from svgdraw import Diagram, MUTED, LINE, BLUE, VERM, GREEN, INK, MONO  # noqa: E402


def out(d, name):
    d.save(os.path.join(HERE, name + ".svg"))


# --------------------------------------------------------------------------- 1. layers
def layers():
    d = Diagram(960, 600, "Software layers and what each one touches",
                "Tasks never touch registers. Only the port and the drivers talk to the hardware.")
    d.group(40, 70, 880, 96, "Tasks   apps/rtosdemo")
    names = [("shell", "UART"), ("sensor", "I2C"), ("monitor", "queue"), ("dma", "DMA"), ("button", "GPIO"),
             ("blink", "delay")]
    tasks = []
    for i, (n, s) in enumerate(names):
        tasks.append(d.box(64 + i * 142, 96, 120, 52, n, s, size=12.5))
    d.group(40, 206, 880, 120, "This repository", pos="bl")
    drv = d.box(64, 230, 232, 66, "lib/rtos_drv.c", "blocking, thread-safe\nUART  I2C  SPI  DMA  GPIO", size=12.5)
    ker = d.box(364, 230, 232, 66, "FreeRTOS kernel", "kernel/   unmodified\nscheduler, queues, mutexes", kind="mem",
                size=12.5)
    prt = d.box(664, 230, 232, 66, "OnionSoC port", "port/   switch, tick, critical\nsections, interrupt stack, idle",
                kind="key", size=12.5)
    d.group(40, 358, 880, 100, "OnionSoC driver layer   soc/sw/drivers", pos="bl")
    ddrv = d.box(64, 378, 544, 50, "uart  i2c  spi  dma  gpio", "async calls, completion callbacks from the interrupt",
                 size=12.5)
    dsys = d.box(636, 378, 260, 50, "irq  timer  pmu", "CLIC set-up, mtime, sleep / stop", size=12.5)
    d.group(40, 494, 880, 84, "Hardware   soc/rtl", pos="bl")
    hper = d.box(64, 508, 544, 46, "UART  I2C  SPI  DMA  GPIO controllers", kind="ext", size=12.5)
    hsys = d.box(636, 508, 260, 46, "CLIC   mtime   PMU   CSRs", kind="ext", size=12.5)

    d.wire([tasks[0].B(), (tasks[0].cx, drv.y)], "bus_s")
    d.wire([tasks[1].B(), (tasks[1].cx, drv.y)], "bus_s", label="rtos_i2c_transfer()", lpos=(tasks[1].cx + 8, 190))
    d.wire([tasks[2].B(), (tasks[2].cx, ker.y)], "bus_s")
    d.wire([tasks[3].B(), (tasks[3].cx, ker.y)], "bus_s", label="xQueueSend, vTaskDelay", lpos=(tasks[3].cx + 8, 190))
    d.wire([drv.R(263), ker.L(263)], "bus_s", label="notify", lpos=(330, 255, "middle"))
    d.wire([ker.R(263), prt.L(263)], "bus_s", label="portYIELD", lpos=(630, 255, "middle"))
    d.wire([(drv.cx, drv.b), (drv.cx, ddrv.y)], "bus_s", label="start async, wait", lpos=(drv.cx + 8, 340))
    d.wire([(prt.cx, prt.b), (prt.cx, dsys.y)], "bus_s", label="attach, set mtimecmp", lpos=(prt.cx + 8, 340))
    d.wire([(ddrv.cx, ddrv.b), (ddrv.cx, hper.y)], "data", label="registers", lpos=(ddrv.cx + 8, 472))
    d.wire([(dsys.cx, dsys.b), (dsys.cx, hsys.y)], "data", label="CSRs, registers", lpos=(dsys.cx + 8, 472))
    d.wire([hper.R(531), hsys.L(531)], "ctl", label="IRQ", lpos=(622, 521, "middle"))
    d.wire([hsys.R(531), (936, 531), (936, 279), prt.R(279)], "ctl", label="trap", lpos=(928, 404, "end"))
    out(d, "layers")


# --------------------------------------------------------------------------- 2. frame
def frame():
    d = Diagram(960, 500, "Where a sleeping task's registers live",
                "Each task's CPU state is one 128-byte frame on its own stack; its TCB remembers where.")
    # task A stack
    d.text(170, 82, "Task A stack (heap)", 12, weight=600, color=MUTED, halo=False, owner="hdr")
    sx, sw = 90, 160
    top = d.box(sx, 98, sw, 44, "higher addresses", "A's own locals", kind="mem", size=11.5)
    rows = [("pad", 8), ("x28 - x31  (t3-t6)", 16), ("x18 - x27  (s2-s11)", 40), ("x10 - x17  (a0-a7)", 32),
            ("x8 - x9  (s0, s1)", 8), ("x5 - x7  (t0-t2)", 12), ("x1  (ra)", 4), ("mcause", 4), ("mepc", 4)]
    y = 150
    boxes = []
    for name, size in rows:
        h = 24 if size <= 8 else 30
        kind = "key" if name in ("mepc", "mcause") else "blk"
        boxes.append(d.box(sx, y, sw, h, name, kind=kind, size=11, title_mono=True))
        d.text(sx - 8, y + h / 2, f"{size} B", 10, anchor="end", color=MUTED, mono=True, halo=False,
               owner=boxes[-1].id + "s")
        y += h + 2
    free = d.box(sx, y + 6, sw, 40, "unused", "stack grows down", kind="ext", size=11)
    d.text(sx + sw + 12, (150 + boxes[-1].b) / 2, "128-byte frame\npushed by the\nswitch interrupt", 11,
           anchor="start", color=INK, halo=False, owner="frm")
    # bracket for the frame
    # TCB
    tcb = d.box(470, 300, 190, 70, "TCB of task A", "pxTopOfStack (word 0)\npriority, lists, name", size=12)
    cur = d.box(470, 160, 190, 46, "pxCurrentTCB", "kernel global", kind="mem", size=12)
    d.wire([(cur.cx, cur.b), (cur.cx, tcb.y)], "bus_s", label="when A runs", lpos=(cur.cx + 8, 253))
    d.wire([tcb.L(322), (360, 322), (360, boxes[-1].cy), boxes[-1].R()], "bus_s",
           label="points at mepc", lpos=(368, 307))
    # new task
    d.box(700, 120, 236, 132, "A new task's first frame", "built by pxPortInitialiseStack():\nmepc   = task function\n"
          "a0     = its argument\nra     = prvTaskExitError\nmcause = 0x38000000", kind="ctl", size=12, mono_sub=True,
          valign="top")
    d.box(700, 300, 236, 132, "mcause = 0x38000000", "mpp  = 3 (bits 29:28): M-mode\nmpie = 1 (bit 27): MIE on\n"
          "mpil = 0 (bits 23:16): level 0\nThe first mret into the task\nuses exactly these fields.",
          size=12, mono_sub=True, valign="top")
    d.note(90, 470, "gp and tp are shared by every task and are not saved. 28 registers + mepc + mcause + 2 pad words "
                    "= 32 words, a multiple of 16 bytes as the RISC-V ABI requires.")
    out(d, "frame")


# --------------------------------------------------------------------------- 3. context switch
def switch():
    d = Diagram(960, 720, "One context switch, step by step",
                "Task A wakes higher-priority task B. Every switch in the system goes through these steps.")
    x, w = 64, 430
    d.group(40, 72, 480, 168, "Task A   (level 0)")
    s1 = d.box(x, 98, w, 50, "xTaskNotifyGive(B)", "B is now ready and has a higher priority", size=12.5)
    s2 = d.box(x, 168, w, 50, "portYIELD()  ->  vPortYield()", "store 1 to the pending bit of CLIC ID 31, then wait",
               size=12.5, title_mono=True)
    d.group(40, 262, 480, 330, "freertos_yield_isr   (level 1)", pos="tr")
    s3 = d.box(x, 288, w, 46, "push 28 registers, mepc, mcause", "128-byte frame on A's own stack", size=12.5)
    s4 = d.box(x, 352, w, 46, "pxCurrentTCB->pxTopOfStack = sp", "the kernel now knows where A's frame is",
               size=12.5, title_mono=True)
    s5 = d.box(x, 416, w, 46, "mintthresh = level 4,  MIE = 1", "levels 5-7 may interrupt the switch itself",
               size=12.5, title_mono=True, kind="ctl")
    s6 = d.box(x, 480, w, 46, "vTaskSwitchContext()", "kernel picks B: 31 - clz(ready bitmap)", size=12.5,
               title_mono=True, kind="mem")
    s7 = d.box(x, 534 + 10, w, 34, "sp = B's pxTopOfStack;  pop B's frame;  mret", size=12, title_mono=True)
    d.group(40, 614, 480, 86, "Task B   (level 0)")
    s8 = d.box(x, 640, w, 44, "returns from ulTaskNotifyTake()", "as if it had never stopped", size=12.5,
               title_mono=True)
    for a, b in ((s1, s2), (s3, s4), (s4, s5), (s5, s6), (s6, s7)):
        d.wire([(a.cx, a.b), (b.cx, b.y)], "data")
    d.wire([(s2.cx, s2.b), (s2.cx, s3.y)], "ctl", label="CLIC: level 1 > threshold 0, trap", lpos=(s2.cx + 8, 252))
    d.wire([(s7.cx, s7.b), (s7.cx, s8.y)], "fwd", label="mret: level <- mpil = 0, MIE <- mpie = 1",
           lpos=(s7.cx + 8, 606))
    # right column: why
    rx = 560
    d.text(rx, 98, "Why it is built this way", 13, anchor="start", weight=700, halo=False, owner="why")
    notes = [
        (130, "Level 1 is the lowest interrupt level, so the switch only\nruns when no other handler is active."
              "\nIts frame always describes a task, never a handler."),
        (214, "An interrupt that wakes a task does not switch: it pends\nID 31 and returns. Five wake-ups in one "
              "burst of\ninterrupts still cost one switch (Cortex-M PendSV)."),
        (298, "The pend is a bus store, taken a few cycles later.\nportYIELD() must have switched when it returns,"
              "\nso vPortYield() spins until the pending bit clears."),
        (382, "A switch can only happen at threshold 0, i.e. outside\nevery critical section, so the critical-"
              "nesting count\nis always 0 here: no need to save it per task."),
        (466, "With 8 priorities the next task is one count-leading-\nzeros of a 32-bit ready mask (Zbb clz),"
              "\nwhatever the number of tasks."),
        (550, "Measured: 220 cycles per switch between two tasks;\n540 cycles from a give to the woken task running"
              "\n(release build, 100 MHz RTL simulation)."),
    ]
    for y, t in notes:
        d.text(rx, y + 14, t, 11, anchor="start", color=MUTED, halo=False, owner="why")
    d.legend(560, 680, [("data", "next step"), ("ctl", "interrupt taken"), ("fwd", "return to a task")])
    out(d, "switch")


# --------------------------------------------------------------------------- 4. levels
def levels():
    d = Diagram(960, 560, "Interrupt levels and what a critical section masks",
                "The CLIC takes an interrupt only if its level is above max(current level, mintthresh).")
    rows = [(7, "zero-latency handlers", "never masked by the kernel; must not call FreeRTOS", "ctl"),
            (6, "zero-latency handlers", "", "ctl"),
            (5, "zero-latency handlers", "", "ctl"),
            (4, "free, may call ...FromISR()", "", "blk"),
            (3, "UART  I2C  SPI  GPIO", "driver interrupts, wake tasks", "blk"),
            (2, "machine timer (tick)  DMA", "", "blk"),
            (1, "context switch  (CLIC ID 31)", "runs last, after every other handler", "key"),
            (0, "tasks", "normal code", "mem")]
    x, w, h, y0 = 150, 440, 46, 76
    bx = {}
    for i, (lv, name, sub, kind) in enumerate(rows):
        y = y0 + i * (h + 6)
        bx[lv] = d.box(x, y, w, h, name, sub or None, kind=kind, size=12.5)
        d.text(x - 16, y + h / 2, f"level {lv}", 12, anchor="end", weight=600, halo=False, owner=bx[lv].id + "l")
        d.text(x + w + 10, y + h / 2, f"0x{(lv << 5) | 0x1F:02X}" if lv else "0x00", 10.5, anchor="start",
               color=MUTED, mono=True, halo=False, owner=bx[lv].id + "v")
    # bracket: FreeRTOS critical section masks 1..4
    bxr = x + w + 64
    d.wire([bx[4].R(bx[4].cy - 10), (bxr, bx[4].cy - 10), (bxr, bx[1].cy + 10), bx[1].R(bx[1].cy + 10)], "ctl",
           arrow="none")
    d.text(bxr + 12, (bx[4].cy + bx[1].cy) / 2 - 18, "taskENTER_CRITICAL()", 12, anchor="start", weight=600,
           mono=True, color=VERM, halo=False, owner="crit")
    d.text(bxr + 12, (bx[4].cy + bx[1].cy) / 2 + 12, "mintthresh = 0x9F\nmasks levels 1-4 only.\n"
           "Level 7 still starts in 20 cycles.", 11, anchor="start", color=MUTED, halo=False, owner="crit")
    bxr2 = bxr + 260
    d.wire([bx[7].R(bx[7].y + 8), (bxr2, bx[7].y + 8), (bxr2, bx[1].b - 8), bx[1].R(bx[1].b - 8)], "aux",
           arrow="none")
    d.text(bxr2 - 8, bx[6].cy, "mstatus.MIE = 0\n(the stock RISC-V\nport) masks\neverything:\nlevel 7 waits\n"
           "2 017 cycles", 11, anchor="end", color=MUTED, halo=False, owner="mie")
    d.note(150, 520, "Hex values: the 8-bit level the hart compares, (level << 5) | 0x1F, because cliccfg.mnlbits = 8 "
                     "makes all 3 implemented bits level bits.")
    out(d, "levels")


# --------------------------------------------------------------------------- 5. interrupt -> task
def isr_path():
    d = Diagram(960, 470, "From an interrupt to the task that waits for it",
                "rtos_i2c_transfer(): the task sleeps while the I2C hardware works, and wakes on the last byte.")
    y1, y2, h = 92, 262, 70
    w = 170
    xs = [30, 270, 510, 750]
    a = d.box(xs[0], y1, w, h, "Task: sensor", "rtos_i2c_transfer()\nstarts async, blocks", size=12.5)
    b = d.box(xs[1], y1, w, h, "I2C controller", "byte done: IRQ (ID 20)", kind="ext", size=12.5)
    c = d.box(xs[2], y1, w, h, "CLIC", "level 3 > level 0: trap\nto the common entry", kind="ext", size=12.5)
    e = d.box(xs[3], y1, w, h, "freertos_common_entry", "csrrw sp, mscratchcswl\n-> interrupt stack", kind="key",
              size=12)
    f = d.box(xs[3], y2, w, h, "i2c_isr()  (driver)", "last byte, STOP done:\ncall the callback", size=12)
    g = d.box(xs[2], y2, w, h, "wake_cb()  (rtos_drv)", "vTaskNotifyGiveFromISR\nportYIELD_FROM_ISR", size=12)
    hh = d.box(xs[1], y2, w, h, "return from interrupt", "swap back to task stack\nmret to level 0", size=12)
    k = d.box(xs[0], y2, w, h, "context switch", "level 1 taken at once:\nsensor task runs", kind="key", size=12)
    d.wire([a.R(), b.L()], "bus_s", label="start", lpos=((xs[0] + w + xs[1]) / 2, y1 + h / 2 - 10, "middle"))
    d.wire([b.R(), c.L()], "ctl")
    d.wire([c.R(), e.L()], "ctl")
    d.wire([(e.cx, e.b), (f.cx, f.y)], "data", label="mnxti loop", lpos=(e.cx + 8, (y1 + h + y2) / 2))
    d.wire([f.L(), g.R()], "data")
    d.wire([g.L(), hh.R()], "data", label="pend ID 31", lpos=((xs[1] + w + xs[2]) / 2, y2 + h / 2 - 10, "middle"))
    d.wire([hh.L(), k.R()], "ctl")
    d.wire([(k.cx, k.y), (a.cx, a.b)], "fwd", label="status in hand", lpos=(k.cx + 8, (y1 + h + y2) / 2))
    d.text(40, 380, "Measured on the RTL (warm caches):  interrupt pended -> task running  640-770 cycles;  "
                    "pin to pin in the demo  1 450-1 950 cycles.", 11.5, anchor="start", color=INK, halo=False,
           owner="m")
    d.text(40, 404, "While the transfer runs the CPU executes other tasks or sleeps; a polled 2-byte read at 400 kHz "
                    "would spin for about 11 000 cycles.", 11.5, anchor="start", color=MUTED, halo=False, owner="m")
    d.legend(40, 440, [("bus_s", "call"), ("ctl", "interrupt"), ("data", "inside the handler"),
                       ("fwd", "back to the task")])
    out(d, "isr_path")


# --------------------------------------------------------------------------- 6. tickless
def tickless():
    d = Diagram(960, 420, "Tickless idle: sleep until the next deadline, then count the ticks",
                "Next task due in N = 6 ticks. Ticking idle wakes every tick; tickless idle wakes once.")
    x0, dx = 150, 100
    ticks = [x0 + i * dx for i in range(8)]

    def axis(y, name):
        lab = d.box(30, y - 18, 100, 36, name, kind="mem", size=12)
        d.wire([lab.R(), (ticks[-1] + 40, y)], "pin", arrow="none")
        d.flag(ticks[-1] + 40, y, "time")
        for i, t in enumerate(ticks):
            d.under.append(f'<path d="M{t},{y - 6} L{t},{y + 6}" stroke="{LINE}" stroke-width="1.3"/>')
        return lab

    ya, yb = 130, 245
    axis(ya, "ticking")
    axis(yb, "tickless")
    for i, t in enumerate(ticks):
        d.text(t, yb + 22, f"d{i}", 10.5, mono=True, color=MUTED, halo=False, owner="tick")
        d.text(t, ya + 22, f"d{i}", 10.5, mono=True, color=MUTED, halo=False, owner="tick")
    # ticking: short wake-ups at every tick
    for t in ticks[:6]:
        d.under.append(f'<rect x="{t}" y="{ya - 30}" width="9" height="18" fill="{VERM}" opacity="0.85"/>')
    d.under.append(f'<rect x="{ticks[5]}" y="{ya - 30}" width="40" height="18" fill="{BLUE}" opacity="0.85"/>')
    d.text(ticks[0] - 14, ya - 44, "tick interrupt: ~150 cycles every 100 000", 10.5, anchor="start", color=VERM,
           halo=False, owner="ta")
    # tickless: one sleep bar
    d.under.append(f'<rect x="{ticks[0] - 70}" y="{yb - 30}" width="{ticks[5] - ticks[0] + 70}" height="18" '
                   f'fill="#e7ebef" stroke="{LINE}" stroke-width="1"/>')
    d.text((ticks[0] - 70 + ticks[5]) / 2, yb - 21, "stop mode: core, bus, SRAM, caches clocked off", 10.5,
           color=INK, halo=False, owner="tb")
    d.under.append(f'<rect x="{ticks[5]}" y="{yb - 30}" width="40" height="18" fill="{BLUE}" opacity="0.85"/>')
    d.text(ticks[5] + 20, yb - 44, "task runs", 10.5, color=BLUE, halo=False, owner="tr")
    d.text(ticks[5] + 20, ya - 44, "task runs", 10.5, color=BLUE, halo=False, owner="tr2")
    d.text(ticks[0] - 70, yb - 44, "idle starts", 10.5, anchor="start", color=MUTED, halo=False, owner="ti")
    # explanation
    d.text(40, 318, "1.  mtimecmp = d(N-1) = d0 + (N-1) P,  P = 100 000 clocks.   2.  WFI with PMU.DEEP if no DMA, "
                    "I2C or SPI transfer is in flight.", 11.5, anchor="start", halo=False, owner="ex")
    d.text(40, 342, "3.  Woken at time t by anything:  c = floor((t - d0) / P) + 1  ticks have passed (0 if t < d0), "
                    "capped at N.", 11.5, anchor="start", halo=False, owner="ex")
    d.text(40, 366, "4.  vTaskStepTick(c),  mtimecmp = d0 + c P,  interrupts on.   All 32-bit: N P < 2^31, "
                    "so N <= 21 473 ticks.", 11.5, anchor="start", halo=False, owner="ex")
    d.text(40, 394, "Measured over 70 ms with one task every 10 ms: 70 wake-ups ticking, 7 tickless; "
                    "the stop domain was off 99.7 % of the time.", 11.5, anchor="start", color=MUTED, halo=False,
           owner="ex")
    out(d, "tickless")


if __name__ == "__main__":
    for f in (layers, frame, switch, levels, isr_path, tickless):
        f()
    print("figures written to", HERE)
