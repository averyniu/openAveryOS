#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
"""Avery 锁屏页（v10 最终方案）。

背景不走"全屏 GTK 窗口"：在无合成器的 X 会话里全屏窗口首帧常不提交，
表现为开机一片纯色/黑屏。改为把预制的锁屏底图（壁纸+蒙版+品牌字）用 xfconf
设成 xfdesktop 的壁纸——桌面窗口由 xfdesktop 绘制，一定可见。
时钟/日期/提示/密码框放在很小的居中窗口里（小窗口映射稳定）。
解锁后把壁纸换回默认蓝色壁纸。无密码时回车立即进入，否则 2.6 秒自动进入。
"""
import os
import re
import time
import crypt
import subprocess

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GLib

USER = "avery"
LOCK_BG = "/usr/share/backgrounds/avery-lock-bg.png"
DESK_WALL = "/usr/share/backgrounds/avery-wallpaper.png"
CSS = b"""
window { background-color: #0b0f1a; border-radius: 0; }
label.clock { color: #ffffff; font-size: 64px; font-weight: 300; }
label.date  { color: #b9c2d4; font-size: 19px; }
label.hint  { color: #eef0f6; font-size: 16px; }
label.err   { color: #ff6f66; font-size: 15px; }
entry { font-size: 18px; }
"""


def has_password():
    try:
        with open("/etc/shadow") as f:
            for line in f:
                if line.startswith(USER + ":"):
                    h = line.split(":")[1]
                    return bool(h) and h[0] not in "!*"
    except Exception:
        pass
    return False


def check_password(pw):
    try:
        with open("/etc/shadow") as f:
            for line in f:
                if line.startswith(USER + ":"):
                    h = line.split(":")[1]
                    if not h or h[0] in "!*":
                        return True
                    return crypt.crypt(pw, h) == h
    except Exception:
        pass
    return False


def monitors():
    try:
        out = subprocess.run(["xfconf-query", "-c", "xfce4-desktop", "-l"],
                             capture_output=True, text=True, timeout=8).stdout
    except Exception:
        return []
    mons = []
    for line in out.splitlines():
        m = re.match(r"^(/backdrop/screen\d+/monitor[^/]+)/", line.strip())
        if m and m.group(1) not in mons:
            mons.append(m.group(1))
    return mons


