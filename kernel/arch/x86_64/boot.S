/* Copyright (c) 2026 牛宗瀚Avery
 * SPDX-License-Identifier: GPL-3.0-or-later
 *
 * x86_64 引导：Multiboot2 -> 32 位保护模式 -> 建页表 -> 长模式 -> kmain
 */
.set MB2_MAGIC, 0xE85250D6

.section .multiboot, "a"
.align 8
mb2_header:
    .long MB2_MAGIC
    .long 0
    .long mb2_header_end - mb2_header
    .long -(MB2_MAGIC + 0 + (mb2_header_end - mb2_header))
    .short 0            /* 可选 tag 结束 */
    .short 0
    .long 8
mb2_header_end:

.section .bss
.align 4096
.globl pml4
pml4:   .skip 4096
.globl pdpt
pdpt:   .skip 4096
.globl pd
pd:     .skip 4096
.align 16
stack_bottom: .skip 65536
stack_top:

.section .rodata
gdt64:
    .quad 0
    .quad 0x00AF9A000000FFFF   /* code64 */
    .quad 0x00CF92000000FFFF   /* data64 */
gdt64_ptr:
    .short gdt64_ptr - gdt64 - 1
    .quad gdt64

.section .text
.code32
.global _start
_start:
    cli
    movl $stack_top, %esp
    movl %eax, %edi              /* multiboot2 info */
    movl %ebx, %esi

    /* pml4[0] -> pdpt */
    movl $pdpt, %eax
    orl  $0x3, %eax
    movl %eax, pml4
    /* pdpt[0] -> pd */
    movl $pd, %eax
    orl  $0x3, %eax
    movl %eax, pdpt
    /* pd: 512 个 2MiB 页 = 1GiB 恒等映射 */
    movl $pd, %ecx
    xorl %eax, %eax
1:  movl %eax, %edx
    shll $21, %edx
    orl  $0x83, %edx             /* present|rw|large */
    movl %edx, (%ecx)
    movl $0, 4(%ecx)
    addl $8, %ecx
    incl %eax
    cmpl $512, %eax
    jne 1b

    /* 开 PAE */
    movl %cr4, %eax
    orl  $0x20, %eax
    movl %eax, %cr4
    /* 载入 PML4 */
    movl $pml4, %eax
    movl %eax, %cr3
    /* EFER.LME */
    movl $0xC0000080, %ecx
    rdmsr
    orl  $0x100, %eax
    wrmsr
    /* 开分页 */
    movl %cr0, %eax
    orl  $0x80000000, %eax
    movl %eax, %cr0

    lgdt gdt64_ptr
    ljmp $0x08, $long_mode

.code64
long_mode:
    movw $0x10, %ax
    movw %ax, %ds
    movw %ax, %es
    movw %ax, %ss
    movw %ax, %fs
    movw %ax, %gs
    movq $stack_top, %rsp
    movl %edi, %edi
    call kmain
2:  cli
    hlt
    jmp 2b
