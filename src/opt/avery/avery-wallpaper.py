#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
"""Avery 壁纸设置 —— 桌面壁纸 + 锁屏壁纸（原创实现，全部本地图片）"""
import os, subprocess, sys, shutil
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GdkPixbuf

WALL_DIR_IMG = "/usr/share/backgrounds"
HOME_WALL = os.path.expanduser("~/图片/壁纸")
GREETER = "/etc/lightdm/lightdm-gtk-greeter.conf"
LOCK_COPY = "/usr/share/backgrounds/avery-lockscreen.png"


def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)


def apply_desktop(path):
    r = sh("xfconf-query -c xfce4-desktop -l | grep -o '/backdrop/screen0/monitor[^/]*' | sort -u")
    for m in r.stdout.split():
        sh(f'xfconf-query -c xfce4-desktop -p "{m}/image-path" -s "{path}"')
        sh(f'xfconf-query -c xfce4-desktop -p "{m}/image-style" -s 3')
        sh(f'xfconf-query -c xfce4-desktop -p "{m}/image-show" -s true')
        for w in range(4):
            sh(f'xfconf-query -c xfce4-desktop -p "{m}/workspace{w}/last-image" -s "{path}"')
            sh(f'xfconf-query -c xfce4-desktop -p "{m}/workspace{w}/image-style" -s 3')
    sh("pkill -x xfdesktop; sleep 1; (xfdesktop >/dev/null 2>&1 &)")


def apply_lock(path):
    sh(f"sudo -n cp '{path}' {LOCK_COPY}")
    sh(f"sudo -n chmod 644 {LOCK_COPY}")
    r = sh(f"sudo -n grep -q '^background=' {GREETER}")
    if r.returncode == 0:
        sh(f"sudo -n sed -i 's|^background=.*|background={LOCK_COPY}|' {GREETER}")
    else:
        sh(f"echo 'background={LOCK_COPY}' | sudo -n tee -a {GREETER} >/dev/null")
    sh(f"sudo -n sed -i 's|^#background=.*|background={LOCK_COPY}|' {GREETER}")


class Win(Gtk.Window):
    def __init__(self):
        super().__init__(title="壁纸与锁屏 · openAveryOS 7")
        self.set_default_size(900, 620)
        self.sel = None
        self.build()

    def build(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add(box)

        head = Gtk.Label()
        head.set_markup("<b>壁纸</b>　桌面壁纸与锁屏壁纸可以分别设置")
        head.set_xalign(0)
        head.set_margin_start(14)
        head.set_margin_end(14)
        head.set_margin_top(14)
        head.set_margin_bottom(14)
        box.pack_start(head, False, False, 0)

        # 预览
        self.prev = Gtk.Image()
        box.pack_start(self.prev, True, True, 8)

        # 内置壁纸横排
        sw = Gtk.ScrolledWindow()
        sw.set_size_request(-1, 150)
        box.pack_start(sw, False, False, 0)
        flow = Gtk.FlowBox()
        flow.set_max_children_per_line(6)
        flow.set_selection_mode(Gtk.SelectionMode.SINGLE)
        flow.connect("child-activated", self.on_pick)
        sw.add(flow)
        for d in (WALL_DIR_IMG, HOME_WALL):
            if not os.path.isdir(d):
                continue
            for f in sorted(os.listdir(d)):
                if not f.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                    continue
                p = os.path.join(d, f)
                try:
                    pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(p, 160, 90, True)
                except Exception:
                    continue
                img = Gtk.Image.new_from_pixbuf(pb)
                img.set_tooltip_text(p)
                img._path = p
                flow.add(img)

        bar = Gtk.Box(spacing=10)
        bar.set_margin_start(12)
        bar.set_margin_end(12)
        bar.set_margin_top(12)
        bar.set_margin_bottom(12)
        box.pack_start(bar, False, False, 0)
        b1 = Gtk.Button.new_with_label("设为桌面壁纸")
        b1.connect("clicked", self.do_desktop)
        b2 = Gtk.Button.new_with_label("设为锁屏壁纸")
        b2.connect("clicked", self.do_lock)
        b3 = Gtk.Button.new_with_label("从文件选择…")
        b3.connect("clicked", self.do_browse)
        for b in (b1, b2, b3):
            bar.pack_start(b, False, False, 0)
        self.msg = Gtk.Label(label="")
        self.msg.set_xalign(0)
        bar.pack_start(self.msg, True, True, 0)

    def on_pick(self, flow, child):
        kids = child.get_children()
        if kids and hasattr(kids[0], "_path"):
            self.set_sel(kids[0]._path)

    def set_sel(self, p):
        self.sel = p
        try:
            pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(p, 820, 400, True)
            self.prev.set_from_pixbuf(pb)
        except Exception:
            pass
        self.msg.set_text("已选择：" + os.path.basename(p))

    def do_browse(self):
        d = Gtk.FileChooserDialog(title="选择图片", parent=self, action=Gtk.FileChooserAction.OPEN)
        d.add_buttons("取消", Gtk.ResponseType.CANCEL, "选择", Gtk.ResponseType.OK)
        if d.run() == Gtk.ResponseType.OK:
            self.set_sel(d.get_filename())
        d.destroy()

    def do_desktop(self):
        if not self.sel:
            self.msg.set_text("请先选一张图片"); return
        apply_desktop(self.sel)
        self.msg.set_text("✓ 桌面壁纸已更新")

    def do_lock(self):
        if not self.sel:
            self.msg.set_text("请先选一张图片"); return
        apply_lock(self.sel)
        self.msg.set_text("✓ 锁屏壁纸已更新（下次锁屏/登录生效）")


if __name__ == "__main__":
    w = Win(); w.show_all(); Gtk.main()
