#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
"""Avery 胶囊任务栏 v6

设计要点（与微软式任务栏不同的地方）：
  · 胶囊悬浮条：只在下缘出现，圆角由 X Shape 裁切，不依赖合成器（省 CPU 也好看）
  · 「启动器」= 胶囊正上方弹出的面板（不是圆盘、不是全屏菜单）：左边应用网格，右边实时文件搜索
  · 每个窗口按钮就是任务项：左键切换、中键关闭、右键菜单（最小化 / 关闭 / 强制结束）
  · 时钟：时:分 + 年月日 星期，用本地时间格式化，不再每个 tick 去 fork date 进程
  · 系统托盘式入口合并到胶囊右端：电源菜单里含任务管理器 / 设置 / 锁屏 / 重启
"""
import sys, os, time, subprocess, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gdk, GLib, Pango, GdkPixbuf

import averylib as L
from averylib import t

try:
    import cairo
    HAVE_CAIRO = True
except Exception:
    HAVE_CAIRO = False

RADIUS = 28
CSS = b"""
.dockbox { background-color: #14171f; padding: 9px 16px; }
.dockbox button { background: transparent; border: none; box-shadow: none;
                  padding: 6px 9px; border-radius: 16px; color: #eef1f7; }
.dockbox button:hover { background-color: #2b3245; }
.dockbox button:active { background-color: #3a4b6e; }
.dockbox button:checked { background-color: #2b3245; }
.dockbox label { color: #eef1f7; font-size: 13px; }
.dockbox .clock { font-size: 18px; font-weight: 700; color: #ffffff; }
.dockbox .date { font-size: 11px; color: #9aa3b5; }
.dockbox .net { font-size: 12px; color: #9aa3b5; }
.dockbox .winbtn { font-size: 12px; padding: 7px 12px; }
.dockbox .aibtn { border-radius: 14px; padding: 4px 6px; }
.dockbox .aibtn.idle0 { background-color: #1b1f2b; }
.dockbox .ws { font-size: 12px; color: #9aa3b5; padding: 0 6px; }
.dockbox separator { background-color: #333a4d; min-width: 1px; }

.launcher { background-color: #191d27; border: 1px solid #333a4d; }
.launcher entry { background: #11141b; color: #eef1f7; border: 1px solid #333a4d;
                  border-radius: 10px; padding: 7px 10px; font-size: 14px; }
.launcher flowboxchild { border-radius: 12px; padding: 6px; }
.launcher flowboxchild:hover { background-color: #262c3b; }
.launcher flowboxchild:selected { background-color: #3355cc; }
.launcher label { color: #eef1f7; font-size: 12px; }
.launcher .hint { color: #7d8698; font-size: 11px; }
.launcher .title { color: #ffffff; font-size: 13px; font-weight: 600; }
.thumb { background-color: #191d27; border: 1px solid #3a4358; border-radius: 12px; padding: 8px; }
.thumb label { color: #eef1f7; font-size: 12px; }
.thumb button { background: #2b3245; color: #eef1f7; border: none; border-radius: 8px;
                padding: 5px 10px; font-size: 12px; }
.thumb button:hover { background: #3a4b6e; }
.moremenu { background-color: #191d27; border: 1px solid #3a4358; border-radius: 12px; padding: 8px; }
.moremenu label { color: #eef1f7; font-size: 12px; }
.moremenu button { background: #2b3245; color: #eef1f7; border: none; border-radius: 8px;
                   padding: 4px 9px; font-size: 12px; }
.moremenu button:hover { background: #3a4b6e; }
"""

def sh(cmd, timeout=8):
    return L.run(cmd, timeout)


# ------------------------------------------------------------------ 圆角裁切
def round_region(w, h, r=RADIUS):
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


def round_window(win, r=RADIUS):
    def apply(*_a):
        alloc = win.get_allocation()
        reg = round_region(alloc.width, alloc.height, r)
        if reg:
            try:
                win.shape_combine_region(reg)
            except Exception:
                try:
                    win.get_window().shape_combine_region(reg, 0, 0)
                except Exception:
                    pass
    win.connect("size-allocate", apply)
    GLib.timeout_add(120, lambda: (apply(), False)[1])


