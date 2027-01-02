#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
"""Avery 白板 —— 教学 / 开会用的多页画布（原创实现，纯 GTK3，不依赖 pycairo）

修复"画布全黑"的根因：上一版 draw 回调里用了 cairo 模块常量
（cairo.LINE_CAP_ROUND）。镜像内若没有 python3-cairo，这一属性访问会在
draw 回调中抛异常，GTK 就把整块 DrawingArea 留成黑色。
现在：① 线帽/连接用固定数值常量；② 导出 PNG 用 Gdk.Window 建 surface；
③ on_draw 全包 try/except，异常时画白底并提示，绝不黑屏。
"""
import os, sys, time, subprocess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import averylib as L  # noqa: E402

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, GLib, Gdk

# cairo 枚举兜底：个别环境有 pycairo、个别没有，import 失败时退回数值常量
try:
    import cairo as _cairo
    _CONTENT_COLOR = _cairo.Content.COLOR
except Exception:
    _cairo = None
    _CONTENT_COLOR = 0

# cairo 上下文：有 pycairo 时用 cairo.Context(surface)（Gdk.cairo_create 只接受 Gdk.Window，
# 旧版把 surface 传进去必然 TypeError，导出功能实际是坏的）；没有 pycairo 时退回旧写法。
def _ctx_for_surface(surf):
    if _cairo is not None:
        try:
            return _cairo.Context(surf)
        except Exception:
            pass
    try:
        return Gdk.cairo_create(surf)
    except Exception:
        return None

# cairo 枚举固定值（不 import cairo 也可用）
CAP_ROUND = 1
JOIN_ROUND = 1

COLORS = ["#111827", "#dc2626", "#2563eb", "#16a34a", "#f59e0b", "#7c3aed", "#0891b2", "#e11d48"]
PAPERS = [("纯白", "#ffffff"), ("米黄", "#fdf8ec"), ("浅灰", "#f3f4f6"), ("黑板", "#1f2937")]


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


class Page:
    def __init__(self):
        self.strokes = []      # [(pts, color, width, mode)]
        self.redo = []


