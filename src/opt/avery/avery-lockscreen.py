#!/usr/bin/env python3
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
"""兼容入口：锁屏统一交给 light-locker / xflock4 与 PAM。

旧实现只覆盖根窗口图片，既不能阻止其他 X 客户端操作，又会自动放行，已停用。
"""
import subprocess
import sys

if __name__ == "__main__":
    sys.exit(subprocess.run(["/usr/local/bin/avery-lockscreen"]).returncode)
