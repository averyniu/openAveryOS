/* Copyright (c) 2026 牛宗瀚Avery
 * SPDX-License-Identifier: GPL-3.0-or-later */
#include "avery/kprintf.h"
#include "avery/arch.h"
#include <stdarg.h>

void kputs(const char *s) { while (*s) arch_console_putc(*s++); }

static void put_u64(u64 v, u32 base)
{
    char buf[24];
    int i = 0;
    if (v == 0) { arch_console_putc('0'); return; }
    while (v) { u32 d = (u32)(v % base); buf[i++] = (char)(d < 10 ? '0' + d : 'a' + d - 10); v /= base; }
    while (i--) arch_console_putc(buf[i]);
}

void kprintf(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    for (const char *p = fmt; *p; p++) {
        if (*p != '%') { arch_console_putc(*p); continue; }
        p++;
        switch (*p) {
        case 's': { const char *s = va_arg(ap, const char *); kputs(s ? s : "(null)"); break; }
        case 'c': arch_console_putc((char)va_arg(ap, int)); break;
        case 'd': { i64 v = va_arg(ap, i64); if (v < 0) { arch_console_putc('-'); v = -v; } put_u64((u64)v, 10); break; }
        case 'u': put_u64(va_arg(ap, u64), 10); break;
        case 'x': put_u64(va_arg(ap, u64), 16); break;
        case '%': arch_console_putc('%'); break;
        default: arch_console_putc('%'); arch_console_putc(*p); break;
        }
    }
    va_end(ap);
}