def set_wallpaper(path):
    ok = False
    for m in monitors():
        for key in ("/image-path", "/workspace0/last-image", "/workspace1/last-image",
                    "/workspace2/last-image", "/workspace3/last-image"):
            try:
                subprocess.run(["xfconf-query", "-c", "xfce4-desktop", "-p", m + key, "-s", path],
                               timeout=8, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                ok = True
            except Exception:
                pass
        for w in range(4):
            try:
                subprocess.run(["xfconf-query", "-c", "xfce4-desktop",
                                "-p", "%s/workspace%d/image-style" % (m, w), "-s", "3"],
                               timeout=8, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass
    return ok


class Lock(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_resizable(False)
        self.need_pw = has_password()
        self.stay = bool(os.environ.get("AVERY_LOCK_STAY"))

        prov = Gtk.CssProvider()
        prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(self.get_screen(), prov,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.box = box
        box.set_border_width(22)
        self.clock = Gtk.Label(label="")
        self.clock.get_style_context().add_class("clock")
        self.date = Gtk.Label(label="")
        self.date.get_style_context().add_class("date")
        box.pack_start(self.clock, False, False, 0)
        box.pack_start(self.date, False, False, 0)

        self.entry = Gtk.Entry()
        self.entry.set_visibility(False)
        self.entry.set_width_chars(20)
        self.entry.set_placeholder_text("输入密码后按回车")
        self.entry.connect("activate", self.try_unlock)
        self.err = Gtk.Label(label="")
        self.err.get_style_context().add_class("err")
        if self.need_pw:
            box.pack_start(self.entry, False, False, 4)
        hint = Gtk.Label(label=("需要密码才能进入" if self.need_pw
                                else "没有密码 · 按回车进入"))
        hint.get_style_context().add_class("hint")
        box.pack_start(hint, False, False, 0)
        box.pack_start(self.err, False, False, 0)

        self.add(box)
        self.set_default_size(560, 300)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.show_all()
        if self.entry:
            self.entry.grab_focus()
        self.connect("key-press-event", self._on_key)
        self.tick()

        # 锁屏期间：隐藏桌面图标 + 通知胶囊让位
        self._old_icons = None
        try:
            out = subprocess.run(["xfconf-query", "-c", "xfce4-desktop",
                                  "-p", "/desktop-icons/style"],
                                 capture_output=True, text=True).stdout.strip()
            if out.isdigit():
                self._old_icons = out
        except Exception:
            pass
        try:
            open("/tmp/avery.lock", "w").write("1")
        except Exception:
            pass
        self._icons_off()
        set_wallpaper(LOCK_BG)
        GLib.timeout_add_seconds(1, self.tick)
        GLib.timeout_add(4000, self._assert_bg)
        self.connect("map-event", lambda *a: [GLib.timeout_add(d, self._center) for d in (50, 300, 900, 2000)] and False)
        GLib.timeout_add(200, self._kick)
        self._kick_n = 0
        GLib.timeout_add(600, self._kick_loop)
        GLib.timeout_add_seconds(2, self._center)
        GLib.timeout_add(120, self.present)
        # 无密码也停在锁屏，等用户按回车进入（开机必须先看到锁屏页）

    def _kick(self):
        """强制首帧提交（无合成器时新窗口常先显示成一块黑）"""
        try:
            self.queue_draw()
            if self.box is not None:
                self.box.queue_draw()
            gd = self.get_window()
            if gd is not None:
                gd.invalidate_rect(None, True)
                gd.process_updates(True)
        except Exception:
            pass
        return False

    def _kick_loop(self):
        self._kick_n += 1
        self._kick()
        return self._kick_n < 14

    def _reload_desk(self):
        subprocess.run("pkill -USR1 -x xfdesktop", shell=True, capture_output=True)

    def _icons_off(self):
        return

    def _icons_on(self):
        return

    def _center(self):
        """WM 有时忽略映射前的 CENTER，这里按屏幕尺寸强制摆到正中并置顶。"""
        try:
            W = self.get_screen().get_width()
            H = self.get_screen().get_height()
            w, h = self.get_size()
            x, y = (W - w) // 2, (H - h) // 2
            if self.get_position() != (x, y):
                self.move(x, y)
            self.set_keep_above(True)
            self.present()
        except Exception:
            pass
        return True

    def tick(self):
        now = time.localtime()
        self.clock.set_text(time.strftime("%H:%M", now))
        wd = "一二三四五六日"[now.tm_wday]
        self.date.set_text("%d 年 %d 月 %d 日  星期%s" % (now.tm_year, now.tm_mon, now.tm_mday, wd))
        return True

    def _assert_bg(self):
        set_wallpaper(LOCK_BG)
        return True

    def _auto(self):
        if not self.need_pw:
            self.finish()
        return False

    def _on_key(self, _w, e):
        name = Gdk.keyval_name(e.keyval) or ""
        if not self.need_pw and name in ("Return", "KP_Enter", "space", "Escape"):
            self.finish()
            return True
        return False

    def try_unlock(self, *_a):
        pw = self.entry.get_text() if self.need_pw else ""
        if check_password(pw):
            self.finish()
        else:
            self.err.set_text("密码不正确")
            self.entry.set_text("")
        return True

    def finish(self):
        try:
            os.unlink("/tmp/avery.lock")
        except Exception:
            pass
        self._icons_on()
        set_wallpaper(DESK_WALL)
        try:
            subprocess.Popen(["/usr/local/bin/avery-shortcuts"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             env=dict(os.environ))
        except Exception:
            pass
        try:
            subprocess.Popen(["/usr/local/bin/avery-desktop-guard"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass
        # 必须先销毁窗口再退出，否则解锁后面板会残留在屏幕上
        try:
            self.hide()
            self.destroy()
        except Exception:
            pass
        Gtk.main_quit()
        GLib.timeout_add(400, lambda: (os._exit(0), False)[1])


if __name__ == "__main__":
    Lock()
    Gtk.main()
