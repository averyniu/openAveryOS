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
import json
import os
import shlex
import subprocess
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import averylib as L  # noqa: E402

WALL = "/usr/share/backgrounds/avery-wallpaper.png"
CUSTOM_WALL = os.path.expanduser("~/.config/avery/custom-wallpaper")
PROFILE_WALL = os.path.expanduser("~/.config/avery/profile-wallpaper")
# 桌面图标开关（设置 → 桌面和个性化）。以前设置页只改 ~/Desktop 里的 .desktop，
# 而这层画的是固定清单，所以开关按了等于没按（v107 修）。
DESK_CFG = os.path.expanduser("~/.config/avery/desktop.json")
ICON = 52
COL_W = 104
TOP = 24

# 图标来源：系统图标主题里挑，缺了就用固定色块兜底
ITEMS = [
    ("回收站", "user-trash", "thunar trash:///"),
    ("文件系统", "drive-harddisk", "thunar /"),
    ("主文件夹", "user-home", "thunar " + shlex.quote(os.path.expanduser("~"))),
    ("工具箱", "avery-toolbox", "avery-toolbox"),
    ("系统设置", "avery-settings", "avery-settings"),
    ("AI 助手", "avery-ai", "avery-ai"),
]


def log(msg):
    print("[desktop-icons] %s" % msg, flush=True)


def hidden_items():
    """返回要隐藏的图标名集合；文件坏掉就当没配过，绝不因为配置坏了不出图标。"""
    try:
        with open(DESK_CFG, encoding="utf-8") as f:
            cfg = json.load(f)
        hide = cfg.get("hide") or []
        return set(x for x in hide if isinstance(x, str))
    except Exception:
        return set()


def find_icon(name):
    # 自研图标优先按绝对路径 / /usr/share/icons/avery/<name>.png 直读：
    # 该目录不是 GTK 主题的一部分，只靠 IconTheme.lookup_icon 会漏掉并退回蓝色占位菱形（v112）。
    if name:
        for p in ([name] if name.startswith("/") else []) + [
            os.path.join("/usr/share/icons/avery", name + ".png")
        ]:
            if os.path.isfile(p):
                try:
                    return GdkPixbuf.Pixbuf.new_from_file_at_scale(p, ICON, ICON, True)
                except Exception:
                    pass
    theme = Gtk.IconTheme.get_default()
    for n in (name, name + "-symbolic"):
        if not n:
            continue
        info = theme.lookup_icon(n, ICON, 0)
        if info:
            try:
                return info.load_icon()
            except Exception:
                pass
    return None


def current_wallpaper():
    """用户自定义 > 硬件档位默认 > 系统内置默认。"""
    if os.path.isfile(CUSTOM_WALL):
        return CUSTOM_WALL
    try:
        p = open(PROFILE_WALL, encoding="utf-8").read().strip()
        if p and os.path.isfile(p):
            return p
    except Exception:
        pass
    return WALL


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
        self.box = Gtk.Fixed()
        self.add(self.box)
        self.build_icons()
        self._wall_key = None
        self._wall_scaled = None
        self._wall_sig = None

    def cfg_changed(self):
        try:
            st = os.stat(DESK_CFG)
            sig = (st.st_mtime_ns, st.st_size)
        except Exception:
            sig = (0, 0)
        if sig != getattr(self, "_desk_sig", None):
            self._desk_sig = sig
            self.build_icons()
        # 语言切换后重建图标标签（7.3.5：英文桌面图标名即时跟随）
        lang = L.ui_lang()
        if lang != getattr(self, "_lang", None):
            self._lang = lang
            self.build_icons()
        return True

    def wallpaper_changed(self):
        path = current_wallpaper()
        try:
            st = os.stat(path)
            sig = (path, st.st_mtime_ns, st.st_size)
        except Exception:
            sig = (path, 0, 0)
        if sig != self._wall_sig:
            self._wall_sig = sig
            self._wall_key = None
            self._wall_scaled = None
            self.queue_draw()
        return True

    def build_icons(self):
        box = self.box
        for ch in box.get_children():
            ch.destroy()
        hide = hidden_items()
        y = TOP
        for label, icon_name, cmd in ITEMS:
            if label in hide:
                continue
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
            lab = Gtk.Label(label=L.tr(label))
            lab.set_justify(Gtk.Justification.CENTER)
            inner.pack_start(lab, False, False, 0)
            btn.add(inner)
            btn.connect("clicked", lambda _b, c=cmd: open_app(c))
            box.put(btn, 12, y)
            y += ICON + 46
        box.show_all()
        return box

    def on_draw(self, widget, cr):
        w = widget.get_allocated_width()
        h = widget.get_allocated_height()
        path = current_wallpaper()
        if os.path.exists(path):
            try:
                key = (path, w, h)
                # 旧版每次 expose 都重新读 PNG 并缩放；移动窗口会反复触发整屏重绘。
                if self._wall_key != key or self._wall_scaled is None:
                    pb = GdkPixbuf.Pixbuf.new_from_file(path)
                    sw = w / float(pb.get_width())
                    sh = h / float(pb.get_height())
                    s = max(sw, sh)
                    pb = pb.scale_simple(max(1, int(pb.get_width() * s) + 1),
                                         max(1, int(pb.get_height() * s) + 1),
                                         GdkPixbuf.InterpType.BILINEAR)
                    self._wall_key = key
                    self._wall_scaled = pb
                pb = self._wall_scaled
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
    # 不用 fullscreen()：xfwm4 把全屏窗口放进全屏层（高于普通窗口），会逆转 keep_below，
    # 桌面层反而盖住 OOBE/对话框并拦截鼠标点击（7.3.5 QEMU 实测真 Bug）。
    # 改用 move+size_request+show 后 resize 铺满，并再断言一次 keep_below 严格置底。
    win.show_all()
    win.resize(screen.get_width(), screen.get_height())
    win.set_keep_below(True)
    # 兜底：如果窗口管理器不给全屏，手动铺满
    GLib.timeout_add(800, lambda: (win.resize(screen.get_width(),
                                               screen.get_height()), False)[1])
    GLib.timeout_add_seconds(2, win.wallpaper_changed)
    GLib.timeout_add_seconds(2, win.cfg_changed)
    Gtk.main()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log("fatal %s" % e)
        sys.exit(1)
