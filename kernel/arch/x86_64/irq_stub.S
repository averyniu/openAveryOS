/* Copyright (c) 2026 牛宗瀚Avery
 * SPDX-License-Identifier: GPL-3.0-or-later */
.section .text
.global isr_timer
isr_timer:
    pushq %rax
    pushq %rcx
    pushq %rdx
    pushq %rsi
    pushq %rdi
    call timer_irq_handler
    popq %rdi
    popq %rsi
    popq %rdx
    popq %rcx
    popq %rax
    iretq
