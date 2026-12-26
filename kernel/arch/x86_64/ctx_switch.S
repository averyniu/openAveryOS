/* Copyright (c) 2026 牛宗瀚Avery
 * SPDX-License-Identifier: GPL-3.0-or-later */
.section .text
.global arch_context_switch
/* void arch_context_switch(struct arch_context *from, struct arch_context *to) */
arch_context_switch:
    pushq %rbp
    pushq %rbx
    pushq %r12
    pushq %r13
    pushq %r14
    pushq %r15
    movq %rsp, (%rdi)
    movq %rsi, %rsp
    popq %r15
    popq %r14
    popq %r13
    popq %r12
    popq %rbx
    popq %rbp
    ret

.global arch_context_entry_trampoline
arch_context_entry_trampoline:
    /* 调试：直接向 COM1 打一个 T 标记 */
    movw $0x3F8, %dx
    movb $0x54, %al
    outb %al, %dx
    /* r12 = entry, r13 = arg */
    movq %r13, %rdi
    callq *%r12
    cli
1:  hlt
    jmp 1b
