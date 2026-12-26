/* Copyright (c) 2026 牛宗瀚Avery
 * SPDX-License-Identifier: GPL-3.0-or-later
 */
#ifndef AVERY_IO_H
#define AVERY_IO_H
#include "avery/types.h"
static inline void outb(u16 port, u8 v)  { __asm__ volatile("outb %0,%1"::"a"(v),"Nd"(port)); }
static inline u8   inb(u16 port)         { u8 v; __asm__ volatile("inb %1,%0":"=a"(v):"Nd"(port)); return v; }
static inline void io_wait(void)         { outb(0x80, 0); }
static inline void cli(void)             { __asm__ volatile("cli"); }
static inline void sti(void)             { __asm__ volatile("sti"); }
static inline void hlt(void)             { __asm__ volatile("hlt"); }
#endif
