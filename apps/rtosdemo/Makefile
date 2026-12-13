# rtosdemo — FreeRTOS on OnionSoC: six-task demo (tb/test_rtosdemo.py)
#   make            debug build (asserts, stack-overflow check, run-time stats) -> build/
#   make release    the same without them (-DRTOS_RELEASE)                      -> build-rel/
# Arty board (71.4 MHz v2.2 bitstream): make B=build-board CONSOLE=-DBOARD EXTRA=-DSOC_CLK_HZ=71428571
include ../../rtos.mk
B       ?= build
CONSOLE ?= -DCONSOLE_SIM
all: $(B)/rtosdemo.hex
release:
	$(MAKE) B=build-rel EXTRA="-DRTOS_RELEASE $(EXTRA)"
$(B)/rtosdemo.elf: main.c $(FW_SRCS) $(FW_HDRS)
	mkdir -p $(B)
	$(CC) $(FW_CFLAGS) $(CONSOLE) $(EXTRA) $(FW_SRCS) main.c $(FW_LDFLAGS) -Wl,-Map,$(B)/rtosdemo.map -o $@
	riscv64-unknown-elf-size $@
$(B)/rtosdemo.hex: $(B)/rtosdemo.elf
	riscv64-unknown-elf-objcopy -O binary $< $(B)/rtosdemo.bin
	$(ELF2HEX) $(B)/rtosdemo.bin $@
clean:
	rm -rf build build-rel
.PHONY: all release clean
