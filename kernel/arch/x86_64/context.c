/* Copyright (c) 2026 牛宗瀚Avery
 * SPDX-License-Identifier: GPL-3.0-or-later */
#include "avery/arch.h"

extern void arch_context_entry_trampoline(void);

void arch_context_init(struct arch_context *ctx, void (*entry)(void *), void *arg, void *stack_top)
{
    u64 *sp = (u64 *)stack_top;
    sp = (u64 *)((u64)sp & ~0xFULL);
    *--sp = (u64)arch_context_entry_trampoline;  /* ret 目标 */
    *--sp = 0;                                   /* rbp */
    *--sp = 0;                                   /* rbx */
    *--sp = (u64)entry;                          /* r12 = entry */
    *--sp = (u64)arg;                            /* r13 = arg */
    *--sp = 0;                                   /* r14 */
    *--sp = 0;                                   /* r15 */
    ctx->rsp = (u64)sp;
}
