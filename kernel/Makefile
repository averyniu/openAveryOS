# Copyright (c) 2026 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
ARCH    ?= x86_64
CC      := gcc
CFLAGS  := -std=gnu11 -O2 -Wall -Wextra -ffreestanding -fno-stack-protector \
           -fno-pic -mno-red-zone -fno-asynchronous-unwind-tables -Iinclude
LDFLAGS := -z max-page-size=0x1000 -T linker.ld
OUT     := build

CSRC := $(wildcard arch/$(ARCH)/*.c) $(wildcard kernel/core/*.c)
SSRC := $(wildcard arch/$(ARCH)/*.S)
OBJ  := $(patsubst %.c,$(OUT)/%.o,$(CSRC)) $(patsubst %.S,$(OUT)/%.o,$(SSRC))

all: $(OUT)/kernel.elf

$(OUT)/%.o: %.c
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -c $< -o $@

$(OUT)/%.o: %.S
	@mkdir -p $(dir $@)
	$(CC) -c $< -o $@

$(OUT)/kernel.elf: $(OBJ) linker.ld
	ld $(LDFLAGS) -o $@ $(OBJ)

check-contract: $(OUT)/kernel.elf
	@for s in arch_early_init arch_halt arch_console_init arch_console_putc \
	          arch_irq_init arch_irq_enable arch_irq_disable arch_timer_init \
	          arch_timer_ticks arch_mmu_init arch_mmu_map arch_mmu_unmap \
	          arch_page_alloc arch_context_init arch_context_switch arch_cpu_id; do \
	    nm $< | grep -qw $$s || { echo "MISSING CONTRACT SYMBOL: $$s"; exit 1; }; \
	done; echo "contract v1: all symbols present"

clean:
	rm -rf $(OUT)
.PHONY: all clean check-contract
