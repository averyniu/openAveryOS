/* Copyright (c) 2026 牛宗瀚Avery
 * SPDX-License-Identifier: GPL-3.0-or-later */
#include "avery/arch.h"
#include "avery/io.h"
#include "avery/kprintf.h"

struct idt_entry { u16 off_low; u16 sel; u8 ist; u8 type; u16 off_mid; u32 off_high; u32 zero; } __attribute__((packed));
struct idt_ptr   { u16 limit; u64 base; } __attribute__((packed));

static struct idt_entry idt[256];
static struct idt_ptr idtp;
static volatile u64 ticks;

extern void isr_timer(void);

static void idt_set(int n, void *handler)
{
    u64 a = (u64)handler;
    idt[n].off_low = (u16)(a & 0xFFFF);
    idt[n].sel = 0x08;
    idt[n].ist = 0;
    idt[n].type = 0x8E;
    idt[n].off_mid = (u16)((a >> 16) & 0xFFFF);
    idt[n].off_high = (u32)(a >> 32);
    idt[n].zero = 0;
}

void arch_irq_init(void)
{
    for (int i = 0; i < 256; i++) idt_set(i, (void *)arch_halt);
    idt_set(32, (void *)isr_timer);
    idtp.limit = sizeof(idt) - 1;
    idtp.base = (u64)idt;
    __asm__ volatile("lidt %0" :: "m"(idtp));

    /* 8259A 重映射：IRQ0..7 -> 0x20..0x27 */
    outb(0x20, 0x11); io_wait();
    outb(0xA0, 0x11); io_wait();
    outb(0x21, 0x20); io_wait();
    outb(0xA1, 0x28); io_wait();
    outb(0x21, 0x04); io_wait();
    outb(0xA1, 0x02); io_wait();
    outb(0x21, 0x01); io_wait();
    outb(0xA1, 0x01); io_wait();
    outb(0x21, 0xFE);   /* 只放行 IRQ0 */
    outb(0xA1, 0xFF);
}

void arch_timer_init(u32 hz)
{
    u32 div = 1193182u / hz;
    outb(0x43, 0x36);
    outb(0x40, (u8)(div & 0xFF));
    outb(0x40, (u8)(div >> 8));
}

void arch_irq_enable(void)  { sti(); }
void arch_irq_disable(void) { cli(); }
u64  arch_timer_ticks(void) { return ticks; }
u32  arch_cpu_id(void)      { return 0; }

/* 由 start.S 的 isr_timer_stub 调用 */
void timer_irq_handler(void)
{
    ticks++;
    outb(0x20, 0x20);
}
