# cocotb + Verilator runner: the full OnionSoC (soc/ submodule) with the FreeRTOS firmware.
#   python3 run.py          builds the images and runs every test (preferred)
#   make MODULE=test_rtosdemo PLUSARGS=+sram=<image.hex>
# The board model (soc/tb/cocotb_sys/board.py) and the board-level wrapper (soc_tb.sv)
# come from the SoC repository; the clock is generated inside the simulator.
TOP             := $(abspath ..)
SOC             := $(TOP)/soc
SIM             ?= verilator
TOPLEVEL_LANG   := verilog
TOPLEVEL        := soc_tb
VERILOG_SOURCES := $(addprefix $(SOC)/,$(shell cat $(SOC)/rtl/files.f)) $(SOC)/tb/cocotb_sys/soc_tb.sv
SIM_BUILD       := sim_build
EXTRA_ARGS      += -O3 -Wno-fatal -Wno-UNUSEDSIGNAL -Wno-UNUSEDPARAM -Wno-WIDTHTRUNC -Wno-WIDTHEXPAND \
                   --x-assign fast --x-initial fast -CFLAGS -O2 --timing +define+CLK_INTERNAL \
                   +define+BOOTROM='"$(SOC)/sw/bootrom/build/bootrom.hex"'
export CLK_INTERNAL := 1
MODULE          ?= test_rtosdemo
export PYTHONPATH := $(SOC)/tb/cocotb_sys:$(SOC)/model:$(abspath .):$(PYTHONPATH)
include $(shell cocotb-config --makefiles)/Makefile.sim
