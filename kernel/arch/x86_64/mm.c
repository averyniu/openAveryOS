/* Copyright (c) 2026 牛宗瀚Avery
 * SPDX-License-Identifier: GPL-3.0-or-later */
#include "avery/arch.h"

extern u64 pml4[512], pdpt[512], pd[512];

void arch_mmu_init(void) { /* boot.S 已建立 1GiB 恒等映射 */ }

int arch_mmu_map(u64 virt, u64 phys, u64 size, u32 flags)
{
    (void)flags;
    u64 start = (virt + 0x1FFFFF) & ~0x1FFFFFULL;
    u64 end   = (virt + size) & ~0x1FFFFFULL;
    if (virt < 0x200000 || end > 0x40000000ULL)
        return -1;
    for (u64 a = start; a < end; a += 0x200000, phys += 0x200000) {
        pd[(a >> 21) & 511] = (phys & ~0x1FFFFFULL) | 0x83;
    }
    __asm__ volatile("mov %%cr3, %%rax; mov %%rax, %%cr3" ::: "rax", "memory");
    return 0;
}

int arch_mmu_unmap(u64 virt, u64 size)
{
    u64 end = (virt + size) & ~0x1FFFFFULL;
    for (u64 a = virt & ~0x1FFFFFULL; a < end; a += 0x200000)
        pd[(a >> 21) & 511] = 0;
    __asm__ volatile("mov %%cr3, %%rax; mov %%rax, %%cr3" ::: "rax", "memory");
    return 0;
}

static u64 heap_next = 0x1000000;  /* 16 MiB 起，简单 bump 分配（阶段二替换为 buddy） */

void *arch_page_alloc(void)
{
    void *p = (void *)heap_next;
    heap_next += 4096;
    return p;
}
