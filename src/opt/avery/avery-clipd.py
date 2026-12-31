#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
"""Avery 剪贴板历史守护进程（常驻）。

为什么单独做一个守护：GTK 的 owner-change 事件只有"本进程拥有的剪贴板被替换"时
才可靠，窗口一关就再也收不到别的程序的复制内容。所以这里用 request_text 每 1.2 秒
轮询一次系统剪贴板（异步，不会卡界面），变化就写进历史文件，供 avery-clipboard
展示与回填。
"""
import os
import json
import time

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GLib

DATA = os.path.expanduser("~/.config/avery/clipboard.json")
MAX = 40


def load():
    try:
        with open(DATA) as f:
            return json.load(f)
    except Exception:
        return []


def save(items):
    try:
        os.makedirs(os.path.dirname(DATA), exist_ok=True)
        tmp = DATA + ".%d.tmp" % os.getpid()
        with open(tmp, "w") as f:
            json.dump(items[:MAX], f, ensure_ascii=False, indent=1)
        os.replace(tmp, DATA)
        # 剪贴板里可能是密码/密钥，历史文件必须只有本人可读（v106 修）
        os.chmod(DATA, 0o600)
    except Exception:
        pass


class Clipd:
    def __init__(self):
        self.items = load()
        self.last = self.items[0].get("t") if self.items else None
        self.clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        self.busy = False
        GLib.timeout_add(1500, self.poll)

    def poll(self):
        # 剪贴板 owner 直接退出时 request_text 可能永不回调，busy 会一直是 True，
        # 守护从此不再记录任何复制内容。加 5 秒看门狗复位（v106 修）
        if self.busy and (time.time() - getattr(self, "busy_at", 0)) > 5:
            self.busy = False
        if not self.busy:
            self.busy = True
            self.busy_at = time.time()
            try:
                self.clip.request_text(self._got)
            except Exception:
                self.busy = False
        return True

    def _got(self, _clip, text, _data=None):
        self.busy = False
        try:
            if not text:
                return
            if len(text.strip()) < 2 or len(text) > 20000:
                return
            if text == self.last:
                return
            self.last = text
            import fcntl
            os.makedirs(os.path.dirname(DATA), exist_ok=True)
            with open(DATA + ".lock", "w") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                # 不用启动时的旧 self.items 覆盖面板/清空操作。
                disk = [it for it in load() if it.get("t") != text]
                disk.insert(0, {"t": text, "ts": int(time.time())})
                self.items = disk[:MAX]
                save(self.items)
        except Exception:
            pass


if __name__ == "__main__":
    Clipd()
    Gtk.main()
