#!/usr/bin/env python3
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
"""openAveryOS 7 · 开机默认中文输入法激活器。

背景：fcitx5 的“激活”是按输入上下文生效的，纯后台调用 `fcitx5-remote -o`
在还没有任何带焦点的窗口时不产生效果（实测返回 0）。这里创建一个极小的
可聚焦窗口，让 fcitx5 建立真实输入上下文，再调用 -t 切到中文，随后立刻销毁，
用户看不到任何界面。
"""
import subprocess, sys
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib, Gdk

def sh(args):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=6).stdout.strip()
    except Exception:
        return ""

def main():
    win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
    win.set_decorated(False)
    win.set_default_size(2, 2)
    win.set_opacity(0.0)
    win.set_skip_taskbar_hint(True)
    win.set_skip_pager_hint(True)
    win.move(0, 0)
    win.show_all()
    win.present()
    win.grab_focus()

    def act():
        # 明确选 pinyin 并打开输入法；不能用 -t 猜当前状态，否则可能把中文切成英文。
        sh(["fcitx5-remote", "-s", "pinyin"])
        state = sh(["fcitx5-remote"])
        if state != "2":
            sh(["fcitx5-remote", "-o"])
            state = sh(["fcitx5-remote"])
        win.destroy()
        Gtk.main_quit()
        return False
    GLib.timeout_add(600, act)
    GLib.timeout_add(2500, lambda: (Gtk.main_quit(), False)[1])
    Gtk.main()
    return 0

if __name__ == "__main__":
    sys.exit(main())
