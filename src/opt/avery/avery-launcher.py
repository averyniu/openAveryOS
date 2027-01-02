#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
"""Avery 启动器（常驻进程，胶囊正上方弹出）

为什么单独一个进程：
  · 胶囊本身不算普通窗口（Dock hint + 不接受焦点），在里面弹子窗口容易拿不到键盘焦点；
  · 独立常驻进程把应用列表、文件索引都缓存在内存里，Super 一按就是毫秒级出现。

用法：
  avery-launcher            # 常驻（已在跑就直接唤醒它）
  avery-launcher --toggle   # 切换显示/隐藏
  avery-launcher --quit
"""
import os, sys, math, time, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gtk, Gdk, GLib, Pango  # noqa: E402

import averylib as L
from averylib import t

try:
    import cairo
    HAVE_CAIRO = True
except Exception:
    HAVE_CAIRO = False

CMD_FILE = "/tmp/avery-launcher.cmd"
DOCK_H = 78          # 胶囊高度（与 avery-dock 的 60~78 一致）
QFILE = "/tmp/avery-launcher.q"
PID_FILE = "/tmp/avery-launcher.pid"
WD = 760
HT = 486
R = 22
INDEX = "/run/avery/index.txt"

CSS = """
/* Avery 启动面板：深色玻璃底 + 品牌橙强调色（自有视觉，不复刻任何厂商 UI） */
.lp { background-color: #14171f; border: 1px solid #2f3550; border-radius: 16px; }
.lp entry {
    background: #0f1219; color: #eef1f7;
    border: 1px solid #313855; border-radius: 10px;
    padding: 10px 12px; font-size: 14px; caret-color: #ff7a4d;
}
.lp entry:focus { border-color: #ff7a4d; }
.lp list { background: transparent; }
.lp row { background: transparent; padding: 0; border-radius: 8px; }
.lp row:hover { background-color: #212636; }
.lp row:selected { background-color: #2b3550; }
.lp row:selected label { color: #ffffff; }
.lp label { color: #eef1f7; font-size: 13px; }
.lp .sub { color: #9aa3b5; font-size: 11px; }
.lp .head { color: #ff9a70; font-size: 11px; font-weight: 700; }
.lp .hint { color: #7d8698; font-size: 11px; }
.lp separator { background-color: #2a3044; min-height: 1px; }
"""


