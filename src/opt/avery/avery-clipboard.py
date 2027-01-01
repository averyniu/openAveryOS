#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
"""Avery 剪贴板历史：记录文本剪贴，点一下即可重新复制。"""
import os, sys, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GLib

DATA = os.path.expanduser("~/.config/avery/clipboard.json")


def load():
    try:
        with open(DATA) as f:
            return json.load(f)
    except Exception:
        return []


def save(items):
    os.makedirs(os.path.dirname(DATA), exist_ok=True)
    tmp = DATA + ".%d.tmp" % os.getpid()
    with open(tmp, "w") as f:
        json.dump(items[:40], f, ensure_ascii=False, indent=1)
    os.replace(tmp, DATA)
    os.chmod(DATA, 0o600)  # 可能是密码，只给本人读（v106 修）


class ClipWin(Gtk.Window):
    def __init__(self):
        super().__init__(title="剪贴板历史")
        self.set_default_size(560, 460)
        self.items = load()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_top(12); box.set_margin_bottom(12)
        box.set_margin_start(12); box.set_margin_end(12)
        self.add(box)

        head = Gtk.Box(spacing=8)
        title = Gtk.Label(label="剪贴板历史（后台守护已常驻记录，最多 40 条）")
        title.set_xalign(0)
        head.pack_start(title, True, True, 0)
        bclr = Gtk.Button(label="清空")
        bclr.connect("clicked", self.clear)
        head.pack_start(bclr, False, False, 0)
        box.pack_start(head, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        sw.add(self.listbox)
        box.pack_start(sw, True, True, 0)

        self.status = Gtk.Label(label="")
        self.status.set_xalign(0)
        box.pack_start(self.status, False, False, 0)

        self.clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        self.clip.connect("owner-change", self.on_change)
        self.refresh()
        self.show_all()

    def refresh(self):
        for c in self.listbox.get_children():
            self.listbox.remove(c)
        if not self.items:
            lb = Gtk.Label(label="还没有记录。复制一段文字后回到这里。")
            lb.set_xalign(0)
            self.listbox.add(lb)
            self.listbox.show_all()
            return
        for it in self.items:
            text = it.get("t", "")
            row = Gtk.ListBoxRow()
            hb = Gtk.Box(spacing=8)
            hb.set_margin_top(4); hb.set_margin_bottom(4)
            lb = Gtk.Label(label=(text[:120] + ("…" if len(text) > 120 else "")).replace("\n", " ⏎ "))
            lb.set_xalign(0)
            lb.set_line_wrap(True)
            hb.pack_start(lb, True, True, 0)
            btn = Gtk.Button(label="复制")
            btn.connect("clicked", lambda _b, t=text: self.copy(t))
            hb.pack_start(btn, False, False, 0)
            row.add(hb)
            self.listbox.add(row)
        self.listbox.show_all()

    def copy(self, text):
        # GTK set_text 走 C 字符串口径：内容里混入 \0 或超长文本会静默失败，
        # 必须检查返回值，不能让界面显示"已复制"却什么都没进剪贴板。
        if not text:
            self.status.set_text("内容为空，没有复制。")
            return
        if not self.clip.set_text(text, len(text.encode("utf-8"))):
            self.status.set_text("✗ 这段内容无法放入剪贴板（包含特殊字符或过长）。")
            return
        self.clip.store()
        self.status.set_text("已复制到剪贴板：" + text[:40].replace("\0", ""))

    def on_change(self, *_a):
        text = self.clip.wait_for_text()
        if not text or len(text.strip()) < 2:
            return
        # 与 clipd 共用锁；在锁内重新读磁盘，清空后不会被旧内存复活。
        import fcntl
        os.makedirs(os.path.dirname(DATA), exist_ok=True)
        with open(DATA + ".lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            disk = load()
            if disk and disk[0].get("t") == text:
                self.items = disk
            else:
                disk = [it for it in disk if it.get("t") != text]
                disk.insert(0, {"t": text, "ts": int(time.time())})
                self.items = disk[:40]
                save(self.items)
        GLib.idle_add(self.refresh)

    def clear(self, *_a):
        import fcntl
        os.makedirs(os.path.dirname(DATA), exist_ok=True)
        with open(DATA + ".lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.items = []
            save(self.items)
        self.refresh()


if __name__ == "__main__":
    w = ClipWin()
    w.connect("destroy", Gtk.main_quit)
    Gtk.main()
