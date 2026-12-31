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
CUSTOM = os.path.expanduser("~/.config/avery/custom-wallpaper")
PROFILE_WALL = os.path.expanduser("~/.config/avery/profile-wallpaper")
GREETER = "/etc/lightdm/lightdm-gtk-greeter.conf"
LOCK_COPY = "/usr/share/backgrounds/avery-lockscreen.png"


def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)


def run(args, timeout=8):
    """列表参数，不经 shell。路径里有引号/空格/$(...)都不会被解释（v106 修）"""
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except Exception as e:
        return subprocess.CompletedProcess(args, 1, "", str(e))


def apply_desktop(path):
    """自研桌面层读取用户壁纸副本；xfconf 仅为兼容外部工具，不再重启 xfdesktop。"""
    if not os.path.isfile(path):
        return False, "图片不存在：%s" % path
    try:
        os.makedirs(os.path.dirname(CUSTOM), exist_ok=True)
        tmp = CUSTOM + ".tmp"
        shutil.copy2(path, tmp)
        os.replace(tmp, CUSTOM)     # 原子替换，桌面轮询到后立即重绘
    except Exception as e:
        return False, "保存用户壁纸失败：%s" % e

    # 同时尽力更新 XFCE 配置，供截图工具/外部桌面读取；没有 xfdesktop 不影响自研层。
    r = sh("xfconf-query -c xfce4-desktop -l 2>/dev/null | grep -o '/backdrop/screen0/monitor[^/]*' | sort -u")
    mons = [m for m in r.stdout.split() if m]
    bad = []
    for m in mons:
        for prop, val in (("%s/image-path" % m, path),
                          ("%s/image-style" % m, "5"),
                          ("%s/image-show" % m, "true")):
            x = run(["xfconf-query", "-c", "xfce4-desktop", "-p", prop, "-s", val])
            if x.returncode != 0:
                bad.append(prop)
        for w in range(4):
            for prop, val in (("%s/workspace%d/last-image" % (m, w), path),
                              ("%s/workspace%d/image-style" % (m, w), "5")):
                x = run(["xfconf-query", "-c", "xfce4-desktop", "-p", prop, "-s", val])
                if x.returncode != 0:
                    bad.append(prop)
    note = "自研桌面已更新"
    if mons:
        note += "；XFCE 兼容配置 %d 个显示器" % len(mons)
    if bad:
        note += "（%d 个旧式 XFCE 属性未写入，不影响自研桌面）" % len(bad)
    return True, note


def apply_lock(path):
    """返回 (ok, 说明)。旧版 sudo -n 失败也照样打 ✓（v106 修）"""
    if not os.path.exists(path):
        return False, "图片不存在：%s" % path
    x = run(["sudo", "-n", "cp", path, LOCK_COPY], 30)
    if x.returncode != 0:
        return False, "没有免密 sudo 权限，锁屏图没换上"
    run(["sudo", "-n", "chmod", "644", LOCK_COPY], 10)
    r = sh("sudo -n grep -q '^background=' %s" % GREETER)
    if r.returncode == 0:
        run(["sudo", "-n", "sed", "-i",
             "s|^background=.*|background=%s|" % LOCK_COPY, GREETER], 10)
    else:
        sh("printf 'background=%s\n' | sudo -n tee -a %s >/dev/null" % (LOCK_COPY, GREETER))
    x = sh("sudo -n grep -q '^background=%s' %s" % (LOCK_COPY, GREETER))
    if x.returncode != 0:
        return False, "写 greeter 配置失败，锁屏图未生效"
    return True, "锁屏图已换好（下次锁屏/登录生效）"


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
        # 只有能被真正解码的图片才允许设为壁纸（选到 PDF/损坏文件要当场拒绝）
        try:
            pb = GdkPixbuf.Pixbuf.new_from_file(p)
        except Exception as e:
            self.sel = None
            self.msg.set_text("✗ 这不是可用的图片：%s" % str(e)[:80])
            return
        self.sel = p
        w, h = pb.get_width(), pb.get_height()
        self.prev.set_from_pixbuf(pb.scale_simple(
            min(820, w), max(1, int(min(820, w) * h / max(1, w))), GdkPixbuf.InterpType.BILINEAR))
        note = ""
        if w < 1280:
            note = "（分辨率偏低，全屏会偏糊）"
        self.msg.set_text("已选择：%s  %dx%d %s" % (os.path.basename(p), w, h, note))

    def do_browse(self):
        d = Gtk.FileChooserDialog(title="选择图片", parent=self, action=Gtk.FileChooserAction.OPEN)
        d.add_buttons("取消", Gtk.ResponseType.CANCEL, "选择", Gtk.ResponseType.OK)
        flt = Gtk.FileFilter(); flt.set_name("图片")
        for pat in ("*.png", "*.jpg", "*.jpeg", "*.webp"):
            flt.add_pattern(pat)
        d.add_filter(flt)
        if d.run() == Gtk.ResponseType.OK:
            self.set_sel(d.get_filename())
        d.destroy()

    def do_desktop(self):
        if not self.sel:
            self.msg.set_text("请先选一张图片"); return
        ok, info = apply_desktop(self.sel)
        self.msg.set_text(("✓ 桌面壁纸已更新 · " + info) if ok else ("✗ " + info))

    def do_lock(self):
        if not self.sel:
            self.msg.set_text("请先选一张图片"); return
        ok, info = apply_lock(self.sel)
        self.msg.set_text(("✓ " + info) if ok else ("✗ " + info))


if __name__ == "__main__":
    if "--set" in sys.argv:
        i = sys.argv.index("--set")
        if i + 1 >= len(sys.argv):
            print("用法：avery-wallpaper --set 图片路径", file=sys.stderr)
            sys.exit(2)
        ok, msg = apply_desktop(sys.argv[i + 1])
        print(msg)
        sys.exit(0 if ok else 1)
    if "--apply-default" in sys.argv:
        # OOBE 的无界面调用：旧版忽略参数并打开窗口，导致首启流程一直等。
        default = os.path.join(WALL_DIR_IMG, "avery-wallpaper.png")
        try:
            os.makedirs(os.path.dirname(PROFILE_WALL), exist_ok=True)
            with open(PROFILE_WALL + ".tmp", "w", encoding="utf-8") as f:
                f.write(default + "\n")
            os.replace(PROFILE_WALL + ".tmp", PROFILE_WALL)
            if os.path.exists(CUSTOM):
                os.unlink(CUSTOM)
            print("默认壁纸已应用：" + default)
            sys.exit(0 if os.path.isfile(default) else 1)
        except Exception as e:
            print("默认壁纸应用失败：%s" % e, file=sys.stderr)
            sys.exit(1)
    w = Win(); w.show_all(); Gtk.main()
