/* Copyright (c) 2026 牛宗瀚Avery
 * SPDX-License-Identifier: GPL-3.0-or-later */
#include "avery/arch.h"
#include "avery/io.h"

#define COM1 0x3F8
static volatile u16 *const vga = (volatile u16 *)0xB8000;
static u32 vga_pos;

void arch_console_init(void)
{
    outb(COM1 + 1, 0x00);
    outb(COM1 + 3, 0x80);
    outb(COM1 + 0, 0x03);   /* 38400 bps */
    outb(COM1 + 1, 0x00);
    outb(COM1 + 3, 0x03);
    outb(COM1 + 2, 0xC7);
    outb(COM1 + 4, 0x0B);
}

void arch_console_putc(char c)
{
    while ((inb(COM1 + 5) & 0x20) == 0)
        ;
    outb(COM1, (u8)c);
    if (c == '\n') {
        vga_pos += 80 - (vga_pos % 80);
    } else {
        vga[vga_pos % (80 * 25)] = (u16)(0x0F00 | (u8)c);
        vga_pos++;
    }
    if (vga_pos >= 80 * 25) {
        for (u32 i = 0; i < 80 * 25; i++)
            vga[i] = 0x0F00 | ' ';
        vga_pos = 0;
    }
}

void arch_halt(void)
{
    for (;;) {
        cli();
        hlt();
    }
}

void arch_reboot(void)
{
    outb(0x64, 0xFE);
    arch_halt();
}