# ------------------------------------------------------------------ 启动器
class Launcher(Gtk.Window):
    """胶囊正上方的启动面板：应用网格 + 实时文件搜索"""

    W, H = 640, 452

    def __init__(self, apps, on_launch, on_close=None):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.apps = apps
        self.on_launch = on_launch
        self.on_close = on_close
        self.tiles = []

        self.set_decorated(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_above(True)
        self.set_accept_focus(True)
        self.set_type_hint(Gdk.WindowTypeHint.POPUP_MENU)
        self.set_resizable(False)
        self.set_default_size(self.W, self.H)
        self.set_size_request(self.W, -1)
        self.get_style_context().add_class("launcher")
        round_window(self)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        root.set_margin_top(12); root.set_margin_bottom(10)
        root.set_margin_start(12); root.set_margin_end(12)
        self.add(root)

        # 搜索框
        self.entry = Gtk.Entry()
        self.entry.set_placeholder_text(L.tr("搜索应用或文件…   （输入即搜，Esc 关闭）"))
        self.entry.connect("changed", self.on_type)
        self.entry.connect("activate", self.on_enter)
        root.pack_start(self.entry, False, False, 0)

        # 应用网格
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sw.set_min_content_height(300)
        self.flow = Gtk.FlowBox()
        self.flow.set_valign(Gtk.Align.START)
        self.flow.set_max_children_per_line(4)
        self.flow.set_min_children_per_line(4)
        self.flow.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.flow.set_column_spacing(6)
        self.flow.set_row_spacing(2)
        self.flow.set_homogeneous(True)
        self.flow.connect("child-activated", self.on_child)
        sw.add(self.flow)
        root.pack_start(sw, True, True, 0)

        self.hint = Gtk.Label()
        self.hint.get_style_context().add_class("hint")
        self.hint.set_xalign(0)
        self.hint.set_text(L.tr("↑↓←→ 选择 · Enter 打开 · Esc 关闭"))
        root.pack_start(self.hint, False, False, 0)

        self.filter("")
        self.show_all()
        self.entry.grab_focus()
        self.connect("key-press-event", self.on_key)
        self.connect("focus-out-event", lambda *a: (self.close_me(), False)[1])
        GLib.timeout_add(150, self.watch_pointer)

    # ---- 过滤 ----
    def filter(self, q, file_mode=False):
        for ch in self.flow.get_children():
            self.flow.remove(ch)
        self.tiles = []
        q = q.strip().lower()
        if file_mode:
            self.hint.set_text(L.tr("回车：在文件里搜索「%s」 · Esc 关闭") % q)
            self.flow.show_all()
            return
        items = []
        for a in self.apps:
            hay = (a["_name"] + " " + a.get("_generic", "") + " " + a.get("Comment", "") + " " +
                   a["_exec"] + " " + a.get("Keywords", "")).lower()
            if not q or q in hay:
                items.append(a)
            if len(items) >= 120:
                break
        if not items and q:
            fake = {"_name": L.tr("在文件里搜索「%s」") % q, "_exec": "", "_file": True, "_q": q, "Icon": "system-search"}
            items = [fake]
        for a in items:
            self.flow.add(self.tile(a))
        self.flow.show_all()
        first = self.flow.get_child_at_index(0)
        if first:
            self.flow.select_child(first)
        if q:
            self.hint.set_text(L.tr("找到 %d 项 · Enter 打开 · Esc 关闭") % len(items))
        else:
            self.hint.set_text(L.tr("共 %d 个应用 · 输入文字可搜索应用和文件 · Esc 关闭") % len(items))

    def tile(self, a):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        px = L.icon_pix(a.get("Icon"), 40)
        if px:
            box.pack_start(Gtk.Image.new_from_pixbuf(px), False, False, 0)
        else:
            lbl = Gtk.Label(label=(a["_name"][:1] or "?"))
            box.pack_start(lbl, False, False, 0)
        name = a["_name"]
        if len(name) > 10:
            name = name[:9] + "…"
        lab = Gtk.Label(label=name)
        lab.set_ellipsize(Pango.EllipsizeMode.END)
        lab.set_justify(Gtk.Justification.CENTER)
        box.pack_start(lab, False, False, 0)
        b = Gtk.FlowBoxChild()
        b.set_tooltip_text(a["_name"] + (L.tr("（%s）") % a["_generic"] if a.get("_generic") else ""))
        b.add(box)
        b.app = a
        self.tiles.append(b)
        return b

    def selected_app(self):
        ch = self.flow.get_selected_children()
        return ch[0].app if ch else None

    def on_child(self, flow, child):
        self.pick(child.app)

    def on_enter(self, *a):
        q = self.entry.get_text().strip()
        app = self.selected_app()
        if app and (not q or not app.get("_file")):
            self.pick(app)
        elif app and app.get("_file"):
            self.pick(app)
        elif q:
            self.pick({"_name": q, "_exec": "", "_file": True})

    def pick(self, a):
        if a.get("_file"):
            q = a.get("_q") or a["_name"]
            L.spawn("avery-search --query '%s'" % q.replace("'", ""))
        else:
            self.on_launch(a)
        self.close_me()

    def on_key(self, w, e):
        k = e.keyval
        if k == Gdk.KEY_Escape:
            self.close_me()
            return True
        if k in (Gdk.KEY_Down, Gdk.KEY_Up, Gdk.KEY_Left, Gdk.KEY_Right,
                 Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab) and not self.entry.is_focus():
            return False
        if k in (Gdk.KEY_Down, Gdk.KEY_Up):
            cur = self.flow.get_selected_children()
            idx = self.flow.get_children().index(cur[0]) if cur else -1
            n = self.flow.get_children()
            step = 4 if k == Gdk.KEY_Down else -4
            if 0 <= idx + step < len(n):
                self.flow.select_child(n[idx + step])
            return True
        return False

    def on_type(self, w):
        self.filter(w.get_text())

    def watch_pointer(self):
        try:
            ptr = Gdk.Display.get_default().get_default_seat().get_pointer()
            scr, px, py, mask = ptr
        except Exception:
            return True
        wx, wy = self.get_position()
        ww, wh = self.get_size()
        if not (wx <= px <= wx + ww and wy <= py <= wy + wh):
            # 允许在胶囊上移动而不关闭
            if py < wy - 4:
                self.close_me()
                return False
        return True

    def close_me(self):
        if self.on_close:
            self.on_close()
        self.destroy()


# ------------------------------------------------------------------ 胶囊

# ------------------------------------------------------------------ 悬停缩略图
def grab_thumb(wid, width=320):
    """用 ImageMagick 抓窗口缩略图；最小化/无合成时返回 None。"""
    try:
        p = "/tmp/avery-thumb-%s.png" % wid
        L.run("import -window %s -resize %dx 'PNG32:%s' 2>/dev/null" % (wid, width, p), 4)
        if os.path.exists(p) and os.path.getsize(p) > 2000:
            return GdkPixbuf.Pixbuf.new_from_file(p)
    except Exception:
        pass
    return None


class ThumbPopup(Gtk.Window):
    """悬停窗口按钮时立即弹出的缩略图卡片：缩略图 + 标题 + 关闭/最小化"""

    def __init__(self, dock):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.dock = dock
        self.wid = None
        self.set_decorated(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_above(True)
        self.set_accept_focus(False)
        self.set_type_hint(Gdk.WindowTypeHint.TOOLTIP)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.get_style_context().add_class("thumb")
        self.add(box)
        self.img = Gtk.Image()
        box.pack_start(self.img, False, False, 0)
        self.title = Gtk.Label(label="")
        self.title.set_xalign(0)
        self.title.set_ellipsize(Pango.EllipsizeMode.END)
        self.title.set_max_width_chars(34)
        box.pack_start(self.title, False, False, 0)
        row = Gtk.Box(spacing=6)
        b1 = Gtk.Button(label=L.tr("关闭窗口"))
        b1.connect("clicked", lambda *a: self.act("close"))
        b2 = Gtk.Button(label=L.tr("最小化"))
        b2.connect("clicked", lambda *a: self.act("min"))
        row.pack_start(b1, True, True, 0)
        row.pack_start(b2, True, True, 0)
        box.pack_start(row, False, False, 0)
        self.connect("enter-notify-event", lambda *a: (self.dock.cancel_thumb_hide(), False)[1])
        self.connect("leave-notify-event", lambda *a: (self.dock.queue_thumb_hide(), False)[1])

    def show_for(self, wid, title, anchor_widget):
        self.wid = wid
        self.title.set_text(title)
        px = grab_thumb(wid)
        if px:
            self.img.set_from_pixbuf(px)
            self.img.show()
        else:
            self.img.hide()
        self.show_all()
        if not px:
            self.img.hide()
        self.queue_resize()
        GLib.idle_add(self._reposition, anchor_widget)
        return True

    def _reposition(self, anchor_widget):
        try:
            a = anchor_widget.get_allocation()
            ok, ax, ay = anchor_widget.get_window().get_origin()
            wx, wy = self.dock.get_position()
            dw, dh = self.dock.get_size()
            req = self.get_preferred_size()[1]
            w, h = req.width, req.height
            x = wx + a.x + a.width // 2 - w // 2
            y = wy - h - 8
            scr = self.dock.get_screen()
            x = max(4, min(x, scr.get_width() - w - 4))
            y = max(4, y)
            self.move(x, y)
        except Exception:
            pass
        return False

    def act(self, what):
        if not self.wid:
            return
        if what == "close":
            # 胶囊只做"关窗口"，不替用户杀进程（彻底结束走任务管理器，v106 定稿）
            self.dock.close_window(self.wid)
        else:
            self.dock.minimize(self.wid)
        self.hide()
        GLib.timeout_add(400, self.dock.refresh_windows)


class Dock(Gtk.Window):
    @property
    def always(self):
        """固定显示 = 未开自动隐藏。与设置页共用 dock.json 的同一个 autohide 字段。"""
        return not getattr(self, "autohide", False)

    def __init__(self):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.apps = L.installed_apps()
        self.pinned_children = []
        self.win_buttons = {}
        self.launcher = None
        self._win_menu = None

        self.set_decorated(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_above(True)
        self.set_accept_focus(False)
        self.set_type_hint(Gdk.WindowTypeHint.DOCK)
        self.set_title("Avery Dock")

        prov = Gtk.CssProvider()
        prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(self.get_screen(), prov,
                                                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        outer = Gtk.EventBox()
        outer.set_visible_window(False)
        outer.connect("button-press-event", self.on_dock_click)
        self.add(outer)
        self.box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        self.box.get_style_context().add_class("dockbox")
        outer.add(self.box)

        # 启动器按钮
        self.box.pack_start(self.mkbtn("avery-dock", L.tr("启动器 / Launcher"),
                                       self.toggle_launcher, size=32), False, False, 0)
        self.box.pack_start(self.mkbtn("avery-search", t("search"),
                                       self.open_search, size=27), False, False, 0)

        # 控制中心：紧跟搜索，一块面板管所有开关与工具（Ctrl+Alt+C）
        self.cc_btn = Gtk.Button()
        self.cc_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.cc_btn.set_tooltip_text(L.tr("控制中心 · 免打扰/护眼/深色/录屏/截屏/计算器（Ctrl+Alt+C）"))
        try:
            _px = GdkPixbuf.Pixbuf.new_from_file_at_scale(
                "/usr/share/avery/cc-icons/cc.png", 28, 28, True)
            self.cc_btn.set_image(Gtk.Image.new_from_pixbuf(_px))
        except Exception:
            self.cc_btn.set_label("CC")
        self.cc_btn.connect("clicked", lambda *a: self.toggle_control_center())
        self.box.pack_start(self.cc_btn, False, False, 0)

        # 总菜单：只多一个按钮，点开划出二级菜单（消息/输入法/音量/电池/任务中心/截屏/录屏）
        self.qm_btn = Gtk.Button()
        self.qm_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.qm_btn.set_tooltip_text(L.tr("快捷菜单 · 消息/输入法/音量/电池/任务中心/截屏/录屏（Ctrl+Alt+Q）"))
        try:
            _px2 = GdkPixbuf.Pixbuf.new_from_file_at_scale(
                "/usr/share/avery/cc-icons/menu.png", 28, 28, True)
            self.qm_btn.set_image(Gtk.Image.new_from_pixbuf(_px2))
        except Exception:
            self.qm_btn.set_label("≡")
        self.qm_btn.connect("clicked", lambda *a: self.toggle_quickmenu())
        self.box.pack_start(self.qm_btn, False, False, 0)
        for a in self.pinned():
            b = self.app_btn(a)
            self.box.pack_start(b, False, False, 0)
            self.pinned_children.append(b)

        self.sep = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
        self.sep.set_margin_start(5); self.sep.set_margin_end(5)
        self.box.pack_start(self.sep, False, False, 0)

        self.winbox = Gtk.Box(spacing=2)
        self.box.pack_start(self.winbox, False, False, 0)
        self.placeholder = Gtk.Label(label="")
        self.winbox.pack_start(self.placeholder, False, False, 0)

        spacer = Gtk.Box(); spacer.set_size_request(8, -1)
        self.box.pack_start(spacer, False, False, 0)

        # AI 专属位：固定占位。配置过 Key 就是彩色入口；没配就是暗色占位（点击进设置）
        self.ai_btn = self.mkbtn("avery-ai", t("ai_chat"), self.open_ai, size=29)
        self.ai_btn.get_style_context().add_class("aibtn")
        self.box.pack_start(self.ai_btn, False, False, 0)

        # 工作空间指示器（点击循环切换，右键选具体工作区）
        # 初始值必须读真实工作区数，写死 "1/4" 会在只有 1 个工作区时显示假数据（v106 修）
        try:
            _c, _n = L.ws_state()
            _ws0 = "%d/%d" % (_c + 1, _n)
        except Exception:
            _ws0 = "1/1"
        self.ws_lbl = Gtk.Label(label=_ws0)
        self.ws_lbl.get_style_context().add_class("ws")
        self.ws_lbl.set_tooltip_text(L.tr("工作空间：左键下一个 · 右键选择（Ctrl+Alt+←/→）"))
        ws_ev = Gtk.EventBox(); ws_ev.set_visible_window(False); ws_ev.add(self.ws_lbl)
        ws_ev.connect("button-press-event", self.ws_event)
        self.box.pack_start(ws_ev, False, False, 0)

        # 状态
        self.net_lbl = Gtk.Label(label="")
        self.net_lbl.get_style_context().add_class("net")
        self.box.pack_start(self.net_lbl, False, False, 0)

        # 时钟（两行）
        clk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        clk.set_margin_start(6); clk.set_margin_end(4)
        self.clock = Gtk.Label(label="")
        self.clock.get_style_context().add_class("clock")
        self.date = Gtk.Label(label="")
        self.date.get_style_context().add_class("date")
        clk.pack_start(self.clock, False, False, 0)
        clk.pack_start(self.date, False, False, 0)
        ev = Gtk.EventBox(); ev.set_visible_window(False)
        ev.add(clk)
        ev.connect("button-press-event", lambda *a: (self.power_menu(), True)[1])
        self.box.pack_start(ev, False, False, 0)

        self.box.pack_start(self.mkbtn("avery-settings", t("settings"),
                                       self.open_settings, size=27), False, False, 0)

        self.visible_now = True
        # 锁屏/全屏演示时必须真正 withdraw 窗口，不能只把它移到屏幕外：
        # DOCK + keep_above 在部分 Xfwm4 组合下仍会盖住全屏应用。
        self.overlay_suppressed = False
        self.hide_timer = 0
        # 默认常显（用户要求：胶囊始终在屏幕正下方、居中对称）；需要自动隐藏可在 dock.json 里设 autohide=true
        self.autohide = bool(L.load_json("dock.json", {}).get("autohide", False))
        self.thumb = None
        self.thumb_timer = 0
        self.perf_low = False
        try:
            self.perf_low = open(os.path.expanduser("~/.config/avery/perf")).read().strip() == "low"
        except Exception:
            pass
        self.more_btn = None
        self.win_rows = []
        self.connect("destroy", Gtk.main_quit)
        self.update_ai_btn()
        self.refresh_static()
        self.show_all()
        self.update_ai_btn()
        round_window(self)
        # 首帧防黑：窗口映射后立即强制整窗重绘若干次（合成器就绪前容易只画形状不画内容）
        self.connect("map-event", self._on_map)
        for _ms in (120, 600):
            GLib.timeout_add(_ms, self._kick)
        GLib.idle_add(self.bootstrap)
        GLib.timeout_add_seconds(2, self.tick)
        # 只有一个指针/全屏监视器；重复定时器会互相覆盖隐藏状态。
        GLib.timeout_add(250, self.pointer_watch)
        GLib.timeout_add_seconds(3, self.refresh_windows)
        # 返回值必须是 False，否则 GLib 会把 timeout_add 的 id 当真值，变成每 300ms 永不停的重复定时器
        self.get_screen().connect("size-changed",
                                  lambda *a: (GLib.timeout_add(300, self.place), False)[1])

    # ---------------- 构建 ----------------
    def pinned(self):
        """按 desktop 文件名精确匹配（早先用的模糊匹配会把"批量重命名"当成文件管理器）。"""
        want = ["firefox.desktop", "thunar.desktop", "xfce4-terminal.desktop",
                "org.xfce.mousepad.desktop", "mousepad.desktop",
                "org.gnome.TextEditor.desktop"]
        out = []
        extra = L.load_json("dock.json", {}).get("pinned", [])
        if extra:
            for a in self.apps:
                cls = (a.get("_generic") or os.path.basename(os.path.splitext(a.get("_path") or "")[0])).lower()
                if cls in extra or a.get("StartupWMClass", "").lower() in extra:
                    if a not in out:
                        out.append(a)
        for w in want:
            for a in self.apps:
                if a.get("_path") and os.path.basename(a["_path"]) == w:
                    out.append(a)
                    break
            if len(out) >= 5:
                break
        return out

    def mkbtn(self, icon, tip, cb, size=28):
        b = Gtk.Button()
        b.set_relief(Gtk.ReliefStyle.NONE)
        b.set_tooltip_text(tip)
        px = L.icon_pix(icon, size)
        if px:
            b.set_image(Gtk.Image.new_from_pixbuf(px))
        else:
            b.set_label(tip[:2])
        b.connect("clicked", lambda *a: cb())
        return b

    def app_btn(self, a):
        b = Gtk.Button()
        b.set_relief(Gtk.ReliefStyle.NONE)
        tip = a["_name"]
        if a.get("_generic") and a["_generic"] not in tip:
            tip = "%s（%s）" % (tip, a["_generic"])
        b.set_tooltip_text(tip)
        ic = a.get("Icon")
        if "firefox" in (a.get("_exec") or "") + (ic or ""):
            px = L.icon_pix("/opt/firefox/browser/chrome/icons/default/default128.png", 34) or L.icon_pix(ic, 34)
        else:
            px = L.icon_pix(ic, 34)
        if px:
            b.set_image(Gtk.Image.new_from_pixbuf(px))
        else:
            b.set_label(a["_name"][:2])
        b.connect("clicked", lambda *ar: self.launch(a))
        return b

    # ---------------- 行为 ----------------
    def launch(self, a):
        ex = a["_exec"]
        if ex.startswith(("avery-", "/usr/local/bin")):
            L.spawn(ex)
        else:
            L.spawn("%s >/dev/null 2>&1" % ex)
        GLib.timeout_add(1000, self.refresh_windows)

    def toggle_launcher(self):
        """启动器是常驻独立进程（焦点、搜索都更可靠），这里只负责触发它。"""
        self.visible_now = True
        self.place()
        L.spawn("avery-launcher --toggle")

    def on_launcher_closed(self):
        self.launcher = None

    def open_search(self):
        L.spawn("avery-search")

    def open_settings(self):
        L.spawn("avery-settings")

    def toggle_quickmenu(self):
        """快捷菜单：开着就关，没开就拉起。"""
        try:
            rc = subprocess.run(["pgrep", "-f", "avery-quickmenu.py"],
                                capture_output=True, text=True, timeout=4)
            pids = [x for x in rc.stdout.split() if x.strip()]
        except Exception:
            pids = []
        if pids:
            for pid in pids:
                try:
                    os.kill(int(pid), 15)
                except Exception:
                    pass
            return
        L.spawn("avery-quickmenu")

    def toggle_control_center(self):
        """已开着就关掉，没开就拉起来——dock 上一个按钮来回切。"""
        try:
            rc = subprocess.run(["pgrep", "-f", "avery-control-center.py"],
                                capture_output=True, text=True, timeout=4)
            pids = [x for x in rc.stdout.split() if x.strip()]
        except Exception:
            pids = []
        if pids:
            for pid in pids:
                try:
                    os.kill(int(pid), 15)
                except Exception:
                    pass
            return
        L.spawn("avery-control-center")

    def open_taskmgr(self):
        L.spawn("avery-taskmgr")

    def open_ai(self):
        if not L.ai_ready():
            L.spawn("avery-settings --page ai")
            return
        L.spawn("avery-ai")

    def update_ai_btn(self):
        """AI 有专属位：未配置时置灰但仍可点（点了直接进设置里的 AI 页）。"""
        ctx = self.ai_btn.get_style_context()
        if L.ai_ready():
            ctx.remove_class("idle0")
            self.ai_btn.set_opacity(1.0)
            self.ai_btn.set_tooltip_text(t("ai_chat") + L.tr("（已就绪 · Ctrl+Alt+A）"))
        else:
            ctx.add_class("idle0")
            self.ai_btn.set_opacity(0.45)
            self.ai_btn.set_tooltip_text(L.tr("AI 未配置 · 点击填写 API 地址与 Key"))

    # ---------------- 系统菜单 ----------------
    def power_menu(self, widget=None, event=None):
        m = Gtk.Menu()
        items = [
            (t("taskmgr"), self.open_taskmgr),
            (t("settings"), self.open_settings),
            (t("search"), self.open_search),
            (None, None),
            (t("lock"), lambda: L.spawn("avery-lockscreen")),
            (t("logout"), lambda: L.spawn("xfce4-session-logout --logout --fast")),
            (t("reboot"), lambda: L.spawn("xfce4-session-logout --reboot --fast")),
            (t("shutdown"), lambda: L.spawn("xfce4-session-logout --halt --fast")),
            (None, None),
            (t("autohide") if self.always else t("always_show"), self.toggle_always),
        ]
        for label, cb in items:
            if label is None:
                m.append(Gtk.SeparatorMenuItem())
                continue
            it = Gtk.MenuItem(label=label)
            it.connect("activate", lambda w, f=cb: f())
            m.append(it)
        m.show_all()
        m.popup_at_pointer(event)
        return True

    def toggle_always(self):
        """与设置页「固定显示」共用 autohide 字段：改状态前先读整份 JSON，保留 pinned/scale 等键。"""
        self.autohide = not self.autohide
        data = L.load_json("dock.json", {}) or {}
        data["autohide"] = self.autohide
        data.pop("always", None)   # 旧版遗留字段，避免与新状态打架
        L.save_json("dock.json", data)
        self.visible_now = True
        self.place()

    def ws_event(self, w, e):
        if e.button == 3:
            cur, n = L.ws_state()
            m = Gtk.Menu()
            for i in range(n):
                it = Gtk.MenuItem(label=("● " if i == cur else "   ") + L.tr("工作区 %d") % (i + 1))
                it.connect("activate", lambda _w, k=i: (L.spawn("avery-ws %d" % (k + 1)),
                                                        GLib.timeout_add(500, self.tick)))
                m.append(it)
            m.append(Gtk.SeparatorMenuItem())
            it = Gtk.MenuItem(label=L.tr("工作空间管理（设置）"))
            it.connect("activate", lambda *a: L.spawn("avery-settings --page desktop"))
            m.append(it)
            m.show_all()
            m.popup_at_pointer(e)
            return True
        L.spawn("avery-ws next")
        GLib.timeout_add(500, self.tick)
        return True

    def on_dock_click(self, w, e):
        if e.button == 3:
            self.power_menu(w, e)
            return True
        return False

    # ---------------- 状态 ----------------
    def refresh_static(self):
        kind, dev = L.net_state()
        txt = {"wifi": "Wi-Fi", "wired": L.tr("有线"), "none": L.tr("离线")}[kind]
        bat = L.battery()
        if bat is not None:
            txt += "  %d%%" % bat
        self.net_lbl.set_text(txt)
        self.net_lbl.set_tooltip_text(L.tr("网络：%s %s") % (txt, dev))
        now = time.localtime()
        self.clock.set_text(time.strftime("%H:%M", now))
        if L.ui_lang() == "zh":
            wd = "一二三四五六日"[now.tm_wday]
            self.date.set_text("%d年%d月%d日 周%s" % (now.tm_year, now.tm_mon, now.tm_mday, wd))
        else:
            _mon = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][now.tm_mon - 1]
            _wd = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][now.tm_wday]
            self.date.set_text("%s %02d, %s" % (_mon, now.tm_mday, _wd))

    def tick(self):
        self.refresh_static()
        try:
            cur, n = L.ws_state()
            self.ws_lbl.set_text("%d/%d" % (cur + 1, n))
        except Exception:
            pass
        return True

    def refresh_windows(self):
        out = sh("wmctrl -l 2>/dev/null")
        rows = []
        for line in out.splitlines():
            p = line.split(None, 3)
            if len(p) >= 4:
                title = p[3]
                if title in ("Avery Dock",) or "avery-dock" in title.lower():
                    continue
                if title in ("Avery 启动器", "Avery Launcher") or "avery launcher" in title.lower():
                    continue
                # xfdesktop 的"桌面"窗口不是真窗口，别放进任务区
                if title.strip() in ("桌面", "Desktop", "xfdesktop"):
                    continue
                rows.append((p[0], title))
        self.win_rows = rows
        max_btn = 6
        shown = rows[:max_btn]
        keep = [w for w, _ in shown]
        changed = False
        for wid, title in shown:
            b = self.win_buttons.get(wid)
            if b is not None and not getattr(b, "_icon_done", False):
                # 首次创建时 WM_CLASS 可能还没就绪（或图标主题慢），后续轮询补上正确图标
                self.set_win_icon(b, wid)
            if b is None:
                b = Gtk.Button()
                b.set_relief(Gtk.ReliefStyle.NONE)
                b.get_style_context().add_class("winbtn")
                b.set_tooltip_text(title)
                self.set_win_icon(b, wid)
                b.connect("clicked", lambda w, i=wid: sh("wmctrl -i -a " + i))
                b.connect("button-press-event", self.win_button_event, wid)
                b.connect("enter-notify-event", self.win_hover_on, wid)
                b.connect("leave-notify-event", lambda *a: (self.queue_thumb_hide(), False)[1])
                b.show()
                self.winbox.pack_start(b, False, False, 0)
                self.win_buttons[wid] = b
                changed = True
        # 关掉的窗口必须整颗移除，胶囊才会跟着变短
        for wid in list(self.win_buttons):
            if wid not in keep:
                self.win_buttons.pop(wid).destroy()
                changed = True
        # 重排，关闭后不留空位；只比较窗口按钮（排除 placeholder / +N 按钮，否则恒不相等会每 3 秒全量重排）
        order = [self.win_buttons[w] for w in keep if w in self.win_buttons]
        cur = [c for c in self.winbox.get_children()
               if c is not self.placeholder and c is not getattr(self, "more_btn", None)]
        if cur != order:
            for i, c in enumerate(order):
                self.winbox.reorder_child(c, i + 1)   # 0 号位留给 placeholder
            changed = True
        # 超过 6 个：折叠成 "+N" 二级菜单（可滑动）
        extra = max(0, len(rows) - max_btn)
        mb = getattr(self, "more_btn", None)
        if extra > 0:
            if mb is None:
                mb = Gtk.Button(label="+%d" % extra)
                mb.set_relief(Gtk.ReliefStyle.NONE)
                mb.get_style_context().add_class("winbtn")
                mb.set_tooltip_text(L.tr("还有 %d 个窗口 · 点开看全部（可滑动）") % extra)
                mb.connect("clicked", self.show_more)
                mb.show()
                self.winbox.pack_start(mb, False, False, 0)
                self.more_btn = mb
                changed = True
            else:
                mb.set_label("+%d" % extra)
                mb.set_tooltip_text(L.tr("还有 %d 个窗口 · 点开看全部（可滑动）") % extra)
        elif mb is not None:
            mb.destroy()
            self.more_btn = None
            changed = True
        if changed:
            self.box.queue_resize()
            GLib.idle_add(self.place)
            GLib.timeout_add(160, self._apply_shape)
        return True

    def win_class(self, wid):
        # 全屏监视器 250ms 一拍，每次都 fork xprop 在 2 核虚拟机上白耗 CPU。
        # 同一个窗口 1 秒内复用结果（窗口关闭/切换后 wid 变了，缓存自然失效）。
        cache = getattr(self, "_cls_cache", None)
        if cache is None:
            cache = self._cls_cache = {}
        hit = cache.get(wid)
        if hit and time.time() - hit[0] < 1.0:
            return hit[1]
        try:
            out = sh("xprop -id %s WM_CLASS 2>/dev/null" % wid)
        except Exception:
            return ""
        if "=" not in out:
            return ""
        v = out.split("=", 1)[1]
        parts = [x.strip().strip('"') for x in v.split(",") if x.strip()]
        res = parts[-1].lower() if parts else ""
        self._cls_cache[wid] = (time.time(), res)
        if len(self._cls_cache) > 64:
            self._cls_cache.clear()
        return res

    def _app_icon_map(self):
        """窗口 WM_CLASS → 应用清单里的图标名/路径。很多应用 WM_CLASS 与图标名不一致
        （比如 "Gnome-terminal" vs org.gnome.Terminal），只按 cls 查图标就对不上（v111 修）。"""
        mp = getattr(self, "_win_icon_map", None)
        if mp is not None:
            return mp
        mp = {}
        for a in self.apps:
            icon = a.get("Icon") or ""
            if not icon:
                continue
            keys = set()
            for k in ("StartupWMClass", "_generic"):
                v = (a.get(k) or "").strip().lower()
                if v:
                    keys.add(v)
            base = os.path.basename(a.get("_path") or "").replace(".desktop", "").lower()
            if base:
                keys.add(base)
            nm = (a.get("_name") or "").strip().lower()
            if nm:
                keys.add(nm)
            for k in keys:
                mp.setdefault(k, icon)
        self._win_icon_map = mp
        return mp

    def _real_icon_pix(self, names, size=26):
        """只返回真实存在的图标（miss 返回 None，便于判断是否还需要重试）。"""
        try:
            from gi.repository import Gtk as _Gtk
            theme = _Gtk.IconTheme.get_default()
        except Exception:
            theme = None
        for n in names:
            if not n:
                continue
            if n.startswith("/"):
                if os.path.exists(n):
                    px = L.icon_pix(n, size)
                    if px:
                        return px
                continue
            if theme is not None and theme.has_icon(n):
                px = L.icon_pix(n, size)
                if px:
                    return px
            elif not n.startswith("/") and not n.startswith("avery") \
                    and theme is not None and theme.has_icon(n + "-symbolic"):
                # 老图标名只剩 symbolic 版（新版 Adwaita / Papirus）：照样用
                px = L.icon_pix(n, size)
                if px:
                    return px
            elif n.startswith("avery"):
                px = L.icon_pix(n, size)
                if px:
                    return px
        return None

    def window_icon_names(self, wid):
        cls = self.win_class(wid)
        names = []
        if cls:
            mapped = self._app_icon_map().get(cls)
            if mapped:
                names.append(mapped)
            names += [cls, cls + "-symbolic"]
        return names

    def set_win_icon(self, btn, wid):
        """胶囊里的窗口按钮显示应用图标：优先用 .desktop 的 Icon（WM_CLASS 精确匹配），
        其次图标主题同名图标；首次建按钮时 xprop 可能还拿不到 WM_CLASS，下次轮询再补。"""
        names = self.window_icon_names(wid)
        px = self._real_icon_pix(names, 26) if names else None
        if px is None:
            px = self._real_icon_pix(["application-x-executable"], 26)
        if btn.get_image() is not None:
            btn.set_image(None)
        if px is not None:
            btn.set_image(Gtk.Image.new_from_pixbuf(px))
            btn.set_label("")
            btn._icon_done = bool(self.win_class(wid))
        else:
            cls = self.win_class(wid)
            btn.set_label((cls[:2] if cls else L.tr("窗")))
            btn._icon_done = False

    def pin_window(self, wid):
        """右键把当前窗口对应的应用固定到胶囊（写 dock.json 的 pinned 列表）。"""
        cls = self.win_class(wid)
        data = L.load_json("dock.json", {})
        cur = data.get("pinned", [])
        key = cls or ("win:" + wid)
        if key in cur:
            cur.remove(key)
        else:
            cur.append(key)
        data["pinned"] = cur
        L.save_json("dock.json", data)
        GLib.timeout_add(300, self.rebuild_pinned)

    def rebuild_pinned(self):
        for c in list(self.pinned_children):
            self.box.remove(c)
        self.pinned_children = []
        for a in self.pinned():
            b = self.app_btn(a)
            b.show()
            self.box.pack_start(b, False, False, 0)
            self.box.reorder_child(b, 2 + len(self.pinned_children))
            self.pinned_children.append(b)
        GLib.idle_add(self.place)
        return False

    def show_more(self, *_a):
        # 再点一次 +N 就收起
        if getattr(self, "more_pop", None):
            try:
                self.more_pop.destroy()
            except Exception:
                pass
            self.more_pop = None
            return
        pop = Gtk.Window(type=Gtk.WindowType.POPUP)
        self.more_pop = pop
        pop.set_decorated(False)
        pop.set_skip_taskbar_hint(True)
        pop.set_keep_above(True)
        pop.set_type_hint(Gdk.WindowTypeHint.POPUP_MENU)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        outer.get_style_context().add_class("moremenu")
        pop.add(outer)
        hrow = Gtk.Box(spacing=6)
        head = Gtk.Label(label=L.tr("全部窗口（%d）") % len(self.win_rows))
        head.set_xalign(0)
        hrow.pack_start(head, True, True, 0)
        bx = Gtk.Button(label=L.tr("✕ 收起"))
        bx.connect("clicked", lambda *a: (self._close_more()))
        hrow.pack_start(bx, False, False, 0)
        outer.pack_start(hrow, False, False, 0)
        scr = Gtk.ScrolledWindow()
        scr.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scr.set_size_request(430, min(360, 44 * max(3, len(self.win_rows))))
        lst = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        scr.add(lst)
        outer.pack_start(scr, True, True, 0)
        for wid, title in self.win_rows:
            r = Gtk.Box(spacing=6)
            lb = Gtk.Label(label=title[:38])
            lb.set_xalign(0)
            lb.set_ellipsize(Pango.EllipsizeMode.END)
            r.pack_start(lb, True, True, 0)
            b1 = Gtk.Button(label=L.tr("切换"))
            b1.connect("clicked", lambda _w, i=wid, p=pop: (sh("wmctrl -i -a " + i), p.destroy()))
            b2 = Gtk.Button(label=L.tr("关闭"))
            b2.connect("clicked", lambda _w, i=wid, p=pop: (sh("wmctrl -i -c " + i),
                                                           p.destroy(),
                                                           GLib.timeout_add(300, self.refresh_windows)))
            r.pack_start(b1, False, False, 0)
            r.pack_start(b2, False, False, 0)
            lst.pack_start(r, False, False, 0)
        pop.connect("destroy", lambda *a: setattr(self, "more_pop", None))
        pop.show_all()
        try:
            wx, wy = self.get_position()
            req = pop.get_preferred_size()[1]
            pop.move(max(4, wx + 8), max(4, wy - req.height - 8))
        except Exception:
            pass

    def _close_more(self):
        try:
            if getattr(self, "more_pop", None):
                self.more_pop.destroy()
        except Exception:
            pass
        self.more_pop = None

    def win_hover_on(self, w, e, wid):
        if self.perf_low:          # 低性能档：不抓缩略图，省掉每次悬停的一次整窗截图
            return False
        self.cancel_thumb_hide()
        title = dict(getattr(self, "win_rows", [])).get(wid, "")
        if not title:
            return False
        if self.thumb is None:
            self.thumb = ThumbPopup(self)
        self.thumb.show_for(wid, title, w)
        return False

    def cancel_thumb_hide(self):
        if getattr(self, "thumb_timer", 0):
            GLib.source_remove(self.thumb_timer)
            self.thumb_timer = 0

    def queue_thumb_hide(self):
        self.cancel_thumb_hide()
        self.thumb_timer = GLib.timeout_add(220, self._hide_thumb)

    def _hide_thumb(self):
        self.thumb_timer = 0
        if self.thumb is not None:
            self.thumb.hide()
        return False

    def wm_state(self, wid):
        out = sh("xprop -id %s _NET_WM_STATE 2>/dev/null" % wid)
        return out or ""

    def is_hidden(self, wid):
        return "HIDDEN" in self.wm_state(wid).upper()

    def is_active(self, wid):
        out = sh("xprop -root _NET_ACTIVE_WINDOW 2>/dev/null")
        return wid.lower() in (out or "").lower()

    def restore(self, wid):
        """先摘掉 hidden 再激活——只调 -a 对已最小化的窗口无效，这就是"点了没反应"的原因。"""
        sh("wmctrl -i -r %s -b remove,hidden" % wid)
        sh("wmctrl -i -a %s" % wid)
        sh("wmctrl -i -R %s" % wid)

    @staticmethod
    def _dec(wid):
        try:
            return str(int(str(wid), 0))
        except Exception:
            return ""

    def minimize(self, wid):
        """真正最小化：wmctrl 的 add,hidden 只是 unmaps，不算最小化状态，
        窗口管理器/Alt+Tab 行为就不一致（"最小化有时候不对"）（v106 修）"""
        dec = self._dec(wid)
        if dec and sh("xdotool windowminimize %s 2>/dev/null; echo $?" % dec).endswith("0"):
            return
        sh("wmctrl -i -r %s -b add,hidden" % wid)

    def close_window(self, wid):
        """WM_DELETE_WINDOW 正常关窗；个别窗口不响应 wmctrl 时再补一次 xdotool，
        避免右键菜单点“关闭窗口”没反应（v111 修）。"""
        sh("wmctrl -i -c %s 2>/dev/null" % wid)
        GLib.timeout_add(600, self._close_fallback, wid)

    def _close_fallback(self, wid):
        alive = sh("wmctrl -l 2>/dev/null")
        if wid and wid.lower() in alive.lower():
            dec = self._dec(wid)
            if dec:
                sh("xdotool windowclose %s 2>/dev/null" % dec)
        return False

    def restore_min(self, wid):
        dec = self._dec(wid)
        if dec:
            sh("xdotool windowmap %s 2>/dev/null" % dec)
            sh("xdotool windowactivate %s 2>/dev/null" % dec)
        self.restore(wid)

    def win_button_event(self, w, e, wid):
        if e.button == 1:
            if self.is_hidden(wid):
                self.restore(wid)          # 最小化 → 还原
            elif self.is_active(wid):
                self.minimize(wid)         # 已是当前窗口 → 最小化
            else:
                sh("wmctrl -i -a " + wid)  # 其它窗口 → 切过去
            GLib.timeout_add(320, self.refresh_windows)
            return True
        if e.button == 2:
            sh("wmctrl -i -c " + wid)
            return True
        if e.button == 3:
            m = Gtk.Menu()
            hidden = self.is_hidden(wid)
            items = []
            # 菜单项既能是命令串，也能直接给函数：最小化/还原必须走同一套逻辑
            if hidden:
                items.append((L.tr("还原窗口"), lambda: self.restore_min(wid)))
            else:
                items.append((L.tr("最小化到胶囊"), lambda: self.minimize(wid)))
            items.append((L.tr("激活到当前工作区"), "wmctrl -i -a " + wid))
            # 只关窗口；要真杀进程请去任务管理器（那里能看清进程树再决定）
            items.append((L.tr("关闭窗口"), lambda i=wid: (self.close_window(i),
                                                   GLib.timeout_add(450, self.refresh_windows))))
            items.append((L.tr("彻底结束进程（打开任务管理器）"), "avery-taskmgr"))
            for label, cmd in items:
                it = Gtk.MenuItem(label=label)
                it.connect("activate", lambda _w, c=cmd: (
                    c() if callable(c) else L.spawn(c),
                    GLib.timeout_add(400, self.refresh_windows)))
                m.append(it)
            m.append(Gtk.SeparatorMenuItem())
            it = Gtk.MenuItem(label=L.tr("固定到胶囊（右键可取消）"))
            it.connect("activate", lambda _w: self.pin_window(wid))
            m.append(Gtk.SeparatorMenuItem())
            m.append(it)
            # 局部变量菜单在 Python GC 后会被销毁，菜单项时灵时不灵 — 存到 self 上保活
            self._close_win_menu()
            self._win_menu = m
            m.show_all()
            m.popup_at_pointer(e)
            return True

    def _close_win_menu(self):
        try:
            if getattr(self, "_win_menu", None) is not None:
                self._win_menu.destroy()
        except Exception:
            pass
        self._win_menu = None
        return False

    def _monitor_geo(self):
        """胶囊所在显示器的几何区域。多屏时按"当前指针所在屏"算，
        旧版用 screen 总宽居中，双屏会把胶囊放在两屏缝隙上（v107 修）。"""
        try:
            disp = Gdk.Display.get_default()
            px, py = 1, 1
            try:
                p = self._ptr()
                if p:
                    px, py = p[0], p[1]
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
            if g.width > 1 and g.height > 1:
                return g.x, g.y, g.width, g.height
        except Exception:
            pass
        scr = self.get_screen()
        return 0, 0, scr.get_width(), scr.get_height()

    def place(self):
        if self.overlay_suppressed:
            return False
        self.update_ai_btn()
        req = self.get_preferred_size()[1]
        w, h = max(req.width, 240), max(req.height, 60)
        alloc = self.get_allocation()
        need = alloc.width <= 1 or abs(alloc.width - w) > 1 or abs(alloc.height - h) > 1
        if need:
            self.resize(w, h)
            # 先让尺寸生效，下一轮再用真实宽度居中；否则会用旧宽度算出偏移
            GLib.timeout_add(90, self._center)
            return False
        self._center()
        return False

    def _center(self):
        mx, my, W, H = self._monitor_geo()
        alloc = self.get_allocation()
        w, h = alloc.width, alloc.height
        if w <= 1 or h <= 1:
            return False
        x = mx + max(0, (W - w) // 2)
        y = (my + H - h - 10) if self.visible_now else (my + H + 8)
        self.move(x, y)
        GLib.idle_add(self._apply_shape)
        return False

    def _on_map(self, *a):
        self._kick()
        for d in (60, 200, 500, 1200, 2500):
            GLib.timeout_add(d, self.place)
        return False

    def _apply_shape(self):
        """按当前分配尺寸重算圆角区域。窗口移动/变宽后必须重算，
        否则会残留旧形状——这是胶囊出现黑边、缺角、只露半截的直接原因。"""
        try:
            w = self.get_allocated_width(); h = self.get_allocated_height()
            reg = round_region(w, h, RADIUS)
            if reg:
                self.shape_combine_region(reg)
        except Exception:
            pass
        return False

    def _kick(self):
        """强制整窗重绘：解决冷启动首帧胶囊只见黑底、点一下才出现内容的问题。"""
        try:
            self.queue_draw()
            self.box.queue_draw()
            gd = self.get_window()
            if gd is not None:
                gd.invalidate_rect(None, True)
                gd.process_updates(True)
        except Exception:
            pass
        return False

    def _ensure_pos(self):
        if self.overlay_suppressed:
            return True
        try:
            # 与 _center 一致：按指针所在显示器的几何居中，不能用整屏宽高（双屏会被拽回主屏中心）
            mx, my, W, H = self._monitor_geo()
            alloc = self.get_allocation()
            w, h = alloc.width, alloc.height
            if w <= 1 or h <= 1:
                req = self.get_preferred_size()[1]
                w, h = max(req.width, 240), max(req.height, 60)
            tx = mx + max(0, (W - w) // 2)
            ty = (my + H - h - 10) if self.visible_now else (my + H + 8)
            pos = self.get_position()
            if pos != (tx, ty):
                self.move(tx, ty)
                gd = self.get_window()
                if gd is not None and self.get_position() != (tx, ty):
                    try:
                        gd.move(tx, ty)
                    except Exception:
                        pass
        except Exception:
            pass
        return True

    def _redraw_after_resize(self):
        self.queue_draw()
        if self.thumb is not None:
            self.thumb.hide()
        return False

    def bootstrap(self):
        self.place()
        GLib.timeout_add(1500, self._ensure_pos)
        GLib.timeout_add_seconds(3, self._ensure_pos)
        GLib.timeout_add(800, self.place)
        GLib.timeout_add(2500, self.refresh_windows)
        GLib.timeout_add(400, self.check_cmd)
        return False

    def check_cmd(self):
        """Super 键由 xfce 快捷键写入 /tmp/avery-launcher.cmd 触发（不依赖 dbus）"""
        if os.path.exists("/tmp/avery-launcher.cmd"):
            try:
                os.unlink("/tmp/avery-launcher.cmd")
            except Exception:
                pass
            self.toggle_launcher()
        return True

    # ---------------- 自动隐藏 ----------------
    def _ptr(self):
        try:
            ptr = Gdk.Display.get_default().get_default_seat().get_pointer()
            scr, px, py, mask = ptr
            return px, py, scr.get_height()
        except Exception:
            return None

    def _fs_state(self):
        """活动窗口是否全屏（或是否是系统锁屏）；读不到窗口状态时必须当作不是，
        不能因为一次读取失败就永久隐藏胶囊。"""
        c = getattr(self, "_fs_cache", None)
        if c and time.time() - c[0] < 0.2:
            return c[1]
        v = self._fs_state_uncached()
        self._fs_cache = (time.time(), v)
        return v

    def _fs_state_uncached(self):
        try:
            act = subprocess.run(["xprop", "-root", "_NET_ACTIVE_WINDOW"],
                                 capture_output=True, text=True, timeout=0.5).stdout
            wid = act.strip().split()[-1]
            if not wid.startswith("0x") or wid == "0x0":
                return False
            # 系统锁屏（light-locker / xscreensaver / xfce4-screensaver）必须盖住胶囊，
            # 不能只看它是不是 fullscreen：不同版本对 _NET_WM_STATE 的写法不一样。
            cls = self.win_class(wid)
            if any(k in cls for k in ("light-locker", "xscreensaver", "xfce4-screensaver",
                                      "gnome-screensaver", "i3lock")):
                return True
            st = subprocess.run(["xprop", "-id", wid, "_NET_WM_STATE"],
                                capture_output=True, text=True, timeout=0.5).stdout
            if "_NET_WM_STATE_FULLSCREEN" not in st:
                return False
            # 自研桌面层本身也是 fullscreen；它不是演示窗口，不能因此永久藏胶囊。
            typ = subprocess.run(["xprop", "-id", wid, "_NET_WM_WINDOW_TYPE"],
                                 capture_output=True, text=True, timeout=0.5).stdout
            if "_NET_WM_WINDOW_TYPE_DESKTOP" in typ or "_NET_WM_WINDOW_TYPE_DOCK" in typ:
                return False
            # 多屏：副屏放全屏视频时，本屏的胶囊不该跟着消失（v111 修）
            try:
                mx, my, mw, mh = self._monitor_geo()
                cx, cy = mx + mw // 2, my + mh // 2
                geo = subprocess.run(["xdotool", "getwindowgeometry", "--shell", wid],
                                     capture_output=True, text=True, timeout=0.5).stdout
                kv = {}
                for line in geo.splitlines():
                    if "=" in line:
                        k, v = line.split("=", 1)
                        kv[k.strip()] = v.strip()
                if "X" in kv and "Y" in kv and "WIDTH" in kv and "HEIGHT" in kv:
                    gx, gy = int(kv["X"]), int(kv["Y"])
                    gw, gh = int(kv["WIDTH"]), int(kv["HEIGHT"])
                    if not (gx <= cx <= gx + gw and gy <= cy <= gy + gh):
                        return False
            except Exception:
                pass
            return True
        except Exception:
            return False

    def _set_overlay_suppressed(self, suppressed):
        """锁屏/全屏时彻底隐藏，普通最大化则保持浮动置顶。"""
        suppressed = bool(suppressed)
        if suppressed == self.overlay_suppressed:
            return
        self.overlay_suppressed = suppressed
        self.cancel_thumb_hide()
        self._close_more()
        if self.thumb is not None:
            self.thumb.hide()
        if suppressed:
            self.visible_now = False
            self.hide()       # 真正撤出屏幕；不是 move 到 H+8
        else:
            self.visible_now = not getattr(self, "autohide", False) or self.always
            self.show()
            self.place()

    def pointer_watch(self):
        locked = os.path.exists("/tmp/avery.lock")
        fs = False if locked else self._fs_state()
        self._fs = fs
        self._set_overlay_suppressed(locked or fs)
        if locked or fs:
            return True
        if not getattr(self, "autohide", False):
            if not self.visible_now:
                self.visible_now = True
                self.place()
            return True
        p = self._ptr()
        if not p:
            return True
        px, py, H = p
        if self.launcher or self.always:
            if not self.visible_now:
                self.visible_now = True
                self.place()
            return True
        wx, wy = self.get_position()
        ww, wh = self.get_size()
        # 已展开时看"是否贴着胶囊上沿"，隐藏时看"是否到底边"；双屏下都不会误判
        near = (py >= wy - 6) if self.visible_now else (py >= H - 6)
        over = (wx <= px <= wx + ww) and (wy - 2 <= py <= wy + wh + 2)
        if near and not self.visible_now:
            self.visible_now = True
            self.place()
        elif self.visible_now and not over and not near:
            if self.hide_timer == 0:
                self.hide_timer = GLib.timeout_add(700, self.maybe_hide)
        return True

    def maybe_hide(self):
        self.hide_timer = 0
        if not getattr(self, "autohide", False):
            return False
        if self.launcher or self.always:
            return False
        p = self._ptr()
        if not p:
            return False
        px, py, H = p
        wx, wy = self.get_position()
        ww, wh = self.get_size()
        over = (wx <= px <= wx + ww) and (wy - 2 <= py <= wy + wh + 2)
        if not over and py < H - 6:
            self.visible_now = False
            self.place()
        return False


LOCK_PATH = "/tmp/avery-dock.lock"

def single_instance():
    """同一会话只允许一个胶囊进程。"""
    import fcntl
    global _lock_fd
    _lock_fd = open(LOCK_PATH, "w")
    try:
        fcntl.flock(_lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except Exception:
        return False
    _lock_fd.write(str(os.getpid()))
    _lock_fd.flush()
    return True


def main():
    args = sys.argv[1:]
    if "--toggle-launcher" in args:
        # 已有实例则通过 dbus-free 方式触发：写信号文件，由主进程轮询
        open("/tmp/avery-launcher.cmd", "w").close()
        return
    if not single_instance():
        return
    try:
        Dock()
        Gtk.main()
    except Exception:
        import traceback
        with open("/tmp/avery-dock.err", "w") as f:
            f.write(traceback.format_exc())


if __name__ == "__main__":
    main()
