/* Copyright (c) 2026 牛宗瀚Avery
 * SPDX-License-Identifier: GPL-3.0-or-later
 */
#ifndef AVERY_ARCH_H
#define AVERY_ARCH_H
#include "avery/types.h"

/* 架构契约 CONTRACT_VERSION = 1，见 kernel/docs/ARCH-CONTRACT.md */
struct arch_context { u64 rsp; };

void arch_early_init(u64 boot_info_phys);
void arch_halt(void) __attribute__((noreturn));
void arch_reboot(void) __attribute__((noreturn));
void arch_console_init(void);
void arch_console_putc(char c);
void arch_irq_init(void);
void arch_irq_enable(void);
void arch_irq_disable(void);
void arch_timer_init(u32 hz);
u64  arch_timer_ticks(void);
void arch_mmu_init(void);
int  arch_mmu_map(u64 virt, u64 phys, u64 size, u32 flags);
int  arch_mmu_unmap(u64 virt, u64 size);
void *arch_page_alloc(void);
void arch_context_init(struct arch_context *ctx, void (*entry)(void *), void *arg, void *stack_top);
void arch_context_switch(struct arch_context *from, struct arch_context *to);
u32  arch_cpu_id(void);
#endif
