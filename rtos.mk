# rtos.mk — include from an application Makefile to build FreeRTOS firmware for OnionSoC
#   include ../../rtos.mk
# then compile $(FW_SRCS) plus your sources with $(FW_CFLAGS) and link with $(FW_LDFLAGS).
#
# soc/     OnionSoC (submodule): start-up code, linker script, register map, driver layer
# kernel/  FreeRTOS-Kernel V11.3.3 (submodule, MIT), used unmodified
# port/ config/ lib/ include/   this repository: the OnionSoC port and its support code
TOP      := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
SOC      := $(TOP)/soc
FREERTOS := $(TOP)/kernel
COMMON   := $(SOC)/sw/common
DRV      := $(SOC)/sw/drivers
ifeq ($(wildcard $(FREERTOS)/tasks.c)$(wildcard $(DRV)/drivers.mk),)
$(error submodules missing: run git submodule update --init)
endif
include $(DRV)/drivers.mk

RTOS_KSRCS := $(FREERTOS)/tasks.c $(FREERTOS)/queue.c $(FREERTOS)/list.c \
              $(FREERTOS)/portable/MemMang/heap_4.c
RTOS_PSRCS := $(TOP)/port/port.c $(TOP)/port/portasm.S $(TOP)/lib/rtos_hooks.c $(TOP)/lib/rtos_drv.c
FW_SRCS    := $(COMMON)/crt0.S $(COMMON)/lib.c $(DRV_SRCS) $(RTOS_KSRCS) $(RTOS_PSRCS)
FW_HDRS    := $(DRV_HDRS) $(wildcard $(TOP)/config/*.h $(TOP)/port/*.h $(TOP)/lib/*.h $(COMMON)/*.h)

CC         := riscv64-unknown-elf-gcc
FW_CFLAGS  := -march=rv32im_zba_zbb_zicsr_zifencei -mabi=ilp32 -O2 -ffunction-sections -fdata-sections \
              -ffreestanding -nostdlib -nostartfiles -Wall \
              -I$(COMMON) $(DRV_CFLAGS) -I$(TOP)/config -I$(TOP)/port -I$(TOP)/lib -I$(TOP)/include \
              -I$(FREERTOS)/include
FW_LDFLAGS := -T$(COMMON)/link.ld -lgcc -Wl,--gc-sections
ELF2HEX    := python3 $(SOC)/scripts/elf2hex.py
