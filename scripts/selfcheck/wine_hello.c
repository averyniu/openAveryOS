/* Copyright (c) 2026-2027 牛宗瀚Avery
 * SPDX-License-Identifier: GPL-3.0-or-later
 *
 * openAveryOS Wine 兼容层冒烟测试程序：编译成真实 Windows PE 可执行文件，
 * 在 Wine 里运行后应输出 AVERY_WINE_HELLO_OK 并以 0 退出。
 */
#include <stdio.h>

int main(void) {
    printf("AVERY_WINE_HELLO_OK\n");
    return 0;
}
