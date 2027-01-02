#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
"""Avery「此电脑」—— 驱动器 / 设备总览
单实例窗口：左侧分区列表（容量条），右侧设备摘要（CPU / 内存 / 显卡 / 网络 / 外设），
双击或「打开」用文件管理器进入对应挂载点。
"""
import json, os, subprocess, re, sys

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gdk, GLib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import averylib as L  # noqa: E402

CSS = b"""
window { background: #f5f6f8; }
.h1 { font-size: 20px; font-weight: 700; }
.card { background: #ffffff; border-radius: 12px; padding: 14px; }
.dim { color: #6b7280; font-size: 11px; }
.mono { font-family: monospace; font-size: 11px; }
.k { color: #374151; font-size: 12px; }
.v { font-size: 12px; }
trough { min-height: 8px; border-radius: 4px; background: #e5e7eb; }
progress { min-height: 8px; border-radius: 4px; background: #ff7a4d; }
"""


def run(cmd, t=6):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True,
                              timeout=t).stdout.strip()
    except Exception:
        return ""


def hw():
    try:
        return json.loads(run("avery-hwinfo", 12) or "{}")
    except Exception:
        return {}


class Win(Gtk.Window):
    def __init__(self):
        super().__init__(title=L.tr("此电脑"))
        self.set_default_size(880, 560)
        self.set_position(Gtk.WindowPosition.CENTER)
        try:
            self.set_icon_name("avery-computer")
            Gtk.Window.set_default_icon_name("avery")
        except Exception:
            pass
        prov = Gtk.CssProvider()
        prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov,
                                                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.info = hw()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(18); box.set_margin_bottom(16)
        box.set_margin_start(20); box.set_margin_end(20)
        self.add(box)

        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        t = Gtk.Label(label=L.tr("此电脑"))
        t.get_style_context().add_class("h1"); t.set_xalign(0)
        head.pack_start(t, False, False, 0)
        sub = Gtk.Label(label=self.summary())
        sub.get_style_context().add_class("dim")
        head.pack_start(sub, False, False, 0)
        box.pack_start(head, False, False, 0)

        # 左：驱动器
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        left.get_style_context().add_class("card")
        left.set_size_request(340, -1)
        lt = Gtk.Label(); lt.set_markup("<b>%s</b>" % GLib.markup_escape_text(L.tr("设备和驱动器"))); lt.set_xalign(0)
        left.pack_start(lt, False, False, 0)
        self.disk_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        left.pack_start(self.disk_box, False, False, 0)
        box.pack_start(left, False, False, 0)

        # 右：设备规格
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        right.get_style_context().add_class("card")
        rt = Gtk.Label(); rt.set_markup("<b>%s</b>" % GLib.markup_escape_text(L.tr("设备规格"))); rt.set_xalign(0)
        right.pack_start(rt, False, False, 0)
        self.spec_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        right.pack_start(self.spec_box, False, False, 0)
        box.pack_start(right, True, True, 0)

        self.fill_disks()
        self.fill_specs()
        self.connect("key-press-event", self.on_key)
        self.connect("destroy", Gtk.main_quit)
        self.show_all()

    def summary(self):
        n = {"vm": "虚拟机", "laptop": "笔记本", "desktop": "台式机"}.get(
            self.info.get("type"), "电脑")
        p = self.info.get("bios", {}).get("product") or ""
        return L.tr("%s · %s %s") % (L.tr(n), self.info.get("bios", {}).get("vendor", ""), p)

    def fill_disks(self):
        for d in self.info.get("disks", []):
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            h = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            icon = Gtk.Image.new_from_icon_name("drive-harddisk", Gtk.IconSize.DND)
            h.pack_start(icon, False, False, 0)
            name = d["mount"]
            lab = Gtk.Label()
            lab.set_markup("<b>%s</b>  <span size='small' foreground='#6b7280'>%s</span>"
                           % (GLib.markup_escape_text(L.tr(name) if name != "/" else L.tr("文件系统（/）")),
                              GLib.markup_escape_text(d["dev"])))
            lab.set_xalign(0)
            h.pack_start(lab, True, True, 0)
            btn = Gtk.Button(label=L.tr("打开"))
            btn.connect("clicked", lambda *a, m=d["mount"]: self.open_path(m))
            h.pack_end(btn, False, False, 0)
            row.pack_start(h, False, False, 0)
            bar = Gtk.ProgressBar()
            bar.set_fraction(min(1.0, float(d["pct"].rstrip("%")) / 100.0))
            row.pack_start(bar, False, False, 0)
            cap = Gtk.Label(label=L.tr("已用 %s / 共 %s · 可用 %s") % (d["used"], d["size"], d["avail"]))
            cap.get_style_context().add_class("dim"); cap.set_xalign(0)
            row.pack_start(cap, False, False, 0)
            self.disk_box.pack_start(row, False, False, 0)
        if not self.info.get("disks"):
            self.disk_box.pack_start(Gtk.Label(label=L.tr("没有读到分区信息")), False, False, 0)

    def kv(self, k, v):
        b = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        kl = Gtk.Label(label=L.tr(k)); kl.set_xalign(0); kl.set_size_request(96, -1)
        kl.get_style_context().add_class("k")
        vl = Gtk.Label(label=L.tr(str(v))); vl.set_xalign(0); vl.set_line_wrap(True)
        vl.get_style_context().add_class("v"); vl.set_selectable(True)
        b.pack_start(kl, False, False, 0); b.pack_start(vl, True, True, 0)
        self.spec_box.pack_start(b, False, False, 0)

    def fill_specs(self):
        i = self.info
        self.kv("机型", self.summary())
        self.kv("处理器", i.get("cpu", {}).get("model", "?"))
        self.kv("线程数", str(i.get("cpu", {}).get("threads", "?")))
        m = i.get("mem", {})
        self.kv("内存", L.tr("%d MB 中可用 %d MB") % (m.get("total_mb", 0), m.get("available_mb", 0)))
        self.kv("显卡", " / ".join(i.get("gpu", {}).get("adapters", [])))
        self.kv("网络", L.tr("无线 + 有线" if i.get("net", {}).get("wifi") else "有线") +
                " · " + (i.get("net", {}).get("ip") or L.tr("未联网")))
        self.kv("触控板", L.tr("有（%s）") % "、".join(i.get("touchpad", {}).get("names", [])[:1])
                if i.get("touchpad", {}).get("present") else "无")
        bat = i.get("battery", [])
        self.kv("电池", "、".join("%s %s%% %s" % (b["name"], b["capacity"], b["status"])
                                 for b in bat) if bat else "无（外接电源）")
        self.kv("蓝牙", "内置" if i.get("bluetooth", {}).get("present") else "无")
        self.kv("摄像头", "内置" if i.get("camera") else "无")
        self.kv("系统", L.tr("%s · 内核 %s") % (i.get("os", ""), i.get("kernel", "")))
        self.kv("屏幕", i.get("display", {}).get("current") or L.tr("未知"))

        act = Gtk.Box(spacing=8)
        b0 = Gtk.Button(label=L.tr("外接设备…"))
        b0.set_tooltip_text(L.tr("USB、移动硬盘、打印机、摄像头、蓝牙、串口——插上才显示，可多个"))
        b0.connect("clicked", lambda *a: ExtWin(self))
        b1 = Gtk.Button(label=L.tr("打开设置"))
        b1.connect("clicked", lambda *a: run("avery-settings --page system &"))
        b2 = Gtk.Button(label=L.tr("硬件体检"))
        b2.connect("clicked", lambda *a: run("avery-hwtest --gui &"))
        act.pack_start(b0, False, False, 0)
        act.pack_start(b1, False, False, 0); act.pack_start(b2, False, False, 0)
        self.spec_box.pack_start(act, False, False, 0)
        self.spec_box.pack_start(Gtk.Label(label=L.tr("注：设备规格只列内置硬件；外接设备请点「外接设备…」。")),
                                 False, False, 0)

    def open_path(self, mount):
        """有 Thunar 用 Thunar，否则退回 xdg-open；两者都没有时要提示，不能静默失败。"""
        for argv in (["thunar", mount], ["xdg-open", mount]):
            try:
                subprocess.Popen(argv, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
                return
            except FileNotFoundError:
                continue
            except Exception:
                continue
        d = Gtk.MessageDialog(transient_for=self, modal=True,
                              message_type=Gtk.MessageType.WARNING,
                              buttons=Gtk.ButtonsType.OK,
                              text=L.tr("无法打开 %s") % mount)
        d.format_secondary_text(L.tr("系统里没有文件管理器（thunar / xdg-open），请安装或手动进入该目录。"))
        d.run(); d.destroy()

    def on_key(self, w, e):
        if e.keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False



class ExtWin(Gtk.Window):
    """外接设备二级窗口：实时扫描，插拔后点刷新即可，不混进主规格"""

    def __init__(self, parent=None):
        super().__init__(title=L.tr("外接设备"))
        self.set_default_size(720, 560)
        self.set_position(Gtk.WindowPosition.CENTER_ON_PARENT if parent else Gtk.WindowPosition.CENTER)
        if parent:
            self.set_transient_for(parent)
        prov = Gtk.CssProvider(); prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_margin_top(16); box.set_margin_bottom(14)
        box.set_margin_start(18); box.set_margin_end(18)
        self.add(box)
        t = Gtk.Label(label=L.tr("外接设备"))
        t.get_style_context().add_class("h1"); t.set_xalign(0)
        box.pack_start(t, False, False, 0)
        sub = Gtk.Label(label=L.tr("USB / 移动存储 / 打印机 / 摄像头 / 蓝牙 / 串口 —— 实时探测，支持多个同时接入"))
        sub.get_style_context().add_class("dim"); sub.set_xalign(0); sub.set_line_wrap(True)
        box.pack_start(sub, False, False, 0)

        btnrow = Gtk.Box(spacing=8)
        r = Gtk.Button(label=L.tr("重新扫描"))
        r.connect("clicked", lambda *a: self.refresh())
        m = Gtk.Button(label=L.tr("打开 /media"))
        m.connect("clicked", lambda *a: run("thunar /media &"))
        btnrow.pack_start(r, False, False, 0)
        btnrow.pack_start(m, False, False, 0)
        box.pack_start(btnrow, False, False, 0)

        self.txt = Gtk.TextView()
        self.txt.set_editable(False)
        self.txt.set_monospace(True)
        self.txt.get_style_context().add_class("mono")
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sw.add(self.txt)
        box.pack_start(sw, True, True, 0)
        self.connect("key-press-event", self.on_key)
        self.show_all()
        self.refresh()

    def refresh(self):
        parts = []
        parts.append(L.tr("== USB 设备 ==\n") + (run("lsusb 2>/dev/null") or L.tr("未发现")))
        parts.append("")
        parts.append(L.tr("== 移动存储 / 外接分区（可多个） =="))
        blocks = run("lsblk -P -o NAME,SIZE,TYPE,MOUNTPOINT,LABEL,MODEL,RM 2>/dev/null")
        lines = []
        for ln in blocks.splitlines():
            if not ln.strip():
                continue
            kv = dict(re.findall(r'(\w+)="([^"]*)"', ln))
            rm = kv.get("RM") == "1"
            if kv.get("TYPE") in ("disk", "part") and (rm or kv.get("MOUNTPOINT", "").startswith("/media")
                                                       or kv.get("MOUNTPOINT", "").startswith("/mnt")):
                lines.append("  %-10s %-8s %-10s %s%s" % (kv.get("NAME"), kv.get("SIZE"),
                                                          kv.get("MOUNTPOINT") or L.tr("未挂载"),
                                                          kv.get("LABEL") or "",
                                                          L.tr("  [可移动]") if rm else ""))
        parts.append("\n".join(lines) or L.tr("  未检测到外接存储"))
        parts.append("")
        parts.append(L.tr("== 打印机 =="))
        parts.append(run("lpstat -p -d 2>/dev/null | head -8") or L.tr("  未添加打印机"))
        parts.append("")
        parts.append(L.tr("== 摄像头 / 视频采集 =="))
        parts.append(run("ls /dev/video* 2>/dev/null | tr '\n' ' '") or L.tr("  未检测到"))
        parts.append("")
        parts.append(L.tr("== 蓝牙 =="))
        parts.append(run("bluetoothctl devices 2>/dev/null | head -8") or L.tr("  无已配对设备"))
        parts.append("")
        parts.append(L.tr("== 串口 / 调试线 =="))
        parts.append(run("ls /dev/ttyUSB* /dev/ttyACM* 2>/dev/null | tr '\n' ' '") or L.tr("  无"))
        self.txt.get_buffer().set_text("\n".join(parts))

    def on_key(self, w, e):
        if e.keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False


def main():
    # 单实例：用 PID 文件锁判断，不再靠 pgrep 计数（会把自己算进去，且拿不到窗口就误开第二个）
    lockp = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp",
                         "avery-computer-%d.lock" % os.getuid())
    if not os.environ.get("AVERY_FORCE"):
        try:
            fh = open(lockp, "w")
            import fcntl
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fh.write(str(os.getpid())); fh.flush()
        except OSError:
            wid = run("wmctrl -l | grep -m1 -e '此电脑' -e 'This PC' | awk '{print $1}'")
            if wid:
                run("wmctrl -i -a %s" % wid)
            else:
                # 已有实例但没有窗口（可能正在关闭）：不要开第二个
                pass
            return
    Win()
    Gtk.main()


if __name__ == "__main__":
    main()
