# rtosbench — FreeRTOS on OnionSoC: port measurements (tb/test_rtosbench.py)
#   make            debug build (asserts, stack-overflow check, run-time stats) -> build/
#   make release    the same without them (-DRTOS_RELEASE)                      -> build-rel/
# Arty board (71.4 MHz v2.2 bitstream): make B=build-board CONSOLE=-DBOARD EXTRA=-DSOC_CLK_HZ=71428571
include ../../rtos.mk
B       ?= build
CONSOLE ?= -DCONSOLE_SIM
all: $(B)/rtosbench.hex
release:
	$(MAKE) B=build-rel EXTRA="-DRTOS_RELEASE $(EXTRA)"
$(B)/rtosbench.elf: main.c $(FW_SRCS) $(FW_HDRS)
	mkdir -p $(B)
	$(CC) $(FW_CFLAGS) $(CONSOLE) $(EXTRA) $(FW_SRCS) main.c $(FW_LDFLAGS) -Wl,-Map,$(B)/rtosbench.map -o $@
	riscv64-unknown-elf-size $@
$(B)/rtosbench.hex: $(B)/rtosbench.elf
	riscv64-unknown-elf-objcopy -O binary $< $(B)/rtosbench.bin
	$(ELF2HEX) $(B)/rtosbench.bin $@
clean:
	rm -rf build build-rel
.PHONY: all release clean
