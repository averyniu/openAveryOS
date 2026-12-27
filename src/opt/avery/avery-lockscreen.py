#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
"""Avery 锁屏页。

设计要点（踩过的坑都记在这里）：
1. 无合成器的 X 会话里"全屏 GTK 窗口"首帧经常不提交，表现为开机纯色/黑屏；
2. 于是锁屏画面改为「预制图片 + xfdesktop 壁纸」：本程序用 ImageMagick 把
   当前时间/日期/提示画到壁纸图上，再用 xfconf 把它设为桌面壁纸——xfdesktop
   自己绘制，任何分辨率下都一定可见（实机已验证）；
3. 键盘用「1×1 小窗口 + 整屏键盘抓取」接收，不依赖可见控件绘制；
4. 默认没有密码：回车/空格/Esc 直接进桌面；在设置里设过密码则必须输对才能进；
5. 解锁后换回默认蓝色壁纸，删除 /tmp/avery.lock（胶囊据此恢复显示）。
"""
import os
import re
import time
import crypt
import subprocess

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gdk, GLib

USER = "avery"
WALL = "/usr/share/backgrounds/avery-wallpaper.png"
FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
PAGE = "/tmp/avery-lock-page.png"
LOG = os.environ.get("AVERY_LOCK_LOG") or os.path.expanduser("~avery/avery-lock.log")


def log(msg):
    try:
        with open(LOG, "a") as f:
            f.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))
    except Exception:
        pass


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
    for m in monitors():
        for key in ("/image-path", "/workspace0/last-image", "/workspace1/last-image",
                    "/workspace2/last-image", "/workspace3/last-image"):
            subprocess.run(["xfconf-query", "-c", "xfce4-desktop", "-p", m + key, "-s", path],
                           timeout=8, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for w in range(4):
            subprocess.run(["xfconf-query", "-c", "xfce4-desktop",
                            "-p", "%s/workspace%d/image-style" % (m, w), "-s", "3"],
                           timeout=8, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def render_page(w, h, need_pw):
    now = time.localtime()
    clock = time.strftime("%H:%M", now)
    wd = "一二三四五六日"[now.tm_wday]
    date = "%d 年 %d 月 %d 日  星期%s" % (now.tm_year, now.tm_mon, now.tm_mday, wd)
    hint = "请输入密码 · 回车解锁" if need_pw else "没有密码 · 按回车进入"
    c = max(96, int(h * 0.203))      # 时钟字号
    d = max(22, int(h * 0.041))      # 日期字号
    s = max(18, int(h * 0.037))      # 提示字号
    b = max(16, int(h * 0.030))      # 品牌字号
    cmd = ["convert", WALL,
           "-resize", "%dx%d^" % (w, h), "-gravity", "center", "-extent", "%dx%d" % (w, h),
           "-modulate", "50,95", "-font", FONT, "-gravity", "north",
           "-fill", "#8f9bb3", "-pointsize", str(b), "-annotate", "+0+%d" % int(h * 0.072),
           "AVERY OS  ·  24.04 LTS",
           "-fill", "white", "-pointsize", str(c), "-annotate", "+0+%d" % int(h * 0.139),
           clock,
           "-fill", "#cfd7e8", "-pointsize", str(d), "-annotate", "+0+%d" % int(h * 0.380),
           date,
           "-fill", "#e8ecf6", "-pointsize", str(s), "-annotate", "+0+%d" % int(h * 0.468),
           hint,
           PAGE]
    try:
        subprocess.run(cmd, timeout=20, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    except Exception as e:
        log("render failed %s" % e)
        return False
    return os.path.exists(PAGE)


class Lock(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.set_decorated(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_resizable(False)
        self.need_pw = has_password()
        self.stay = bool(os.environ.get("AVERY_LOCK_STAY"))

        scr = self.get_screen()
        self.sw, self.sh = scr.get_width(), scr.get_height()

        try:
            open("/tmp/avery.lock", "w").write("1")
        except Exception:
            pass

        # 1) 画锁屏页并设为壁纸
        if render_page(self.sw, self.sh, self.need_pw):
            set_wallpaper(PAGE)
            log("page rendered %dx%d need_pw=%s" % (self.sw, self.sh, self.need_pw))
        else:
            set_wallpaper("/usr/share/backgrounds/avery-lock-bg.png")
            log("fallback lock-bg")

        # 2) 1×1 焦点窗口（只为收键盘，画面交给壁纸）
        self.set_default_size(1, 1)
        self.add(Gtk.Label(label=""))
        self.move(0, max(0, self.sh - 1))
        self.show_all()

        # 3) 需要密码时再叠一个输入窗（尺寸可控、实机能画出来）
        self.entry = None
        if self.need_pw:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            box.set_border_width(18)
            e = Gtk.Entry()
            e.set_visibility(False)
            e.set_width_chars(18)
            e.set_placeholder_text("输入密码后按回车")
            e.connect("activate", self.try_unlock)
            box.pack_start(e, False, False, 0)
            self.entry = e
            win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
            win.set_decorated(False)
            win.set_keep_above(True)
            win.set_skip_taskbar_hint(True)
            win.add(box)
            win.set_default_size(420, 120)
            win.set_position(Gtk.WindowPosition.CENTER)
            win.show_all()
            self.pw_win = win

        self.connect("key-press-event", self._on_key)
        self.connect("destroy", lambda *a: Gtk.main_quit())
        self._grab_n = 0
        GLib.timeout_add(300, self._grab)
        GLib.timeout_add(900, self._retick)
        GLib.timeout_add_seconds(20, self._refresh)
        log("lock ready")

    def _grab(self):
        """开机就要能按回车：整屏抓键盘，焦点强制给锁屏窗口。"""
        self._grab_n += 1
        try:
            self.present()
            if self.entry is not None:
                self.pw_win.present()
                self.entry.grab_focus()
            else:
                gd = self.get_window()
                seat = Gdk.Display.get_default().get_default_seat()
                seat.grab(gd, Gdk.SeatCapabilities.KEYBOARD, False, None, None, None)
                gd.focus(Gdk.CURRENT_TIME)
        except Exception as e:
            log("grab err %s" % e)
        return self._grab_n < 8

    def _retick(self):
        """开机第一帧壁纸可能还没被 xfdesktop 应用，重写一次更保险。"""
        if render_page(self.sw, self.sh, self.need_pw):
            set_wallpaper(PAGE)
        return False

    def _refresh(self):
        """每 20 秒刷新一次时间（换壁纸图片，时钟继续走）。"""
        if render_page(self.sw, self.sh, self.need_pw):
            set_wallpaper(PAGE)
        return True

    def _on_key(self, _w, e):
        name = Gdk.keyval_name(e.keyval) or ""
        if self.need_pw:
            return False
        if name in ("Return", "KP_Enter", "space", "Escape"):
            self.finish()
            return True
        return False

    def try_unlock(self, *_a):
        pw = self.entry.get_text() if self.entry is not None else ""
        if check_password(pw):
            self.finish()
        else:
            log("bad password")
            self.entry.set_text("")
        return True

    def finish(self):
        try:
            os.unlink("/tmp/avery.lock")
        except Exception:
            pass
        set_wallpaper(WALL)
        for cmd in ("/usr/local/bin/avery-shortcuts", "/usr/local/bin/avery-desktop-guard"):
            try:
                subprocess.Popen([cmd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 env=dict(os.environ))
            except Exception:
                pass
        log("unlocked")
        # 必须先销毁窗口再退出，否则解锁后会残留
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
