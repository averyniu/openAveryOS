#!/usr/bin/python3
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
# avery-desktop-icons —— 自研桌面层（壁纸 + 桌面图标）
#
# 为什么不用 xfdesktop：
#   在部分虚拟显卡（QEMU 标准 VGA 等）上，xfdesktop 4.18 会在启动后 SIGSEGV，
#   结果是壁纸丢失、桌面图标消失，且会反复崩溃刷日志。既然本系统本来就要自研桌面，
#   这里直接自己画一层：一个 keep_below 的全屏窗口，底下铺壁纸，左侧摆图标。
#   胶囊 Dock 自带 always-on-top，会盖在这层之上，层级天然正确。
import os
import shlex
import subprocess
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk  # noqa: E402

WALL = "/usr/share/backgrounds/avery-wallpaper.png"
ICON = 52
COL_W = 104
TOP = 24

# 图标来源：系统图标主题里挑，缺了就用固定色块兜底
ITEMS = [
    ("回收站", "user-trash", "thunar trash:///"),
    ("文件系统", "drive-harddisk", "thunar /"),
    ("主文件夹", "user-home", "thunar ~"),
    ("工具箱", "applications-utilities", "avery-toolbox"),
    ("系统设置", "preferences-system", "avery-settings"),
    ("AI 助手", "applications-science", "avery-ai"),
]


def log(msg):
    print("[desktop-icons] %s" % msg, flush=True)


def find_icon(name):
    theme = Gtk.IconTheme.get_default()
    for n in (name, name + "-symbolic"):
        info = theme.lookup_icon(n, ICON, 0)
        if info:
            try:
                return info.load_icon()
            except Exception:
                pass
    return None


def open_app(cmd):
    try:
        # str.split() 不认引号，路径带空格/带参数的应用会被拆坏（v106 修）
        subprocess.Popen(shlex.split(cmd), start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        log("exec fail %s: %s" % (cmd, e))


class Desktop(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.set_decorated(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_accept_focus(False)
        self.set_keep_below(True)
        self.set_type_hint(Gdk.WindowTypeHint.DESKTOP)
        self.set_app_paintable(True)
        self.connect("draw", self.on_draw)
        self.connect("destroy", Gtk.main_quit)
        self.icons = self.build_icons()

    def build_icons(self):
        box = Gtk.Fixed()
        self.add(box)
        y = TOP
        for label, icon_name, cmd in ITEMS:
            btn = Gtk.Button()
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_size_request(COL_W - 16, ICON + 34)
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            pb = find_icon(icon_name)
            if pb is not None:
                img = Gtk.Image.new_from_pixbuf(
                    pb.scale_simple(ICON, ICON, GdkPixbuf.InterpType.BILINEAR))
            else:
                img = Gtk.Image.new_from_icon_name("application-x-executable",
                                                   Gtk.IconSize.DIALOG)
            inner.pack_start(img, False, False, 0)
            lab = Gtk.Label(label=label)
            lab.set_justify(Gtk.Justification.CENTER)
            inner.pack_start(lab, False, False, 0)
            btn.add(inner)
            btn.connect("clicked", lambda _b, c=cmd: open_app(c))
            box.put(btn, 12, y)
            y += ICON + 46
        return box

    def on_draw(self, widget, cr):
        w = widget.get_allocated_width()
        h = widget.get_allocated_height()
        if os.path.exists(WALL):
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file(WALL)
                sw = w / float(pb.get_width())
                sh = h / float(pb.get_height())
                s = max(sw, sh)
                pb = pb.scale_simple(int(pb.get_width() * s) + 1,
                                     int(pb.get_height() * s) + 1,
                                     GdkPixbuf.InterpType.BILINEAR)
                Gdk.cairo_set_source_pixbuf(cr, pb, (w - pb.get_width()) / 2.0,
                                            (h - pb.get_height()) / 2.0)
                cr.paint()
                return False
            except Exception as e:
                log("wall fail %s" % e)
        cr.set_source_rgb(0.09, 0.11, 0.18)
        cr.paint()
        return False


def main():
    win = Desktop()
    screen = win.get_screen()
    win.move(0, 0)
    win.set_size_request(screen.get_width(), screen.get_height())
    win.fullscreen()
    win.show_all()
    # 兜底：如果窗口管理器不给全屏，手动铺满
    GLib.timeout_add(800, lambda: (win.resize(screen.get_width(),
                                               screen.get_height()), False)[1])
    Gtk.main()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log("fatal %s" % e)
        sys.exit(1)