class Whiteboard(Gtk.Window):
    def __init__(self):
        super().__init__(title=L.tr("Avery 白板"))
        self.set_default_size(1280, 800)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.pages = [Page()]
        self.idx = 0
        self.color = COLORS[0]
        self.width = 4
        self.mode = "pen"
        self.paper = "#ffffff"
        self.cur = None
        self.area = None
        # 离屏缓存：已落笔的笔划画进 cairo surface，鼠标移动时只重绘脏矩形，
        # 不再每个事件把整页笔划+整张网格重算一遍（v111 流畅度修复）
        self._surf = None
        self._surf_key = None
        self._dirty = None          # 待刷新的脏矩形 [x0, y0, x1, y1]
        self._flush_id = 0
        # 不靠 is_fullscreen() 猜状态；以窗管发回的 WINDOW_STATE 为准。
        self._fullscreen = False
        self.build()
        self.apply_css()

    # ------------------------------------------------------------------ UI
    def build(self):
        vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(vb)

        bar = Gtk.Box(spacing=6)
        bar.set_margin_start(8)
        bar.set_margin_end(8)
        bar.set_margin_top(8)
        bar.set_margin_bottom(4)
        bar.get_style_context().add_class("bar")
        vb.pack_start(bar, False, False, 0)

        def tb(label, tip, cb, cls=""):
            b = Gtk.Button(label=L.tr(label))
            b.set_tooltip_text(L.tr(tip))
            b.connect("clicked", lambda *_: cb())
            if cls:
                b.get_style_context().add_class(cls)
            bar.pack_start(b, False, False, 0)
            return b

        self.btn_pen = tb("✏ 画笔", "自由书写（鼠标 / 触摸笔）", lambda: self.set_mode("pen"), "tool")
        self.btn_hl = tb("🖍 荧光笔", "半透明高亮，讲重点用", lambda: self.set_mode("highlighter"), "tool")
        self.btn_er = tb("🧽 橡皮", "擦除笔迹", lambda: self.set_mode("eraser"), "tool")
        bar.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 6)

        for c in COLORS:
            b = Gtk.Button()
            b.set_size_request(26, 26)
            b.set_tooltip_text(c)
            b.get_style_context().add_class("swatch")
            b.connect("clicked", lambda _b, col=c: self.set_color(col))
            da = Gtk.DrawingArea()
            da.set_size_request(20, 20)
            da.connect("draw", self._paint_swatch, c)
            b.add(da)
            bar.pack_start(b, False, False, 0)

        bar.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 6)
        bar.pack_start(Gtk.Label(label=L.tr("粗细")), False, False, 0)
        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 40, 1)
        self.scale.set_value(self.width)
        self.scale.set_size_request(120, -1)
        self.scale.connect("value-changed", self._on_width)
        bar.pack_start(self.scale, False, False, 0)

        bar.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 6)
        tb("↶ 撤销", "撤销上一笔（Ctrl+Z）", self.undo)
        tb("↷ 重做", "重做（Ctrl+Y）", self.redo)
        tb("🗑 清空本页", "清空当前页", self.clear)
        tb("⤓ 保存PNG", "保存当前页为图片", self.save_png)
        tb("⤓ 导出", "导出全部页：PNG + PDF", self.export)
        tb("⛶ 全屏", "全屏演示（F11）", self.toggle_full)

        mid = Gtk.Box(spacing=0)
        vb.pack_start(mid, True, True, 0)

        pbar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        pbar.set_margin_start(8)
        pbar.set_margin_end(8)
        pbar.set_margin_top(8)
        pbar.get_style_context().add_class("pages")
        pbar.set_size_request(96, -1)
        mid.pack_start(pbar, False, False, 0)

        self.page_label = Gtk.Label(label=L.tr("第 1 / 1 页"))
        pbar.pack_start(self.page_label, False, False, 0)

        b_add = Gtk.Button.new_with_label(L.tr("＋ 加页"))
        b_add.connect("clicked", lambda *_: self.add_page())
        pbar.pack_start(b_add, False, False, 0)

        b_prev = Gtk.Button.new_with_label(L.tr("◀ 上一页"))
        b_prev.connect("clicked", lambda *_: self.flip(-1))
        pbar.pack_start(b_prev, False, False, 0)

        b_next = Gtk.Button.new_with_label(L.tr("下一页 ▶"))
        b_next.connect("clicked", lambda *_: self.flip(1))
        pbar.pack_start(b_next, False, False, 0)

        paper_box = Gtk.ComboBoxText()
        for name, _v in PAPERS:
            paper_box.append_text(L.tr(name))
        paper_box.set_active(0)
        paper_box.connect("changed", self._on_paper)
        pbar.pack_start(paper_box, False, False, 0)

        frame = Gtk.Frame()
        frame.get_style_context().add_class("canvas-frame")
        mid.pack_start(frame, True, True, 0)

        self.area = Gtk.DrawingArea()
        self.area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                             Gdk.EventMask.BUTTON_RELEASE_MASK |
                             Gdk.EventMask.POINTER_MOTION_MASK)
        self.area.connect("draw", self.on_draw)
        self.area.connect("button-press-event", self.on_press)
        self.area.connect("motion-notify-event", self.on_motion)
        self.area.connect("button-release-event", self.on_release)
        self.area.set_can_focus(True)
        frame.add(self.area)

        self.status = Gtk.Label(label=L.tr("左键书写 · Ctrl+Z 撤销 · F11 全屏 · 导出可合成 PDF"))
        self.status.set_xalign(0)
        self.status.set_margin_start(10)
        self.status.set_margin_end(10)
        self.status.set_margin_top(4)
        self.status.set_margin_bottom(4)
        vb.pack_start(self.status, False, False, 0)

        self.connect("key-press-event", self.on_key)
        self.connect("window-state-event", self.on_window_state)
        self.connect("destroy", Gtk.main_quit)

    def apply_css(self):
        css = b"""
        .bar { background: #ffffff; border-bottom: 1px solid #e5e7eb; }
        .bar button { border-radius: 8px; padding: 5px 9px; }
        .bar button.tool:checked, .bar button.tool:active { background: #e8efff; }
        .pages { background: #f7f8fa; border-right: 1px solid #e5e7eb; }
        .swatch { padding: 2px; border-radius: 14px; }
        """
        p = Gtk.CssProvider()
        p.load_from_data(css)
        scr = Gdk.Screen.get_default()
        if scr is not None:
            Gtk.StyleContext.add_provider_for_screen(scr, p, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    # --------------------------------------------------------------- helpers
    def page(self):
        return self.pages[self.idx]

    def set_mode(self, m):
        self.mode = m
        name = {"pen": "画笔", "highlighter": "荧光笔", "eraser": "橡皮"}[m]
        self.status.set_text(L.tr("当前工具：%s") % L.tr(name))

    def set_color(self, c):
        self.color = c
        self.mode = "pen"

    def _on_width(self, sc):
        self.width = int(sc.get_value())

    def _on_paper(self, cb):
        i = cb.get_active()
        if 0 <= i < len(PAPERS):
            self.paper = PAPERS[i][1]
            self.invalidate()
            self.area.queue_draw()

    def _paint_swatch(self, w, cr, color):
        cr.set_source_rgb(*rgb(color))
        cr.arc(10, 10, 8, 0, 6.2832)
        cr.fill()
        return False

    def _fill(self, cr, w, h, grid=True):
        cr.set_source_rgb(*rgb(self.paper))
        cr.rectangle(0, 0, w, h)
        cr.fill()
        if grid and self.paper != "#1f2937":
            cr.set_source_rgba(0.55, 0.6, 0.7, 0.13)
            cr.set_line_width(1)
            step = 32
            for x in range(0, int(w), step):
                cr.move_to(x + .5, 0)
                cr.line_to(x + .5, h)
            for y in range(0, int(h), step):
                cr.move_to(0, y + .5)
                cr.line_to(w, y + .5)
            cr.stroke()

    # ------------------------------------------------------------------ draw
    def invalidate(self):
        """页面/纸张/窗口尺寸变化后丢弃离屏缓存，下次 draw 时重建。"""
        self._surf = None
        self._surf_key = None

    def _get_surface(self, ww, hh):
        key = (self.idx, ww, hh, self.paper)
        if self._surf is not None and self._surf_key == key:
            return self._surf
        win = self.area.get_window() if self.area is not None else None
        if win is None:
            return None
        surf = win.create_similar_surface(_CONTENT_COLOR, max(1, ww), max(1, hh))
        cr = _ctx_for_surface(surf)
        if cr is None:
            return None
        self._fill(cr, ww, hh)
        for pts, color, width, mode in self.page().strokes:
            self.stroke(cr, pts, color, width, mode)
        self._surf = surf
        self._surf_key = key
        return surf

    def on_draw(self, w, cr):
        try:
            ww = max(1, w.get_allocated_width())
            hh = max(1, w.get_allocated_height())
            surf = self._get_surface(ww, hh)
            if surf is not None:
                # 不用每个 move 事件重算整页：直接贴离屏缓存的已曝光区域
                cr.set_source_surface(surf, 0, 0)
                cr.paint()
            else:
                self._fill(cr, ww, hh)
                for pts, color, width, mode in self.page().strokes:
                    self.stroke(cr, pts, color, width, mode)
            if self.cur:
                self.stroke(cr, *self.cur)
        except Exception as e:            # 绝不让异常把画布留黑
            try:
                cr.set_source_rgb(1, 1, 1)
                cr.rectangle(0, 0, w.get_allocated_width(), w.get_allocated_height())
                cr.fill()
                cr.set_source_rgb(0.8, 0.1, 0.1)
                cr.move_to(12, 24)
                cr.show_text(L.tr("白板绘制异常：%s") % e)
            except Exception:
                pass
        return False

    def stroke(self, cr, pts, color, width, mode):
        if not pts:
            return
        if mode == "eraser":
            cr.set_source_rgb(*rgb(self.paper))
            cr.set_line_width(width * 3)
        else:
            r, g, b = rgb(color)
            if mode == "highlighter":
                cr.set_source_rgba(r, g, b, 0.35)
                cr.set_line_width(width * 3.2)
            else:
                cr.set_source_rgb(r, g, b)
                cr.set_line_width(width)
        cr.set_line_cap(CAP_ROUND)
        cr.set_line_join(JOIN_ROUND)
        if len(pts) == 1:
            # 单点也要留痕（原来 line_to(+0.1) 在圆头笔帽下几乎看不见）
            cr.arc(pts[0][0], pts[0][1], max(0.7, cr.get_line_width() / 2.0), 0, 6.2832)
            cr.fill()
            return
        cr.move_to(*pts[0])
        if len(pts) == 2:
            cr.line_to(*pts[1])
        else:
            # 中点二次贝塞尔平滑：手写曲线圆顺，不再是一串生硬折线
            for i in range(1, len(pts) - 1):
                x0, y0 = pts[i]
                x1, y1 = pts[i + 1]
                cr.curve_to(x0, y0, x0, y0, (x0 + x1) / 2.0, (y0 + y1) / 2.0)
            cr.line_to(*pts[-1])
        cr.stroke()

    # ---------------------------------------------------------------- events
    def _mark_dirty(self, x0, y0, x1, y1):
        pad = int(self.width * 3.5 + 6)
        r = [min(x0, x1) - pad, min(y0, y1) - pad, max(x0, x1) + pad, max(y0, y1) + pad]
        if self._dirty is None:
            self._dirty = r
        else:
            d = self._dirty
            d[0] = min(d[0], r[0]); d[1] = min(d[1], r[1])
            d[2] = max(d[2], r[2]); d[3] = max(d[3], r[3])
        if not self._flush_id:
            self._flush_id = GLib.timeout_add(16, self._flush_draw)

    def _flush_draw(self):
        self._flush_id = 0
        d = self._dirty
        self._dirty = None
        if d and self.area is not None:
            x0 = max(0, int(d[0])); y0 = max(0, int(d[1]))
            x1 = int(d[2]); y1 = int(d[3])
            self.area.queue_draw_area(x0, y0, max(1, x1 - x0), max(1, y1 - y0))
        return False

    def on_press(self, w, ev):
        if ev.button != 1:
            return False
        if self.cur is not None:
            self._finish_stroke()
        self.cur = ([(ev.x, ev.y)], self.color, self.width, self.mode)
        w.grab_focus()          # 点画布后 F11 / Ctrl+Z 一定由白板收到
        self._mark_dirty(ev.x, ev.y, ev.x, ev.y)
        return True

    def on_motion(self, w, ev):
        if self.cur is None:
            return False
        pts = self.cur[0]
        lx, ly = pts[-1]
        # 抖动/重复事件丢掉（<0.8px），减少无意义的点与重绘
        if abs(ev.x - lx) < 0.8 and abs(ev.y - ly) < 0.8:
            return True
        pts.append((ev.x, ev.y))
        self._mark_dirty(lx, ly, ev.x, ev.y)
        return True

    def _bake(self, stroke):
        """一笔结束后直接画进离屏缓存，避免整页重建。"""
        if self._surf is None:
            return
        try:
            cr = _ctx_for_surface(self._surf)
            if cr is None:
                self.invalidate(); return
            self.stroke(cr, *stroke)
        except Exception:
            self.invalidate()

    def _finish_stroke(self):
        if self.cur is None:
            return
        pts, color, width, mode = self.cur
        self.cur = None
        if pts:
            self.page().strokes.append((pts, color, width, mode))
            self.page().redo.clear()
            self._bake((pts, color, width, mode))
        self._flush_draw()

    def on_release(self, w, ev):
        if self.cur is None:
            return False
        pts = self.cur[0]
        if abs(ev.x - pts[-1][0]) >= 0.5 or abs(ev.y - pts[-1][1]) >= 0.5:
            pts.append((ev.x, ev.y))
        self._finish_stroke()
        return True

    def on_key(self, w, ev):
        k = ev.keyval
        if k == Gdk.KEY_F11:
            self.toggle_full()
            return True
        ctrl = bool(ev.state & Gdk.ModifierType.CONTROL_MASK)
        if ctrl and k == Gdk.KEY_z:
            self.undo()
            return True
        if ctrl and k == Gdk.KEY_y:
            self.redo()
            return True
        if k == Gdk.KEY_Escape and self._fullscreen:
            self.toggle_full()
            return True
        if k == Gdk.KEY_Page_Down:
            self.flip(1)
            return True
        if k == Gdk.KEY_Page_Up:
            self.flip(-1)
            return True
        return False

    # ----------------------------------------------------------------- pages
    def add_page(self):
        self.pages.append(Page())
        self.idx = len(self.pages) - 1
        self.refresh_page()

    def flip(self, d):
        n = self.idx + d
        if 0 <= n < len(self.pages):
            self.idx = n
            self.refresh_page()

    def refresh_page(self):
        self.page_label.set_text(L.tr("第 %d / %d 页") % (self.idx + 1, len(self.pages)))
        self.invalidate()
        self.area.queue_draw()

    def undo(self):
        if self.page().strokes:
            self.page().redo.append(self.page().strokes.pop())
            self.invalidate()
            self.area.queue_draw()

    def redo(self):
        if self.page().redo:
            self.page().strokes.append(self.page().redo.pop())
            self.invalidate()
            self.area.queue_draw()

    def clear(self):
        self.page().redo = self.page().strokes[:] + self.page().redo
        self.page().strokes = []
        self.invalidate()
        self.area.queue_draw()

    def on_window_state(self, _w, ev):
        """窗管真正完成全屏/还原后更新状态，连续按 F11 不会把状态翻反。"""
        try:
            self._fullscreen = bool(ev.new_window_state & Gdk.WindowState.FULLSCREEN)
        except Exception:
            pass
        return False

    def toggle_full(self):
        if self._fullscreen:
            self.unfullscreen()
            GLib.timeout_add(300, self._force_redraw)
        else:
            # 优先在窗口所在显示器全屏，双屏时不会错误跑到主屏。
            try:
                scr = self.get_screen()
                mon = scr.get_monitor_at_window(self.get_window())
                self.fullscreen_on_monitor(scr, mon)
            except Exception:
                self.fullscreen()
            # 无合成器的 X 会话里，全屏窗口首帧有时不提交（屏幕空白）。
            # 分几个时间点强制重绘 + 抖动尺寸，促使服务器真正画出来。
            for d in (150, 400, 900, 1600):
                GLib.timeout_add(d, self._force_redraw)

    def _force_redraw(self):
        try:
            self.queue_draw()
            self.area.queue_draw()
            gd = self.get_window()
            if gd is not None:
                gd.process_updates(True)
            a = self.area.get_window()
            if a is not None:
                a.process_updates(True)
        except Exception:
            pass
        return False

    # ---------------------------------------------------------------- export
    def render_page(self, page, path):
        """把某一页画到 surface 再存 PNG：surface 由 Gdk.Window 创建，无需 import cairo。"""
        win = self.area.get_window()
        if win is None:
            raise RuntimeError(L.tr("画布尚未显示"))
        w = max(self.area.get_allocated_width(), 200)
        h = max(self.area.get_allocated_height(), 200)
        surf = win.create_similar_surface(_CONTENT_COLOR, w, h)   # CAIRO_CONTENT_COLOR
        cr = _ctx_for_surface(surf)
        if cr is None:
            raise RuntimeError(L.tr("缺少 cairo 绑定，无法导出（请安装 python3-cairo）"))
        self._fill(cr, w, h)
        for pts, color, width, mode in page.strokes:
            self.stroke(cr, pts, color, width, mode)
        surf.write_to_png(path)

    def save_png(self):
        d = Gtk.FileChooserDialog(title=L.tr("保存当前页"), parent=self, action=Gtk.FileChooserAction.SAVE)
        d.add_buttons(L.tr("取消"), Gtk.ResponseType.CANCEL, L.tr("保存"), Gtk.ResponseType.OK)
        d.set_current_name(L.tr("白板-%s.png") % time.strftime("%Y%m%d-%H%M%S"))
        d.set_do_overwrite_confirmation(True)
        try:
            pics = subprocess.run(["xdg-user-dir", "PICTURES"], capture_output=True,
                                  text=True, timeout=2).stdout.strip()
        except Exception:
            pics = ""
        pics = pics or os.path.expanduser("~/Pictures")
        d.set_current_folder(pics if os.path.isdir(pics) else os.path.expanduser("~"))
        if d.run() == Gtk.ResponseType.OK:
            try:
                self.render_page(self.page(), d.get_filename())
                self.status.set_text(L.tr("已保存：%s") % d.get_filename())
            except Exception as e:
                self.status.set_text(L.tr("保存失败：%s") % e)
        d.destroy()

    def export(self):
        out = os.path.expanduser("~/" + L.tr("白板导出-%s") % time.strftime("%Y%m%d-%H%M%S"))
        os.makedirs(out, exist_ok=True)
        files = []
        for i, p in enumerate(self.pages, 1):
            f = os.path.join(out, "page%02d.png" % i)
            try:
                self.render_page(p, f)
                files.append(f)
            except Exception as e:
                self.status.set_text(L.tr("导出失败：%s") % e)
                return
        pdf = out + ".pdf"
        ok = False
        err = ""
        for cmd in (["magick"] + files + [pdf], ["convert"] + files + [pdf]):
            try:
                subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.PIPE, timeout=120)
                ok = True
                break
            except Exception as e:
                err = str(e)
        # ImageMagick 的 policy.xml 常把 PDF 写权限禁掉，Pillow 兜底（v106 修）
        if not ok:
            try:
                from PIL import Image
                imgs = [Image.open(f).convert("RGB") for f in files]
                if imgs:
                    imgs[0].save(pdf, "PDF", save_all=True, append_images=imgs[1:])
                    ok = True
            except Exception as e:
                err = str(e)
        if ok:
            self.status.set_text(L.tr("已导出：%s （PNG+PDF）") % out)
        else:
            self.status.set_text(L.tr("已导出 PNG：%s（PDF 合成不可用：%s）") % (out, err[:80]))


def main():
    w = Whiteboard()
    w.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()
