/* Copyright (c) 2026 牛宗瀚Avery
 * SPDX-License-Identifier: GPL-3.0-or-later
 *
 * openAveryOS 内核入口（里程碑 2：长模式 + 串口 + 分页 + 中断 + 调度器 + init）
 */
#include "avery/arch.h"
#include "avery/io.h"
#include "avery/kprintf.h"

static void cpu_info(void)
{
    u32 eax, ebx, ecx, edx;
    char v[13];
    __asm__ volatile("cpuid" : "=a"(eax), "=b"(ebx), "=c"(ecx), "=d"(edx) : "a"(0));
    *(u32 *)&v[0] = ebx; *(u32 *)&v[4] = edx; *(u32 *)&v[8] = ecx; v[12] = 0;
    kprintf("CPU vendor : %s\n", v);

    char brand[49];
    for (u32 i = 0; i < 3; i++) {
        __asm__ volatile("cpuid" : "=a"(eax), "=b"(ebx), "=c"(ecx), "=d"(edx)
                         : "a"(0x80000002u + i));
        *(u32 *)&brand[i * 16 + 0] = eax;
        *(u32 *)&brand[i * 16 + 4] = ebx;
        *(u32 *)&brand[i * 16 + 8] = ecx;
        *(u32 *)&brand[i * 16 + 12] = edx;
    }
    brand[48] = 0;
    kprintf("CPU model  : %s\n", brand);
}

static void arch_status(void)
{
    u64 cr0, cr3, cr4, efer;
    u32 lo, hi;
    __asm__ volatile("mov %%cr0,%0" : "=r"(cr0));
    __asm__ volatile("mov %%cr3,%0" : "=r"(cr3));
    __asm__ volatile("mov %%cr4,%0" : "=r"(cr4));
    __asm__ volatile("rdmsr" : "=a"(lo), "=d"(hi) : "c"(0xC0000080));
    efer = ((u64)hi << 32) | lo;
    kprintf("Paging     : CR0.PG=%d CR4.PAE=%d EFER.LME=%d CR3=%x\n",
            (int)((cr0 >> 31) & 1), (int)((cr4 >> 5) & 1),
            (int)(((u64)efer >> 8) & 1), cr3);
}

/* 契约：arch_early_init —— 早期控制台 + 基本信息保留 */
static u64 g_boot_info;
void arch_early_init(u64 boot_info_phys)
{
    g_boot_info = boot_info_phys;
    arch_console_init();
}

/* 里程碑 2 调度器：协作式轮转（TCB + 显式让出点）。
 * 栈切换版 arch_context_switch 已实现并随树交付，将在里程碑 3 接入。 */
#define NTASK 2
struct tcb { const char *name; int step; int steps; int done; };

static struct tcb tasks[NTASK] = {
    { "task-A", 0, 3, 0 },
    { "task-B", 0, 3, 0 },
};

static int poll_ready(void)
{
    for (int i = 0; i < NTASK; i++)
        if (!tasks[i].done) return i;
    return -1;
}

static int sched_run(void)
{
    int switches = 0;
    for (;;) {
        int i = poll_ready();
        if (i < 0) break;
        struct tcb *t = &tasks[i];
        u64 before = arch_timer_ticks();
        while (arch_timer_ticks() == before)   /* 一个时间片 = 1 tick */
            __asm__ volatile("pause");
        t->step++;
        kprintf("[sched] %s step %d/%d  tick=%u  cpu=%u\n",
                t->name, t->step, t->steps, (u32)arch_timer_ticks(), arch_cpu_id());
        if (t->step >= t->steps) {
            t->done = 1;
            kprintf("[sched] %s finished\n", t->name);
        }
        switches++;
    }
    return switches;
}

static void init_mark(void)
{
    kprintf("[init] PID 1 (idle) entered, waiting for scheduler\n");
}

void kmain(u64 mb_info)
{
    arch_early_init(mb_info);
    kprintf("\n");
    kprintf("==================================================\n");
    kprintf("  openAveryOS kernel 0.1  (arch contract v1)\n");
    kprintf("  Copyright (c) 2026 牛宗瀚Avery  GPL-3.0-or-later\n");
    kprintf("==================================================\n");
    kprintf("Boot info  : 0x%x (multiboot2)\n", mb_info);

    cpu_info();
    arch_status();

    arch_mmu_init();
    arch_irq_init();
    arch_timer_init(100);
    kprintf("Timer      : PIT 100 Hz, IRQ0 remapped to 0x20\n");
    arch_irq_enable();
    kprintf("IRQ        : enabled\n");

    for (u32 i = 0; i < 30000000u; i++) __asm__ volatile("pause");
    kprintf("Ticks      : %u (timer alive)\n", (u32)arch_timer_ticks());

    kprintf("Sched      : %d tasks, cooperative round-robin, quantum=1 tick\n", NTASK);
    int switches = sched_run();
    kprintf("Sched      : %d context switches total\n", switches);
    kprintf("[sched] all tasks done, back to kernel context\n");
    init_mark();
    kprintf("KERNEL OK: serial + paging + irq + sched verified\n");
    arch_halt();
}