def rrect_region(w, h, r=R):
    if not HAVE_CAIRO or w <= 0 or h <= 0:
        return None
    surf = cairo.ImageSurface(cairo.FORMAT_A1, w, h)
    cr = cairo.Context(surf)
    cr.new_sub_path()
    cr.arc(w - r, r, r, -math.pi / 2, 0)
    cr.arc(w - r, h - r, r, 0, math.pi / 2)
    cr.arc(r, h - r, r, math.pi / 2, math.pi)
    cr.arc(r, r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()
    cr.fill()
    surf.flush()
    return Gdk.cairo_region_create_from_surface(surf)


class Launcher(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.set_decorated(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_above(True)
        self.set_accept_focus(True)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.set_resizable(False)
        self.set_default_size(WD, HT)
        self.set_title(L.tr("Avery 启动器"))
        self.get_style_context().add_class("lp")
        self.apps = L.installed_apps()
        self.files = []
        self.file_ts = 0
        self.rows = []      # (kind, payload)
        self.visible = False

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.set_margin_top(13); outer.set_margin_bottom(11)
        outer.set_margin_start(13); outer.set_margin_end(13)
        self.add(outer)

        head = Gtk.Box(spacing=8)
        self.entry = Gtk.Entry()
        self.entry.set_placeholder_text(L.tr("搜索应用和文件…"))
        # 每敲一个键就整页重建 40+ 行会卡；合并成 120ms 一次刷新（v111 优化）
        self._search_id = 0
        self.entry.connect("changed", self._on_search_changed)
        self.entry.connect("key-press-event", self.on_key)
        head.pack_start(self.entry, True, True, 0)
        outer.pack_start(head, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sw.set_shadow_type(Gtk.ShadowType.NONE)
        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.set_activate_on_single_click(False)
        self.listbox.connect("row-activated", self.on_activate)
        sw.add(self.listbox)
        outer.pack_start(sw, True, True, 0)

        self.hint = Gtk.Label()
        self.hint.get_style_context().add_class("hint")
        self.hint.set_xalign(0)
        self.hint.set_text(L.tr("↑↓ 选择 · Enter 打开 · Esc 关闭"))
        outer.pack_start(self.hint, False, False, 0)

        self.connect("key-press-event", self.on_key)
        self.connect("size-allocate", self.on_alloc)
        self.connect("delete-event", lambda *a: (self.hide_me(), True)[1])
        GLib.timeout_add(220, self.watch)
        self.refresh()

    def _on_search_changed(self, *_a):
        if self._search_id:
            try:
                GLib.source_remove(self._search_id)
            except Exception:
                pass
        self._search_id = GLib.timeout_add(120, self._do_search)

    def _do_search(self):
        self._search_id = 0
        self.refresh()
        return False

    # ---------------- 圆角
    def on_alloc(self, w, alloc):
        reg = rrect_region(alloc.width, alloc.height)
        if reg:
            try:
                self.shape_combine_region(reg)
            except Exception:
                pass

    # ---------------- 文件索引（进程内直接读，不 spawn）
    def load_files(self):
        now = time.time()
        if self.files and now - self.file_ts < 30:
            return
        out = []
        try:
            with open(INDEX, "r", encoding="utf-8", errors="ignore") as f:
                for i, line in enumerate(f):
                    if i > 60000:
                        break
                    out.append(line.rstrip("\n"))
        except Exception:
            pass
        self.files = out
        self.file_ts = now

    def match_files(self, q, limit=18):
        if not q:
            return []
        self.load_files()
        q = q.lower()
        res = []
        for p in self.files:
            if q in p.lower():
                res.append(p)
                if len(res) >= limit:
                    break
        return res

    def match_apps(self, q, limit=40):
        q = q.lower().strip()
        res = []
        for a in self.apps:
            hay = (a["_name"] + " " + a.get("_generic", "") + " " + a.get("Comment", "") +
                   " " + a["_exec"] + " " + a.get("Keywords", "")).lower()
            if not q or q in hay:
                res.append(a)
                if len(res) >= limit:
                    break
        return res

    # ---------------- 渲染
    def row(self, kind, title, sub="", icon=None, head=False):
        box = Gtk.Box(spacing=11)
        box.set_margin_top(6); box.set_margin_bottom(6)
        box.set_margin_start(9); box.set_margin_end(9)
        if head:
            lab = Gtk.Label(label=title)
            lab.get_style_context().add_class("head")
            lab.set_xalign(0)
            box.pack_start(lab, False, False, 0)
            r = Gtk.ListBoxRow()
            r.add(box)
            r.set_selectable(False)
            r.set_activatable(False)
            r.kind = None
            return r
        px = L.icon_pix(icon, 26) if icon else None
        if px:
            box.pack_start(Gtk.Image.new_from_pixbuf(px), False, False, 0)
        else:
            box.pack_start(Gtk.Image.new_from_icon_name("text-x-generic", Gtk.IconSize.BUTTON),
                           False, False, 0)
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        n = Gtk.Label(label=title)
        n.set_xalign(0)
        n.set_ellipsize(Pango.EllipsizeMode.END)
        col.pack_start(n, False, False, 0)
        if sub:
            s = Gtk.Label(label=sub)
            s.get_style_context().add_class("sub")
            s.set_xalign(0)
            s.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
            s.set_max_width_chars(80)
            col.pack_start(s, False, False, 0)
        box.pack_start(col, True, True, 0)
        r = Gtk.ListBoxRow()
        r.add(box)
        r.kind = kind
        return r

    def refresh(self):
        for c in self.listbox.get_children():
            self.listbox.remove(c)
        self.rows = []
        q = self.entry.get_text().strip()
        apps = self.match_apps(q)
        files = self.match_files(q)

        self.listbox.add(self.row("head", t("apps") if apps else L.tr("应用（无匹配）"), head=True))
        for a in apps[:24]:
            r = self.row("app", a["_name"], a.get("_generic", "") or "", a.get("Icon"))
            r.payload = a
            self.listbox.add(r)
            self.rows.append(r)

        if q:
            self.listbox.add(Gtk.Separator())
            self.listbox.add(self.row("head", L.tr("文件"), head=True))
            if files:
                for p in files:
                    name = os.path.basename(p) or p
                    r = self.row("file", name, os.path.dirname(p), "text-x-generic")
                    r.payload = p
                    self.listbox.add(r)
                    self.rows.append(r)
            else:
                r = self.row("none", L.tr("没有匹配的文件（索引可能还没建好）"))
                r.set_selectable(False)
                self.listbox.add(r)

        self.listbox.show_all()
        first = next((r for r in self.rows), None)
        if first:
            self.listbox.select_row(first)
        if q:
            self.hint.set_text(L.tr("找到 %d 个应用 / %d 个文件 · Enter 打开 · Esc 关闭")
                               % (len(apps), len(files)))
        else:
            self.hint.set_text(L.tr("显示 %d 个应用 · 输入文字可同时搜应用和文件") % len(apps))

    # ---------------- 交互
    def on_key(self, w, e):
        k = e.keyval
        if k == Gdk.KEY_Escape:
            self.hide_me()
            return True
        if k in (Gdk.KEY_Down, Gdk.KEY_Up):
            cur = self.listbox.get_selected_row()
            idx = self.rows.index(cur) if cur in self.rows else -1
            step = 1 if k == Gdk.KEY_Down else -1
            nxt = max(0, min(len(self.rows) - 1, idx + step))
            if self.rows:
                self.listbox.select_row(self.rows[nxt])
            return True
        if k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            cur = self.listbox.get_selected_row()
            if cur:
                self.activate(cur)
            return True
        return False

    def on_activate(self, lb, r):
        self.activate(r)

    def activate(self, r):
        kind = getattr(r, "kind", None)
        if kind == "app":
            a = r.payload
            self.hide_me()
            ex = a["_exec"]
            if ex.startswith(("/usr/local/bin", "avery-")):
                L.spawn(ex)
            else:
                L.spawn("%s >/dev/null 2>&1" % ex)
        elif kind == "file":
            self.hide_me()
            L.spawn("xdg-open '%s'" % r.payload.replace("'", "'\\''"))
        else:
            return

    # ---------------- 显示控制
    def place(self):
        # 多屏：贴在"当前指针所在显示器"的胶囊正上方，而不是按所有屏的总宽居中
        mx, my, sw, sh = 0, 0, 0, 0
        try:
            disp = Gdk.Display.get_default()
            px, py = 1, 1
            try:
                ptr = disp.get_default_seat().get_pointer()
                px, py = ptr[1], ptr[2]
            except Exception:
                pass
            mon = None
            try:
                mon = disp.get_monitor_at_point(px, py)
            except Exception:
                mon = None
            if mon is None:
                mon = disp.get_primary_monitor()
            g = mon.get_geometry()
            mx, my, sw, sh = g.x, g.y, g.width, g.height
        except Exception:
            pass
        if sw <= 1 or sh <= 1:
            scr = self.get_screen()
            sw, sh = scr.get_width(), scr.get_height()
        x = mx + max(0, (sw - WD) // 2)
        y = my + max(0, sh - DOCK_H - HT - 8)
        self.move(x, y)
        self.resize(WD, HT)

    def show_me(self):
        # 新装/卸载应用后不用重启启动器；averylib 自带 60 秒缓存。
        self.apps = L.installed_apps()
        self.place()
        q = ""
        if os.path.exists(QFILE):
            try:
                with open(QFILE) as f:
                    q = f.read().strip()
                os.unlink(QFILE)
            except Exception:
                q = ""
        self.entry.set_text(q)
        self.refresh()
        self.show_all()
        self.deiconify()
        self.present()
        self.visible = True
        GLib.timeout_add(60, self.grab)

    def grab(self):
        try:
            self.entry.grab_focus()
            gdkwin = self.get_window()
            if gdkwin:
                gdkwin.focus(0)
        except Exception:
            pass
        return False

    def hide_me(self):
        self.visible = False
        self.hide()

    def toggle(self):
        if self.visible:
            self.hide_me()
        else:
            self.show_me()

    def watch(self):
        # 触发文件（Super 快捷键 / 胶囊按钮写入）
        if os.path.exists(CMD_FILE):
            try:
                os.unlink(CMD_FILE)
            except Exception:
                pass
            # 胶囊搜索会同时写 QFILE：这时必须是"打开并预填"，不能 toggle。
            # 旧行为是启动了正在显示的启动器反而被关掉（v107 修）。
            if os.path.exists(QFILE):
                self.show_me()
            else:
                self.toggle()
        # 点到外面就收起
        if self.visible:
            try:
                ptr = Gdk.Display.get_default().get_default_seat().get_pointer()
                _scr, px, py, mask = ptr
                wx, wy = self.get_position()
                ww, wh = self.get_size()
                inside = wx <= px <= wx + ww and wy <= py <= wy + wh
                dock_strip = py >= wy + wh          # 胶囊区域不算外面
                if not inside and not dock_strip and mask == 0:
                    self.hide_me()
            except Exception:
                pass
        return True


def already_running():
    try:
        with open(PID_FILE) as f:
            pid = int(f.read().strip())
        os.kill(pid, 0)
        # PID 会被系统复用；必须核对确实是本启动器，避免把信号发给无关进程。
        cmd = open("/proc/%d/cmdline" % pid, "rb").read()
        return pid if b"avery-launcher.py" in cmd else 0
    except Exception:
        return 0


def ensure_daemon():
    pid = already_running()
    if not pid:
        subprocess.Popen([sys.executable, os.path.abspath(__file__)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    return pid


def main():
    args = sys.argv[1:]
    # 胶囊搜索 / 外部调用：avery-search --query 关键词
    if "--query" in args:
        i = args.index("--query")
        q = args[i + 1] if i + 1 < len(args) else ""
        try:
            with open(QFILE, "w") as f:
                f.write(q)
        except Exception:
            pass
        # 用文件消息而不是 SIGUSR1：新进程尚未装信号处理器时不会被误杀。
        open(CMD_FILE, "w").close()
        ensure_daemon()
        return
    if "--toggle" in args:
        open(CMD_FILE, "w").close()
        # 旧版在进程不在时只写 cmd 文件就退出，永远没有消费者，Super 冷启动无效。
        ensure_daemon()
        return
    if "--quit" in args:
        pid = already_running()
        if pid:
            os.kill(pid, 15)
        return
    if already_running():
        open(CMD_FILE, "w").close()
        return

    with open(PID_FILE, "w") as f:
        f.write(str(os.getpid()))

    prov = Gtk.CssProvider()
    prov.load_from_data(CSS.encode("utf-8"))
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    win = Launcher()
    import signal
    signal.signal(signal.SIGUSR1, lambda *a: GLib.idle_add(win.toggle))
    signal.signal(signal.SIGTERM, lambda *a: Gtk.main_quit())
    Gtk.main()


if __name__ == "__main__":
    main()
