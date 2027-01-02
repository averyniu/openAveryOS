#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
"""Avery 设置中心 v14 —— 完整系统设置（对标 Windows 设置的信息架构，但全部自己实现）

分类：
  连接     WLAN / 星闪和蓝牙 / 网络 / 多设备协同
  个性化   桌面和个性化 / 显示和亮度 / 声音 / 通知和状态栏
  系统     系统 / 应用 / 健康使用设备 / 辅助功能 / 存储 / 电源和电池 / 生物识别和密码 /
           隐私和安全 / 用户 /（触控板：检测到硬件时自动出现）
  Avery    AI 助手

原则：
  · 先检测硬件再决定显示什么（机型、电池、触控板），不给用户看假开关。
  · 系统级改动统一走 /usr/local/bin/avery-root（稳定参数、带校验），界面里不拼 sudo 字符串。
    注意：本机账号 avery 是免密 sudo（live 桌面需要），avery-root 不是安全边界，只是收敛面。
  · 界面不引用任何第三方厂商图标，全部用自绘的 avery-cat-* 图标。
"""
import glob, json, os, re, shlex, signal, subprocess, sys, threading, time, urllib.error, urllib.request

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gdk, GdkPixbuf, GLib

sys_path = os.path.dirname(os.path.abspath(__file__))
if sys_path not in sys.path:
    sys.path.insert(0, sys_path)
import averylib as L

ICON_DIR = "/usr/share/icons/avery"
ROOT = ["sudo", "-n", "/usr/local/bin/avery-root"]

CSS = b"""
window { background: #f4f5f7; }
.side { background: #ffffff; border-right: 1px solid #e4e6ea; }
.side row { padding: 7px 12px; border-radius: 8px; margin: 1px 8px; }
.side row:selected { background: #fdece5; color: #c2410c; }
.side row:hover { background: #f3f4f6; }
.group { color: #8a8f98; font-size: 10px; font-weight: 700; }
.h1 { font-size: 21px; font-weight: 700; }
.card { background: #ffffff; border-radius: 12px; padding: 14px; }
.dim { color: #6b7280; font-size: 11px; }
.mono { font-family: monospace; font-size: 11px; }
.k { color: #4b5563; font-size: 12px; }
.big { font-size: 26px; font-weight: 700; }
entry { padding: 5px 8px; }
headerbar { min-height: 0; }
"""


def sh(cmd, timeout=8):
    return L.run(cmd, timeout)


def run(argv, timeout=8):
    """列表参数版：不经 shell，设备名/文件路径里的空格、引号、$() 都安全（v113 修）。"""
    try:
        subprocess.run(argv, capture_output=True, timeout=timeout)
        return True
    except Exception:
        return False


def root(*args, stdin=None, timeout=60):
    try:
        r = subprocess.run(ROOT + list(args), capture_output=True, text=True,
                           timeout=timeout, input=stdin)
        return (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        return "ERR %s" % e


def xfset(channel, prop, value, typ="string"):
    """已存在属性先 -s，不存在才 -n -t；返回真实结果。"""
    try:
        r = subprocess.run(["xfconf-query", "-c", channel, "-p", prop, "-s", str(value)],
                           capture_output=True, timeout=5)
        if r.returncode == 0:
            return True
        r = subprocess.run(["xfconf-query", "-c", channel, "-p", prop,
                            "-n", "-t", typ, "-s", str(value)], capture_output=True, timeout=5)
        return r.returncode == 0
    except Exception:
        return False


def load_hw():
    try:
        return json.loads(sh("avery-hwinfo", 12) or "{}")
    except Exception:
        return {}


GROUPS = [
    ("连接", [("wlan", "WLAN"), ("bt", "蓝牙"), ("network", "网络"),
              ("link", "多设备协同")]),
    ("个性化", [("desktop", "桌面和个性化"), ("display", "显示和亮度"),
                ("sound", "声音"), ("notify", "通知和状态栏")]),
    ("系统", [("system", "系统"), ("lang", "语言"), ("apps", "应用"), ("health", "健康使用设备"),
              ("access", "辅助功能"), ("storage", "存储"), ("power", "电源和电池"),
              ("touchpad", "触控板"), ("bio", "生物识别和密码"),
              ("privacy", "隐私和安全"), ("user", "用户")]),
    ("Avery", [("tools", "工具与优化"), ("ai", "AI 助手")]),
]

# 导航专用翻译：导航里的「应用」是 Apps，与按钮「应用」(Apply) 含义不同，
# 不能共用 tr() 的同一词条，所以单列一份。
NAV_EN = {
    "连接": "Connectivity", "蓝牙": "Bluetooth", "网络": "Network", "多设备协同": "Multi-device",
    "个性化": "Personalization", "桌面和个性化": "Desktop & personalization",
    "显示和亮度": "Display & brightness", "声音": "Sound", "通知和状态栏": "Notifications & status bar",
    "系统": "System", "语言": "Language", "应用": "Apps", "健康使用设备": "Digital wellbeing",
    "辅助功能": "Accessibility", "存储": "Storage", "电源和电池": "Power & battery",
    "触控板": "Touchpad", "生物识别和密码": "Biometrics & password",
    "隐私和安全": "Privacy & security", "用户": "Users",
    "工具与优化": "Tools & optimization", "AI 助手": "AI Assistant",
}

def nav_tr(s):
    return NAV_EN.get(s, s) if L.ui_lang() == "en" else s


class Win(Gtk.Window):
    def __init__(self, page=None):
        super().__init__(title=L.tr("Avery 设置"))
        self.set_default_size(1160, 900)
        self.set_position(Gtk.WindowPosition.CENTER)
        try:
            self.set_icon_name("avery"); Gtk.Window.set_default_icon_name("avery")
        except Exception:
            pass
        self.hw = load_hw()
        self.has_bat = bool(self.hw.get("battery"))
        self.has_tp = bool(self.hw.get("touchpad", {}).get("present"))
        self.connect("key-press-event", self.on_key)

        prov = Gtk.CssProvider(); prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov,
                                                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.add(box)

        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        side.get_style_context().add_class("side")
        side.set_size_request(238, -1)
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        head.set_margin_top(16); head.set_margin_bottom(8)
        head.set_margin_start(18); head.set_margin_end(12)
        logo = Gtk.Image()
        try:
            logo.set_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(
                os.path.join(ICON_DIR, "avery.png"), 30, 30))
        except Exception:
            logo.set_from_icon_name("avery", Gtk.IconSize.BUTTON)
        head.pack_start(logo, False, False, 0)
        lt = Gtk.Label(); lt.set_markup("<b>%s</b>" % GLib.markup_escape_text(L.tr("设置")))
        lt.set_xalign(0)
        self._side_title = lt
        head.pack_start(lt, False, False, 0)
        side.pack_start(head, False, False, 0)

        scr = Gtk.ScrolledWindow(); scr.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.nav = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        scr.add(self.nav)
        side.pack_start(scr, True, True, 0)
        box.pack_start(side, False, False, 0)

        # 用「换滚动区内容」代替 Stack 套 ScrolledWindow：后者会把所有页最小高度叠加，
        # 切换时正文不变形就切不动（用户实测反馈的问题）。
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        box.pack_start(self.scroll, True, True, 0)

        self.pages = {}          # key -> builder
        self.buttons = {}        # key -> nav button
        self._nav_labels = []    # (key, label widget)：语言切换后就地更新
        self._group_labels = []  # (中文名, label widget)
        self.cur = None
        for gname, items in GROUPS:
            gl = Gtk.Label(label=nav_tr(gname)); gl.set_xalign(0)
            gl.get_style_context().add_class("group")
            gl.set_margin_top(10); gl.set_margin_start(18); gl.set_margin_bottom(2)
            self.nav.pack_start(gl, False, False, 0)
            self._group_labels.append((gname, gl))
            for key, label in items:
                if key == "touchpad" and not self.has_tp:
                    continue
                btn = Gtk.Button()
                btn.set_relief(Gtk.ReliefStyle.NONE)
                hb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                ic = Gtk.Image()
                p = os.path.join(ICON_DIR, "avery-cat-%s.png" % key)
                if os.path.exists(p):
                    try:
                        pb = GdkPixbuf.Pixbuf.new_from_file_at_size(p, 22, 22)
                        ic.set_from_pixbuf(pb)
                    except Exception:
                        ic.set_from_file(p)
                else:
                    ic.set_from_icon_name({"touchpad": "input-touchpad"}.get(key, "avery"),
                                          Gtk.IconSize.BUTTON)
                hb.pack_start(ic, False, False, 0)
                lab = Gtk.Label(label=nav_tr(label)); lab.set_xalign(0)
                hb.pack_start(lab, True, True, 0)
                btn.add(hb)
                btn.connect("clicked", lambda *a, k=key: self.show_page(k))
                self.nav.pack_start(btn, False, False, 0)
                self.buttons[key] = btn
                self._nav_labels.append((key, label, lab))

        self.show_page(page if page in self.buttons else "system")
        self.connect("destroy", Gtk.main_quit)
        self.show_all()

    # ---------------- 导航 ----------------
    def show_page(self, key):
        if key not in self.pages:
            fn = getattr(self, "page_" + key, None)
            if fn is None:
                return
            w = fn()
            w.set_margin_start(18); w.set_margin_end(18)
            w.set_margin_top(14); w.set_margin_bottom(14)
            self.pages[key] = w
        w = self.pages[key]
        old = self.scroll.get_child()
        if old is not w:
            if old is not None:
                self.scroll.remove(old)
            self.scroll.add(w)
            w.show_all()
        adj = self.scroll.get_vadjustment()
        if adj is not None:
            adj.set_value(0)
        self.cur = key
        for k, b in self.buttons.items():
            b.get_style_context().remove_class("on")
        if key in self.buttons:
            self.buttons[key].get_style_context().add_class("on")

    def refresh_lang(self):
        """语言切换后就地重绘：标题、导航、全部页面缓存清掉重建（当前页保持）。"""
        self.set_title(L.tr("Avery 设置"))
        self._side_title.set_markup("<b>%s</b>" % GLib.markup_escape_text(L.tr("设置")))
        for gname, gl in self._group_labels:
            gl.set_text(nav_tr(gname))
        for _key, label, lab in self._nav_labels:
            lab.set_text(nav_tr(label))
        cur = self.cur
        for w in self.pages.values():
            w.destroy()
        self.pages = {}
        if cur:
            self.show_page(cur)

    # ---------------- 组件 ----------------
    # 所有显示文案统一经 L.tr：中文为源语言，英文环境查 averylib.ZH2EN（7.3.5 语言选择）。
    def head(self, title, sub=None):
        b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        l = Gtk.Label(label=L.tr(title)); l.get_style_context().add_class("h1"); l.set_xalign(0)
        b.pack_start(l, False, False, 0)
        if sub:
            s = Gtk.Label(label=L.tr(sub)); s.get_style_context().add_class("dim"); s.set_xalign(0)
            s.set_line_wrap(True)
            b.pack_start(s, False, False, 0)
        return b

    def card(self, title=None):
        b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
        b.get_style_context().add_class("card")
        if title:
            l = Gtk.Label(); l.set_markup("<b>%s</b>" % GLib.markup_escape_text(L.tr(title)))
            l.set_xalign(0); b.pack_start(l, False, False, 0)
        return b

    def info(self, text, mono=False):
        l = Gtk.Label(); l.set_text(L.tr(text))
        l.get_style_context().add_class("mono" if mono else "dim")
        l.set_xalign(0); l.set_line_wrap(True); l.set_selectable(True)
        return l

    def kv(self, k, v):
        b = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        kl = Gtk.Label(label=L.tr(k)); kl.set_xalign(0); kl.set_size_request(120, -1)
        kl.get_style_context().add_class("k")
        if isinstance(v, Gtk.Widget):
            b.pack_start(kl, False, False, 0)
            b.pack_start(v, True, True, 0)
            return b
        vl = Gtk.Label(label=L.tr(str(v))); vl.set_xalign(0); vl.set_line_wrap(True); vl.set_selectable(True)
        b.pack_start(kl, False, False, 0); b.pack_start(vl, True, True, 0)
        return b

    def switch(self, label, active, cb, sub=None):
        b = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        l = Gtk.Label(label=L.tr(label)); l.set_xalign(0)
        b.pack_start(l, True, True, 0)
        sw = Gtk.Switch(); sw.set_active(bool(active))
        sw.connect("notify::active", lambda w, p: cb(w.get_active()))
        b.pack_end(sw, False, False, 0)
        if sub:
            wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            wrap.pack_start(b, False, False, 0)
            wrap.pack_start(self.info(sub), False, False, 0)
            return wrap
        return b

    def btn(self, label, cb):
        b = Gtk.Button(label=L.tr(label))
        b.connect("clicked", lambda *a: cb())
        return b

    def toast(self, msg):
        n = Gtk.InfoBar(); n.set_message_type(Gtk.MessageType.INFO)
        n.get_content_area().add(Gtk.Label(label=L.tr(msg)))
        w = self.pages.get(self.cur) or self.scroll.get_child()
        if w:
            w.pack_start(n, False, False, 0); n.show_all()
            GLib.timeout_add_seconds(3, lambda: (n.destroy(), False)[1])

    def show_text(self, title, text):
        d = Gtk.Dialog(title=L.tr(title), transient_for=self, modal=True)
        d.add_buttons(L.tr("关闭"), Gtk.ResponseType.CLOSE)
        d.set_default_size(720, 480)
        sw = Gtk.ScrolledWindow(); sw.set_vexpand(True); sw.set_hexpand(True)
        tv = Gtk.TextView(); tv.set_editable(False); tv.set_monospace(True)
        tv.get_buffer().set_text(text or L.tr("暂无记录"))
        sw.add(tv); d.get_content_area().pack_start(sw, True, True, 0)
        d.show_all(); d.run(); d.destroy()

    def on_key(self, w, e):
        if e.keyval == Gdk.KEY_Escape:
            self.close(); return True
        return False

    # ================= 连接 =================
    def page_wlan(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.pack_start(self.head("WLAN", "无线网络连接（NetworkManager）"), False, False, 0)
        c = self.card("无线开关")
        st = sh("nmcli radio wifi 2>/dev/null")
        c.pack_start(self.switch("Wi-Fi", st == "enabled", self.toggle_wifi,
                                 "关掉后不扫描、不连接，省电。"), False, False, 0)
        self.lbl_wl = self.info("")
        c.pack_start(self.lbl_wl, False, False, 0)
        box.pack_start(c, False, False, 0)

        c2 = self.card("可用网络")
        self.list_wl = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        c2.pack_start(self.list_wl, False, False, 0)
        row = Gtk.Box(spacing=8)
        self.ent_pw = Gtk.Entry(); self.ent_pw.set_visibility(False)
        self.ent_pw.set_placeholder_text(L.tr("密码（开放网络可留空）"))
        row.pack_start(self.ent_pw, True, True, 0)
        row.pack_start(self.btn("重新扫描", lambda: self.scan_wifi()), False, False, 0)
        c2.pack_start(row, False, False, 0)
        c2.pack_start(self.info("虚拟机里没有无线网卡是正常的；需要时把 USB 无线网卡直通给虚拟机即可。"),
                      False, False, 0)
        box.pack_start(c2, False, False, 0)
        GLib.idle_add(self.scan_wifi)
        return box

    def toggle_wifi(self, on):
        sh("nmcli radio wifi %s" % ("on" if on else "off"), 15)
        GLib.timeout_add(800, self.scan_wifi)

    def scan_wifi(self):
        for ch in self.list_wl.get_children():
            self.list_wl.remove(ch)
        devs = sh("nmcli -t -f DEVICE,TYPE device 2>/dev/null")
        if ":wifi:" not in devs:
            self.lbl_wl.set_text(L.tr("未检测到无线网卡（当前直连网络为有线 / 虚拟网卡）。"))
            self.list_wl.show_all()
            return False
        self.lbl_wl.set_text(L.tr("无线网卡：") + [l.split(":")[0] for l in devs.splitlines()
                                            if ":wifi:" in l][0])
        seen = set()
        for ln in sh("nmcli -t -f SSID,SIGNAL,SECURITY device wifi list 2>/dev/null", 20).splitlines():
            p = ln.split(":")
            if len(p) < 3 or not p[0] or p[0] in seen:
                continue
            seen.add(p[0])
            h = Gtk.Box(spacing=8)
            h.pack_start(Gtk.Label(label=L.tr("%s  %s%%  %s") % (p[0], p[1], L.tr(p[2]) if p[2] else L.tr("开放"))),
                         True, True, 0)
            h.pack_end(self.btn("连接", lambda s=p[0]: self.join(s)), False, False, 0)
            self.list_wl.pack_start(h, False, False, 0)
        self.list_wl.show_all()
        return False

    def join(self, ssid):
        pw = self.ent_pw.get_text()
        argv = ["nmcli", "device", "wifi", "connect", ssid]
        if pw:
            argv += ["password", pw]
        try:
            r = subprocess.run(argv, capture_output=True, text=True, timeout=40)
            out = ((r.stdout or "") + (r.stderr or "")).strip()
        except Exception as e:
            out = "ERR %s" % e
        self.toast((L.tr("连接成功：") if "successfully" in out else L.tr("结果：")) + out[:80])

    def page_bt(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.pack_start(self.head("蓝牙", "蓝牙适配器、配对与已连接设备（BlueZ）"),
                       False, False, 0)
        c = self.card("蓝牙")
        show = sh("bluetoothctl show 2>/dev/null", 10)
        present = "Controller" in show
        self.lbl_bt = self.info("")
        if not present:
            self.lbl_bt.set_text(L.tr("未检测到蓝牙适配器。") +
                                 (L.tr("虚拟机需要直通 USB 蓝牙适配器。") if self.hw.get("type") == "vm"
                                  else L.tr("请确认硬件是否带蓝牙。")))
            c.pack_start(self.lbl_bt, False, False, 0)
        else:
            powered = "Powered: yes" in show
            c.pack_start(self.switch("蓝牙开关", powered, self.toggle_bt), False, False, 0)
            self.lbl_bt.set_text(sh("bluetoothctl show | grep -E 'Name|Address|Powered'"))
            c.pack_start(self.lbl_bt, False, False, 0)
            c.pack_start(self.btn("扫描附近设备", self.scan_bt), False, False, 0)
            self.list_bt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            c.pack_start(self.list_bt, False, False, 0)
            c.pack_start(self.info(L.tr("已配对设备：\n") +
                                   (sh("bluetoothctl devices Paired | head -8") or L.tr("（无）"))),
                         False, False, 0)
        box.pack_start(c, False, False, 0)

        return box

    def toggle_bt(self, on):
        if on:
            sh("rfkill unblock bluetooth")
            sh("systemctl start bluetooth 2>/dev/null")
            sh("bluetoothctl power on", 10)
        else:
            sh("bluetoothctl power off", 10)
        self.toast(L.tr("蓝牙已%s") % (L.tr("已开启") if on else L.tr("已关闭")))

    def scan_bt(self):
        if not hasattr(self, "list_bt"):
            return
        for ch in self.list_bt.get_children():
            self.list_bt.remove(ch)
        sh("bluetoothctl --timeout 6 scan on", 12)
        for ln in sh("bluetoothctl devices | head -12").splitlines():
            p = ln.split(" ", 2)
            if len(p) < 3:
                continue
            h = Gtk.Box(spacing=8)
            h.pack_start(Gtk.Label(label=p[2]), True, True, 0)
            h.pack_end(self.btn("配对", lambda m=p[1]: (sh("bluetoothctl pair %s" % m, 25),
                                                       self.toast("已发送配对请求"))), False, False, 0)
            self.list_bt.pack_start(h, False, False, 0)
        self.list_bt.show_all()

    def page_network(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.pack_start(self.head("网络", "有线 / 虚拟网卡状态、主机名与代理"), False, False, 0)
        c = self.card("连接状态")
        self.lbl_net = self.info("")
        c.pack_start(self.lbl_net, False, False, 0)
        c.pack_start(self.btn("刷新", self.refresh_net), False, False, 0)
        box.pack_start(c, False, False, 0)

        c2 = self.card("主机名")
        row = Gtk.Box(spacing=8)
        self.ent_host = Gtk.Entry(); self.ent_host.set_text(sh("hostname"))
        row.pack_start(self.ent_host, True, True, 0)
        row.pack_end(self.btn("应用", self.set_host), False, False, 0)
        c2.pack_start(row, False, False, 0)
        c2.pack_start(self.info("主机名只允许字母、数字、点和连字符；改完立即生效。"), False, False, 0)
        box.pack_start(c2, False, False, 0)

        c3 = self.card("代理")
        c3.pack_start(self.info(L.tr("当前环境变量：HTTP_PROXY=%s") %
                                (os.environ.get("HTTP_PROXY") or os.environ.get("http_proxy") or L.tr("未设置"))),
                      False, False, 0)
        c3.pack_start(self.info("如需代理，可在「AI 助手」里给接口单独配置请求头，"
                                "或在 ~/.xprofile 里写 export HTTPS_PROXY=…"), False, False, 0)
        box.pack_start(c3, False, False, 0)
        GLib.idle_add(self.refresh_net)
        return box

    def refresh_ext(self):
        if not hasattr(self, "lbl_ext"):
            return False
        L_ = []
        L_.append(sh("lsusb 2>/dev/null") or L.tr("USB：未发现设备"))
        L_.append("")
        L_.append(L.tr("== 移动存储 / 外接盘 =="))
        L_.append(sh("lsblk -o NAME,SIZE,TYPE,MOUNTPOINT,LABEL -e7 2>/dev/null | grep -E 'disk|part' | "
                     "awk '$3==\"part\"||$3==\"disk\"'") or L.tr("未检测到"))
        L_.append("")
        L_.append(L.tr("== 打印机 =="))
        L_.append(sh("lpstat -p -d 2>/dev/null | head -6") or L.tr("未添加打印机"))
        L_.append("")
        L_.append(L.tr("== 摄像头 / 采集 =="))
        L_.append(sh("ls /dev/video* 2>/dev/null | tr '\n' ' '") or L.tr("未检测到"))
        L_.append("")
        L_.append(L.tr("== 蓝牙 =="))
        L_.append(sh("bluetoothctl devices 2>/dev/null | head -8") or L.tr("无已配对设备"))
        L_.append("")
        L_.append(L.tr("== 串口 / 其他 =="))
        L_.append(sh("ls /dev/ttyUSB* /dev/ttyACM* 2>/dev/null | tr '\n' ' '") or L.tr("无"))
        self.lbl_ext.set_text("\n".join(L_))
        return False

    def refresh_net(self):
        ip = sh("ip -4 -o addr show scope global 2>/dev/null")
        gw = sh("ip route | awk '/default/{print $3; exit}'")
        dns = sh("grep -v '^#' /etc/resolv.conf 2>/dev/null | grep nameserver | head -2")
        txt = [ln.replace("  ", " ") for ln in ip.splitlines()] or [L.tr("没有 IPv4 地址")]
        self.lbl_net.set_text("\n".join(txt) + L.tr("\n网关：") + (gw or "-") + "\n" + dns)
        return False

    def set_host(self):
        out = root("set-hostname", self.ent_host.get_text().strip())
        self.toast(L.tr("主机名：") + out.strip()[:60])

    def page_link(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.pack_start(self.head("多设备协同",
                                 "手机 / 平板与这台电脑互通：用开源 KDE Connect 做通知同步与文件互传，"
                                 "另附一个零依赖的局域网文件共享。"), False, False, 0)
        c = self.card("KDE Connect（开源，GPL）")
        has = bool(sh("command -v kdeconnect-cli"))
        if has:
            c.pack_start(self.info("已安装。手机端装同名 App，同一 Wi-Fi 下即可发现本机。"),
                         False, False, 0)
            c.pack_start(self.info(sh("kdeconnect-cli -l --id-only 2>/dev/null | wc -l") + L.tr(" 台设备已配对")),
                         False, False, 0)
            c.pack_start(self.btn("打开 KDE Connect 设置",
                                  lambda: L.spawn("kdeconnect-settings")), False, False, 0)
        else:
            c.pack_start(self.info("未安装。点下面按钮会调用系统包管理器安装（需要联网，约 30–60MB）。"),
                         False, False, 0)
            c.pack_start(self.btn("安装 KDE Connect", self.install_kc), False, False, 0)
        box.pack_start(c, False, False, 0)

        c2 = self.card("局域网文件共享（本机临时 HTTP）")
        self.lbl_share = self.info("未开启")
        c2.pack_start(self.lbl_share, False, False, 0)
        row = Gtk.Box(spacing=8)
        row.pack_start(self.btn("在 ~/共享 上开启（端口 8899）", self.start_share), False, False, 0)
        row.pack_start(self.btn("停止", self.stop_share), False, False, 0)
        c2.pack_start(row, False, False, 0)
        c2.pack_start(self.info("同一局域网的手机/电脑用浏览器打开上面显示的地址即可下载文件；"
                                "只在本机网段可见，防火墙默认拦截外网。"), False, False, 0)
        box.pack_start(c2, False, False, 0)

        c3 = self.card("已连接的外接设备（实时探测）")
        self.lbl_ext = self.info("正在读取…")
        c3.pack_start(self.lbl_ext, False, False, 0)
        r3 = Gtk.Box(spacing=8)
        r3.pack_start(self.btn("重新扫描", self.refresh_ext), False, False, 0)
        r3.pack_start(self.btn("打开文件管理器看外接盘", lambda: L.spawn("thunar /media")),
                      False, False, 0)
        c3.pack_start(r3, False, False, 0)
        c3.pack_start(self.info("任何 USB 设备（U 盘、移动硬盘、打印机、摄像头、串口线、采集卡、"
                                "手机、网卡、蓝牙适配器）插上就会出现在这里，不用重启。"),
                      False, False, 0)
        box.pack_start(c3, False, False, 0)
        GLib.idle_add(self.refresh_ext)
        GLib.timeout_add(1000, self.upd_share)
        return box

    def install_kc(self):
        self.toast("正在安装 KDE Connect，请稍候…")
        def work():
            out = root("apt-install", "kdeconnect", timeout=600)
            GLib.idle_add(self.toast, L.tr("安装结束：") + out.strip().splitlines()[-1][:80])
        threading.Thread(target=work, daemon=True).start()

    def share_pid(self):
        p = os.path.join(L.CFG_DIR, "share.pid")
        try:
            pid = int(open(p, encoding="utf-8").read().strip())
            cmd = open("/proc/%d/cmdline" % pid, "rb").read().replace(b"\0", b" ").decode(errors="ignore")
            return pid if "http.server" in cmd and " 8899 " in (" " + cmd + " ") else 0
        except (OSError, ValueError):
            return 0

    def start_share(self):
        if self.share_pid():
            self.upd_share(); self.toast("文件共享已在运行"); return
        d = os.path.expanduser("~/共享")
        os.makedirs(d, exist_ok=True)
        os.makedirs(L.CFG_DIR, exist_ok=True)
        ip = sh("ip -4 -o addr show scope global | awk '{print $4}' | cut -d/ -f1 | head -1")
        try:
            p = subprocess.Popen(["python3", "-m", "http.server", "8899", "--bind", "0.0.0.0",
                                  "--directory", d], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
            time.sleep(.5)
            if p.poll() is not None:
                self.toast("共享启动失败：端口 8899 可能被占用"); return
            with open(os.path.join(L.CFG_DIR, "share.pid"), "w", encoding="utf-8") as f:
                f.write(str(p.pid))
            os.chmod(os.path.join(L.CFG_DIR, "share.pid"), 0o600)
            self.lbl_share.set_text(L.tr("已开启：http://%s:8899/  （目录 ~/共享）") % (ip or L.tr("本机IP")))
            self.toast("文件共享已开启；局域网内知道地址的人可读取共享目录")
        except Exception as e:
            self.toast(L.tr("共享启动失败：%s") % e)

    def stop_share(self):
        pid = self.share_pid()
        if pid:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        try:
            os.remove(os.path.join(L.CFG_DIR, "share.pid"))
        except FileNotFoundError:
            pass
        self.lbl_share.set_text(L.tr("未开启"))

    def upd_share(self):
        if hasattr(self, "lbl_share"):
            if self.share_pid():
                ip = sh("ip -4 -o addr show scope global | awk '{print $4}' | cut -d/ -f1 | head -1")
                self.lbl_share.set_text(L.tr("运行中：http://%s:8899/  （目录 ~/共享）") % (ip or L.tr("本机IP")))
            else:
                self.lbl_share.set_text(L.tr("未开启"))
        return True

    # ================= 个性化 =================
    def page_desktop(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.pack_start(self.head("桌面和个性化", "壁纸、主题、图标与桌面图标开关"), False, False, 0)
        c = self.card("壁纸")
        self.wp_combo = Gtk.ComboBoxText()
        try:
            wps = sorted([f for f in os.listdir("/usr/share/backgrounds")
                          if f.lower().endswith((".png", ".jpg", ".jpeg"))])
        except FileNotFoundError:
            wps = []
        for w in wps:
            self.wp_combo.append_text(w)
        curf = ""
        try:
            cj = json.load(open(os.path.join(L.CFG_DIR, "wallpaper.json"), encoding="utf-8"))
            curf = os.path.basename(cj.get("path", ""))
        except Exception:
            curf = os.path.basename(str(self.hw.get("wallpaper") or "avery-wallpaper.png"))
        if curf in wps:
            self.wp_combo.set_active(wps.index(curf))
        c.pack_start(self.wp_combo, False, False, 0)
        c.pack_start(self.btn("应用壁纸", self.apply_wall), False, False, 0)
        box.pack_start(c, False, False, 0)

        c2 = self.card("主题与图标")
        self.th_combo = Gtk.ComboBoxText()
        themes = sorted([d for d in os.listdir("/usr/share/themes")
                         if os.path.isdir("/usr/share/themes/" + d)])
        for x in themes:
            self.th_combo.append_text(x)
        curth = sh("xfconf-query -c xsettings -p /Net/ThemeName 2>/dev/null").strip()
        if curth in themes:
            self.th_combo.set_active(themes.index(curth))
        c2.pack_start(self.kv("界面主题", self.th_combo), False, False, 0)
        self.icon_combo = Gtk.ComboBoxText()
        icons = sorted([d for d in os.listdir("/usr/share/icons") if not d.startswith("avery")])
        for x in icons:
            self.icon_combo.append_text(x)
        curi = sh("xfconf-query -c xsettings -p /Net/IconThemeName 2>/dev/null").strip()
        if curi in icons:
            self.icon_combo.set_active(icons.index(curi))
        c2.pack_start(self.kv("图标主题", self.icon_combo), False, False, 0)
        c2.pack_start(self.info("第三方开源软件（Blender、GIMP、Firefox 等）保留它们自己的图标；"
                                "只有 Avery 系统自带组件用自绘图标。"), False, False, 0)
        c2.pack_start(self.btn("应用主题", self.apply_theme), False, False, 0)
        box.pack_start(c2, False, False, 0)

        c3 = self.card("桌面图标")
        # 这里列的就是自研桌面层真正画的那几个图标（旧版列"此电脑"，桌面层根本不画它，
        # 开关按了也没反应，属于假开关）。
        hide = self.desktop_hidden()
        for label in ("回收站", "文件系统", "主文件夹", "工具箱", "系统设置", "AI 助手"):
            c3.pack_start(self.switch(label, label not in hide,
                                      lambda v, k=label: self.toggle_desktop_icon(v, k)),
                          False, False, 0)
        c3.pack_start(self.info("桌面图标由自研桌面层绘制，改动立即生效；"
                                "关掉只是不显示，不会删除任何文件。"), False, False, 0)
        box.pack_start(c3, False, False, 0)
        return box

    def apply_wall(self):
        name = self.wp_combo.get_active_text()
        if not name:
            return
        p = "/usr/share/backgrounds/" + name
        try:
            r = subprocess.run(["avery-wallpaper", "--set", p], capture_output=True,
                               text=True, timeout=20)
            self.toast(("✓ " if r.returncode == 0 else "✗ ") + (r.stdout or r.stderr).strip()[:160])
        except Exception as e:
            self.toast(L.tr("壁纸应用失败：%s") % e)

    def apply_theme(self):
        th = self.th_combo.get_active_text()
        ic = self.icon_combo.get_active_text()
        ok = True
        if th:
            ok = xfset("xsettings", "/Net/ThemeName", th) and ok
            ok = xfset("xfwm4", "/general/theme", th) and ok
        if ic:
            ok = xfset("xsettings", "/Net/IconThemeName", ic) and ok
        self.toast("主题已应用" if ok else "主题写入失败，请检查 xfconf 服务")

    DESK = os.path.expanduser("~/.config/avery/desktop.json")

    def desktop_hidden(self):
        try:
            return set(json.load(open(self.DESK, encoding="utf-8")).get("hide") or [])
        except Exception:
            return set()

    def toggle_trash(self, on):
        # 回收站图标现在归桌面层的配置管；这个旧入口只做转发，避免两套开关打架
        self.toggle_desktop_icon(on, "回收站")

    def toggle_desktop_icon(self, on, key):
        hide = self.desktop_hidden()
        if on:
            hide.discard(key)
        else:
            hide.add(key)
        try:
            os.makedirs(os.path.dirname(self.DESK), exist_ok=True)
            tmp = self.DESK + ".%d.tmp" % os.getpid()
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"hide": sorted(hide)}, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.DESK)
            self.toast((L.tr("✓ 已显示 ") if on else L.tr("✓ 已隐藏 ")) + L.tr(key))
        except Exception as e:
            self.toast(L.tr("✗ 桌面图标设置写入失败：%s") % e)

    def page_display(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.pack_start(self.head("显示和亮度", "分辨率、刷新率、界面缩放与屏幕亮度"), False, False, 0)
        c = self.card("显示器")
        self.out_name, self.modes, self.rates = "", [], []
        for line in sh("xrandr --query").splitlines():
            if " connected" in line:
                self.out_name = line.split()[0]
                self.modes = [m.split("+")[0] for m in line.split()[3:]
                              if re.match(r"^\d+x\d+", m)]
                break
        cur = ""
        for tok in sh("xrandr --query | grep ' connected' | head -1").split():
            if re.match(r"^\d+x\d+", tok):
                cur = tok.split("+")[0]; break
        uniq = []
        for m in self.modes:
            if m not in uniq:
                uniq.append(m)
        self.res_combo = Gtk.ComboBoxText()
        sorted_modes = sorted(uniq, key=lambda s: (int(s.split("x")[0]), int(s.split("x")[1]))
                              if re.match(r"^\d+x\d+$", s) else (0, 0))
        for m in sorted_modes:
            self.res_combo.append_text(m)
        if cur in sorted_modes:
            self.res_combo.set_active(sorted_modes.index(cur))
        elif sorted_modes:
            self.res_combo.set_active(len(sorted_modes) - 1)
        c.pack_start(self.kv(L.tr("分辨率（%s）") % (self.out_name or "-"), self.res_combo), False, False, 0)

        # 刷新率：按 xrandr 解析「每个模式各自支持的刷新率」，切分辨率时联动重建，
        # 避免把 A 模式的刷新率用到 B 模式上（xrandr 会直接报错）
        self.mode_rates = {}
        cur_rate = ""
        try:
            for line in sh("xrandr --query").splitlines():
                if " connected" in line:
                    continue
                mm = re.match(r"^\s+(\d+x\d+)\s+(.*)$", line)
                if mm:
                    m = mm.group(1)
                    rr = []
                    for tok in mm.group(2).split():
                        raw = tok.replace("*", "").replace("+", "")
                        if re.match(r"^[\d.]+$", raw):
                            if raw not in rr:
                                rr.append(raw)
                            if "*" in tok and m == self.res_combo.get_active_text():
                                cur_rate = raw
                    if rr:
                        rr.sort(key=float, reverse=True)
                        self.mode_rates[m] = rr
        except Exception:
            pass
        self.rate_combo = Gtk.ComboBoxText()
        self.res_combo.connect("changed", self.rebuild_rates)
        self.rebuild_rates()
        if cur_rate:
            self.select_rate(cur_rate)
        c.pack_start(self.kv("刷新率", self.rate_combo), False, False, 0)

        self.scale_combo = Gtk.ComboBoxText()
        for s in ["100%", "125%", "150%", "175%", "200%"]:
            self.scale_combo.append_text(s)
        try:
            dpi = int(sh("xfconf-query -c xsettings -p /Xft/DPI 2>/dev/null") or 96)
        except Exception:
            dpi = 96
        self.scale_combo.set_active({96: 0, 120: 1, 144: 2, 168: 3, 192: 4}.get(dpi, 0))
        c.pack_start(self.kv("界面缩放", self.scale_combo), False, False, 0)

        self.bright = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 30, 100, 5)
        self.bright.set_value(100)
        c.pack_start(self.kv("亮度（软件调光）", self.bright), False, False, 0)
        c.pack_start(self.btn("应用", self.apply_display), False, False, 0)
        c.pack_start(self.info("分辨率与缩放作用于整机；亮度用 xrandr 软件调光，"
                               "不支持的显卡上滑块无效属正常。"), False, False, 0)
        box.pack_start(c, False, False, 0)

        g = self.card("图形加速（合成器 / 垂直同步）")
        comp = sh("xfconf-query -c xfwm4 -p /general/use_compositing 2>/dev/null").strip()
        self.comp_sw = Gtk.Switch()
        self.comp_sw.set_active(comp.lower() in ("true", "1"))
        self.comp_sw.connect("notify::active", self.toggle_compositing)
        g.pack_start(self.kv("窗口合成（阴影、圆角、过渡动画）", self.comp_sw), False, False, 0)

        vsync = sh("xfconf-query -c xfwm4 -p /general/vsync 2>/dev/null").strip()
        self.vsync_sw = Gtk.Switch()
        self.vsync_sw.set_active(vsync.lower() not in ("", "no", "none", "false", "0"))
        self.vsync_sw.connect("notify::active", self.toggle_vsync)
        g.pack_start(self.kv("垂直同步（减少撕裂，低端显卡可关）", self.vsync_sw), False, False, 0)

        gl = sh("glxinfo -B 2>/dev/null | grep -i 'OpenGL renderer'").strip()
        g.pack_start(self.info(L.tr("当前渲染器：%s") % (gl.split(":", 1)[1].strip() if ":" in gl else L.tr("未知（未装 glxinfo）"))),
                     False, False, 0)
        g.pack_start(self.info("合成器状态：%s · Xorg 驱动：%s"
                               % ("已开启" if self.comp_sw.get_active() else "已关闭",
                                  (sh("grep -ho 'Driver.*' /var/log/Xorg.0.log 2>/dev/null | head -1")
                                   or "未知").strip())),
                     False, False, 0)
        g.pack_start(self.btn("恢复默认显示（xrandr --auto）", self.reset_display), False, False, 0)
        box.pack_start(g, False, False, 0)
        return box

    def toggle_compositing(self, sw, *_a):
        on = sw.get_active()
        ok = xfset("xfwm4", "/general/use_compositing", str(on).lower(), "bool")
        if ok:
            sh("xfwm4 --replace >/dev/null 2>&1 &")
        self.toast(L.tr("窗口合成已%s") % (L.tr("已开启") if on else L.tr("已关闭")) if ok else "合成设置写入失败")

    def toggle_vsync(self, sw, *_a):
        on = sw.get_active()
        # Xfwm4 的 vsync 是枚举（glx/xrender/no），不是布尔值。
        ok = xfset("xfwm4", "/general/vsync", "glx" if on else "no", "string")
        if ok:
            sh("xfwm4 --replace >/dev/null 2>&1 &")
        self.toast(L.tr("垂直同步已%s") % (L.tr("已开启") if on else L.tr("已关闭")) if ok else "垂直同步写入失败")

    def rebuild_rates(self, *_a):
        """分辨率变更后重建刷新率候选项，并默认选当前/最高那档。"""
        mode = self.res_combo.get_active_text()
        self.rate_combo.remove_all()
        rr = self.mode_rates.get(mode) or []
        if not rr:
            rr = sorted({r for v in self.mode_rates.values() for r in v}, key=float, reverse=True)
        for r in rr:
            self.rate_combo.append_text(r + " Hz")
        if rr:
            self.rate_combo.set_active(0)

    def select_rate(self, rate):
        txt = rate + " Hz"
        model = self.rate_combo.get_model()
        for i in range(model.iter_n_children(None)):
            if model[i][0] == txt:
                self.rate_combo.set_active(i)
                return

    def reset_display(self, *_a):
        sh("xrandr --auto", 15)
        sh("xrandr --output %s --brightness 1.0" % self.out_name if self.out_name else "true")
        self.toast("已恢复默认显示设置")

    def apply_display(self):
        mode = self.res_combo.get_active_text()
        rate = (self.rate_combo.get_active_text() or "").replace(" Hz", "").strip()
        if rate and mode and self.mode_rates.get(mode) and rate not in self.mode_rates[mode]:
            self.toast(L.tr("该分辨率不支持 %s Hz，已改用支持的最高刷新率") % rate)
            rate = self.mode_rates[mode][0]
        ok = True
        if self.out_name and mode:
            cmd = ["xrandr", "--output", self.out_name, "--mode", mode]
            if rate:
                cmd += ["--rate", rate]
            try:
                ok = subprocess.run(cmd, capture_output=True, timeout=15).returncode == 0
            except Exception:
                ok = False
        dpi = {"100%": 96, "125%": 120, "150%": 144, "175%": 168, "200%": 192}.get(
            self.scale_combo.get_active_text(), 96)
        ok = xfset("xsettings", "/Xft/DPI", dpi, "int") and ok
        if self.out_name:
            try:
                ok = subprocess.run(["xrandr", "--output", self.out_name, "--brightness",
                                     "%.2f" % (self.bright.get_value() / 100.0)],
                                    capture_output=True, timeout=15).returncode == 0 and ok
            except Exception:
                ok = False
        self.toast("显示设置已应用" if ok else "部分显示设置未应用；请检查分辨率/刷新率组合")

    def page_sound(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.pack_start(self.head("声音", "输出设备与音量（PulseAudio / PipeWire）"), False, False, 0)
        c = self.card("输出")
        self.sink_combo = Gtk.ComboBoxText()
        self.sinks = []
        for ln in sh("pactl list short sinks 2>/dev/null").splitlines():
            p = ln.split("\t")
            if len(p) >= 2:
                self.sinks.append(p[1])
                self.sink_combo.append_text(p[1])
        if self.sinks:
            self.sink_combo.set_active(0)
        c.pack_start(self.kv("输出设备", self.sink_combo), False, False, 0)
        self.vol = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 120, 5)
        self.vol.set_value(60)
        c.pack_start(self.kv("音量", self.vol), False, False, 0)
        row = Gtk.Box(spacing=8)
        row.pack_start(self.btn("应用音量", self.apply_vol), False, False, 0)
        row.pack_start(self.btn("静音 / 取消静音", self.toggle_mute), False, False, 0)
        row.pack_start(self.btn("测试音", self.test_sound), False, False, 0)
        c.pack_start(row, False, False, 0)
        c.pack_start(self.info("虚拟机默认用虚拟声卡；宿主机有声音输出时才能在客户机里听到。"),
                     False, False, 0)
        box.pack_start(c, False, False, 0)

        # ---- 输入 / 麦克风 ----
        c2 = self.card("输入（麦克风 / 采集卡 / 耳机麦）")
        self.src_combo = Gtk.ComboBoxText()
        self.sources = []
        for ln in sh("pactl list short sources 2>/dev/null").splitlines():
            p = ln.split("\t")
            if len(p) >= 2 and not p[1].endswith(".monitor"):
                self.sources.append(p[1])
                self.src_combo.append_text(p[1])
        if self.sources:
            self.src_combo.set_active(0)
        else:
            self.src_combo.append_text(L.tr("未检测到输入设备"))
        c2.pack_start(self.kv("输入设备", self.src_combo), False, False, 0)
        self.micvol = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 120, 5)
        self.micvol.set_value(80)
        c2.pack_start(self.kv("麦克风音量", self.micvol), False, False, 0)
        row2 = Gtk.Box(spacing=8)
        row2.pack_start(self.btn("应用音量", self.apply_mic_vol), False, False, 0)
        row2.pack_start(self.btn("静音 / 取消静音", self.toggle_mic_mute), False, False, 0)
        row2.pack_start(self.btn("录音 3 秒测试", self.test_mic), False, False, 0)
        c2.pack_start(row2, False, False, 0)
        c2.pack_start(self.info(L.tr("检测到的采集设备：")
                                + (sh("arecord -l 2>/dev/null | grep -c '^card'") or "0")
                                + L.tr(" 个声卡输入 · 录到的文件保存在 ~/录音 下，可直接播放确认。")),
                     False, False, 0)
        c2.pack_start(self.info("笔记本内置麦、USB 麦克风、带麦耳机、采集卡插上后刷新本页即可看到。"),
                     False, False, 0)
        box.pack_start(c2, False, False, 0)
        return box

    def apply_mic_vol(self):
        s = self.src_combo.get_active_text() or "@DEFAULT_SOURCE@"
        run(["pactl", "set-source-volume", s, "%d%%" % int(self.micvol.get_value())])
        self.toast(L.tr("麦克风音量 %d%%") % int(self.micvol.get_value()))

    def toggle_mic_mute(self):
        s = self.src_combo.get_active_text() or "@DEFAULT_SOURCE@"
        run(["pactl", "set-source-mute", s, "toggle"])
        self.toast("已切换麦克风静音状态")

    def test_mic(self):
        d = os.path.expanduser("~/录音")
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, time.strftime("测试-%H%M%S.wav"))
        s = self.src_combo.get_active_text() or "@DEFAULT_SOURCE@"
        # 设备名/路径来自用户选择：统一走列表参数，不再拼 shell 字符串（v113 修）
        try:
            subprocess.run(["parecord", "--device=" + s, "--file-format=wav", p],
                           capture_output=True, timeout=4)
        except subprocess.TimeoutExpired:
            pass
        except Exception:
            pass
        if not (os.path.exists(p) and os.path.getsize(p) > 1000):
            try:
                subprocess.run(["arecord", "-q", "-f", "cd", "-d", "3", p],
                               capture_output=True, timeout=6)
            except subprocess.TimeoutExpired:
                pass
            except Exception:
                pass
        if os.path.exists(p) and os.path.getsize(p) > 1000:
            self.toast(L.tr("已录音：%s") % p)
            subprocess.Popen(["paplay", p], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        else:
            self.toast("没录到声音：检查输入设备是否被静音或未接入")

    def apply_vol(self):
        s = self.sink_combo.get_active_text() or "@DEFAULT_SINK@"
        run(["pactl", "set-sink-volume", s, "%d%%" % int(self.vol.get_value())])
        self.toast(L.tr("音量 %d%%") % int(self.vol.get_value()))

    def toggle_mute(self):
        s = self.sink_combo.get_active_text() or "@DEFAULT_SINK@"
        run(["pactl", "set-sink-mute", s, "toggle"])
        self.toast("已切换静音状态")

    def test_sound(self):
        sh("paplay /usr/share/sounds/freedesktop/stereo/complete.oga 2>/dev/null || "
           "aplay -q /usr/share/sounds/alsa/Front_Center.wav 2>/dev/null")
        self.toast("已播放测试音（听不到请看输出设备是否是虚拟声卡）")

    def page_notify(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.pack_start(self.head("通知和状态栏", "通知横幅、免打扰与任务栏（胶囊）行为"), False, False, 0)
        c = self.card("通知")
        dnd = sh("xfconf-query -c xfce4-notifyd -p /do-not-disturb 2>/dev/null") == "true"
        c.pack_start(self.switch("免打扰", dnd, self.set_dnd,
                                 "打开后所有通知静默进历史，不弹横幅。"), False, False, 0)
        c.pack_start(self.btn("发一条测试通知", self.test_notify), False, False, 0)
        c.pack_start(self.btn("打开通知历史", self.open_notify_log), False, False, 0)
        c.pack_start(self.info(L.tr("通知服务：%s") % (L.tr("运行中") if sh("pgrep -x xfce4-notifyd") else L.tr("未运行"))),
                     False, False, 0)
        box.pack_start(c, False, False, 0)

        c2 = self.card("任务栏（胶囊）")
        ch = L.load_json("dock.json", {}) or {}
        c2.pack_start(self.switch("固定显示（不自动隐藏）", not ch.get("autohide", False),
                                  self.set_autohide), False, False, 0)
        self.size = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 80, 140, 5)
        self.size.set_value(float(ch.get("scale", 100)))
        c2.pack_start(self.kv("胶囊大小", self.size), False, False, 0)
        c2.pack_start(self.btn("应用并重启任务栏", self.apply_dock), False, False, 0)
        c2.pack_start(self.info("胶囊右侧固定有一个 Avery AI 入口；未配置 Key 时它是灰的，"
                                "点一下会跳到 AI 设置。"), False, False, 0)
        box.pack_start(c2, False, False, 0)
        return box

    def set_dnd(self, on):
        if not xfset("xfce4-notifyd", "/do-not-disturb", str(on).lower(), "bool"):
            self.toast("免打扰设置写入失败")

    def test_notify(self):
        sh("notify-send -i avery '%s' '%s'" % (L.tr("Avery 通知"), L.tr("这是一条测试通知：收到说明通知服务正常。")))

    def open_notify_log(self):
        p = os.path.expanduser("~/.cache/xfce4-notifyd/notify.log")
        if os.path.exists(p):
            L.spawn("mousepad " + p)
        else:
            self.toast("还没有通知历史")

    def set_autohide(self, on):
        ch = L.load_json("dock.json", {}) or {}
        ch["autohide"] = not on
        L.save_json("dock.json", ch)

    def _restart_dock(self):
        """杀掉胶囊并由守护脚本重新拉起（守护不存在就先起守护）"""
        sh("pkill -f '[a]very-dock' >/dev/null 2>&1; sleep 0.5; "
           "pgrep -f '[a]very-dock-run' >/dev/null || "
           "setsid nohup avery-dock-run >/dev/null 2>&1 & sleep 0.8; "
           "pgrep -f '[a]very-dock\\.py' >/dev/null || echo AVERY_DOCK_RESTART_FAIL")

    def apply_dock(self):
        ch = L.load_json("dock.json", {}) or {}
        ch["scale"] = int(self.size.get_value())
        L.save_json("dock.json", ch)
        # [a]very-dock 这个写法是为了不让 pkill 匹配到自己所在的 bash -c 命令行，
        # 否则 shell 先被自己杀掉，"重启"永远不执行（v106 修）
        # 实际存在的是 avery-dock-run（守护），没有 avery-dock 这个命令，
        # 以前"重启任务栏"其实是执行了一条不存在的命令（v106 修）
        self._restart_dock()
        self.toast("任务栏已重启")

    # ================= 语言（7.3.5 新增，与首次开机语言选择同一套配置） =================
    def page_lang(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.pack_start(self.head("语言",
                                 "选择界面与系统区域语言。切换后新打开的窗口立即生效；"
                                 "胶囊与已打开的程序在重新登录后完全生效。"), False, False, 0)
        c = self.card("系统语言")
        box.pack_start(c, False, False, 0)
        cur = L.ui_lang()
        self._lang_pick = cur
        group = None
        for code, label, sub in (
                ("zh", "中文（简体）", "简体中文界面，系统区域 zh_CN.UTF-8"),
                ("en", "English", "English interface, locale en_US.UTF-8")):
            rb = Gtk.RadioButton.new_with_label_from_widget(group, label)
            if group is None:
                group = rb
            rb.set_active(code == cur)
            rb.connect("toggled", lambda w, c=code: setattr(self, "_lang_pick", c)
                       if w.get_active() else None)
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            row.pack_start(rb, False, False, 0)
            row.pack_start(self.info(sub), False, False, 0)
            c.pack_start(row, False, False, 0)
        c.pack_start(self.info(L.tr("当前语言：%s") % ("中文（简体）" if cur == "zh" else "English")),
                     False, False, 0)

        def apply_lang():
            code = getattr(self, "_lang_pick", cur)
            if code == L.ui_lang():
                return
            L.set_ui_lang(code)
            L.apply_locale(code)
            name = "中文（简体）" if code == "zh" else "English"
            GLib.idle_add(self.refresh_lang)
            GLib.idle_add(lambda: (self.toast(L.tr("已切换到%s，重新登录后完全生效") % name), False)[1])
        c.pack_start(self.btn("切换语言", apply_lang), False, False, 0)
        return box

    # ================= 系统 =================
    def page_system(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        tname = {"vm": "虚拟机", "laptop": "笔记本", "desktop": "台式机"}.get(
            self.hw.get("type"), "未知")
        box.pack_start(self.head("系统", L.tr("本机检测结果：%s · %s %s") % (
            L.tr(tname), self.hw.get("bios", {}).get("vendor", ""),
            self.hw.get("bios", {}).get("product", ""))), False, False, 0)

        c = self.card("设备规格")
        c.pack_start(self.kv("机型", tname), False, False, 0)
        c.pack_start(self.kv("处理器", self.hw.get("cpu", {}).get("model", "?")), False, False, 0)
        c.pack_start(self.kv("线程 / 内存", L.tr("%s 线程 · %s MB（可用 %s MB）") % (
            self.hw.get("cpu", {}).get("threads", "?"),
            self.hw.get("mem", {}).get("total_mb", 0),
            self.hw.get("mem", {}).get("available_mb", 0))), False, False, 0)
        c.pack_start(self.kv("显卡", " / ".join(self.hw.get("gpu", {}).get("adapters", []))),
                     False, False, 0)
        c.pack_start(self.kv("电池", L.tr("有（%s）") % "、".join(
            "%s %s%%" % (b["name"], b["capacity"]) for b in self.hw.get("battery", []))
            if self.has_bat else "无（台式机 / 虚拟机，插电运行）"), False, False, 0)
        c.pack_start(self.kv("触控板", "有" if self.has_tp else "无"), False, False, 0)
        c.pack_start(self.kv("系统版本", L.tr("%s · 内核 %s · %s") % (
            self.hw.get("os", ""), self.hw.get("kernel", ""), self.hw.get("arch", ""))),
                     False, False, 0)
        row = Gtk.Box(spacing=8)
        row.pack_start(self.btn("复制系统信息", self.copy_sysinfo), False, False, 0)
        row.pack_start(self.btn("重新检测", self.redetect), False, False, 0)
        row.pack_start(self.btn("打开此电脑", lambda: L.spawn("avery-computer")), False, False, 0)
        c.pack_start(row, False, False, 0)
        box.pack_start(c, False, False, 0)

        c2 = self.card("时间与日期")
        self.lbl_time = self.info("")
        c2.pack_start(self.lbl_time, False, False, 0)
        self.ntp_sw = self.switch("自动同步网络时间（NTP）",
                                  self.hw.get("ntp") == "yes", self.set_ntp,
                                  "开启后由 systemd-timesyncd 向时间服务器校时。")
        c2.pack_start(self.ntp_sw, False, False, 0)
        self.tz_combo = Gtk.ComboBoxText.new_with_entry()
        for z in ["Asia/Shanghai", "Asia/Hong_Kong", "Asia/Taipei", "Asia/Tokyo",
                  "Europe/London", "Europe/Paris", "America/New_York", "UTC"]:
            self.tz_combo.append_text(z)
        self.tz_combo.get_child().set_text(self.hw.get("timezone") or "Asia/Shanghai")
        c2.pack_start(self.kv("时区", self.tz_combo), False, False, 0)
        c2.pack_start(self.btn("应用时区", self.set_tz), False, False, 0)
        box.pack_start(c2, False, False, 0)

        c3 = self.card("系统信息")
        c3.pack_start(self.kv("软件包", root("snapshot-info").replace("\n", " · ")), False, False, 0)
        c3.pack_start(self.kv("会话", L.tr("%s · %s") % (self.hw.get("session", "x11"),
                                                  sh("echo $XDG_CURRENT_DESKTOP"))), False, False, 0)
        c3.pack_start(self.info("开源许可：桌面环境与系统组件使用开源软件（GPL 等自由软件许可）；"
                                "Avery 自有组件（胶囊任务栏、本地工具箱、设置中心、AI 助手、"
                                "系统图标）为自研原创实现。第三方程序保留各自图标与许可，未做改写。"),
                      False, False, 0)
        box.pack_start(c3, False, False, 0)
        GLib.timeout_add(1000, self.tick_time)
        return box

    def tick_time(self):
        if not hasattr(self, "lbl_time"):
            return False
        self.lbl_time.set_text(time.strftime(L.tr("现在：%Y年%m月%d日 %H:%M:%S（%A）")) +
                               "\n" + (sh("timedatectl show -p NTPSynchronized --value") and
                                       L.tr("已同步：%s") % sh("timedatectl show -p NTPSynchronized --value")))
        return True

    def copy_sysinfo(self):
        txt = sh("avery-hwinfo --pretty", 15) + "\n" + sh("uname -a")
        cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        cb.set_text(txt, -1)
        self.toast("系统信息已复制到剪贴板")

    def redetect(self):
        self.hw = load_hw()
        self.toast(L.tr("已重新检测：%s") % L.tr({"vm": "虚拟机", "laptop": "笔记本",
                                       "desktop": "台式机"}.get(self.hw.get("type"), "未知")))

    def set_ntp(self, on):
        out = root("set-ntp", "true" if on else "false")
        self.toast(L.tr("NTP：") + out.strip()[:20])

    def set_tz(self):
        tz = self.tz_combo.get_child().get_text().strip()
        out = root("set-timezone", tz)
        self.toast(L.tr("时区：") + out.strip()[:40])

    # ---------------- 应用 ----------------
    def page_apps(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.pack_start(self.head(nav_tr("应用"), "已安装的图形程序；可打开或卸载（卸载走系统包管理器）"),
                       False, False, 0)
        c = self.card("已安装")
        self.ent_filter = Gtk.Entry(); self.ent_filter.set_placeholder_text(L.tr("搜索应用…"))
        self.ent_filter.connect("changed", lambda *a: self.fill_apps())
        c.pack_start(self.ent_filter, False, False, 0)
        self.app_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        c.pack_start(self.app_box, False, False, 0)
        box.pack_start(c, False, False, 0)
        self.apps_data = self.scan_apps()
        self.fill_apps()
        return box

    def scan_apps(self):
        out = []
        for d in ("/usr/share/applications", "/usr/local/share/applications",
                  os.path.expanduser("~/.local/share/applications")):
            if not os.path.isdir(d):
                continue
            for f in sorted(os.listdir(d)):
                if not f.endswith(".desktop"):
                    continue
                p = os.path.join(d, f)
                name = exe = ""
                nodisp = False
                try:
                    for ln in open(p, encoding="utf-8", errors="ignore"):
                        if ln.startswith("Name=") and not name:
                            name = ln.split("=", 1)[1].strip()
                        elif ln.startswith("Exec=") and not exe:
                            exe = ln.split("=", 1)[1].strip()
                        elif ln.startswith("NoDisplay=true"):
                            nodisp = True
                except Exception:
                    continue
                if not name or nodisp:
                    continue
                out.append({"name": name, "exe": exe, "file": p})
        out.sort(key=lambda x: x["name"].lower())
        return out

    def fill_apps(self):
        for ch in self.app_box.get_children():
            self.app_box.remove(ch)
        q = self.ent_filter.get_text().strip().lower()
        shown = 0
        for a in self.apps_data:
            if q and q not in a["name"].lower():
                continue
            h = Gtk.Box(spacing=8)
            h.pack_start(Gtk.Label(label=a["name"]), True, True, 0)
            h.pack_end(self.btn("卸载", lambda n=a: self.uninstall(n)), False, False, 0)
            h.pack_end(self.btn("打开", lambda e=a: L.spawn(e["exe"])), False, False, 0)
            self.app_box.pack_start(h, False, False, 0)
            shown += 1
            if shown > 120:
                break
        self.app_box.show_all()

    def uninstall(self, app):
        try:
            q = subprocess.run(["dpkg-query", "-S", app["file"]], capture_output=True, text=True, timeout=8)
            pkg = q.stdout.strip().rsplit(": ", 1)[0] if q.returncode == 0 else ""
        except Exception:
            pkg = ""
        if not pkg or "/" in pkg:
            self.toast(L.tr("找不到「%s」对应的软件包，请用软件中心卸载") % app["name"])
            return
        dlg = Gtk.MessageDialog(transient_for=self, modal=True,
                                message_type=Gtk.MessageType.QUESTION,
                                buttons=Gtk.ButtonsType.OK_CANCEL,
                                text=L.tr("卸载 %s？") % app["name"])
        dlg.format_secondary_text(L.tr("将卸载 %s。系统会先模拟依赖，可能移除桌面核心组件时拒绝。") % pkg)
        if dlg.run() == Gtk.ResponseType.OK:
            try:
                r = subprocess.run(ROOT + ["apt-remove", pkg], capture_output=True,
                                   text=True, timeout=1800)
                out = (r.stdout + r.stderr).strip()
                self.toast((L.tr("卸载完成：") if r.returncode == 0 else L.tr("卸载被拒绝或失败：")) + out[-150:])
            except Exception as e:
                self.toast(L.tr("卸载失败：%s") % e)
            self.apps_data = self.scan_apps(); self.fill_apps()
        dlg.destroy()

    # ---------------- 健康使用设备 ----------------
    def page_tools(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        box.pack_start(self.head("工具与优化",
                                 "白板、壁纸、加速、清理、卸载都在这里；安装与更新会联网，卸载不等同可逆。"),
                       False, False, 0)

        c = self.card("加速引擎 · 疾风 Gale")
        st = sh("avery-boost status 2>/dev/null") or "状态未知"
        c.pack_start(self.info(st, mono=True), False, False, 0)
        row = Gtk.Box(spacing=8)
        row.pack_start(self.btn("打开加速面板", lambda: L.spawn("avery-boost-gui")), False, False, 0)
        row.pack_start(self.btn("一键清理", lambda: L.spawn("avery-clean-gui")), False, False, 0)
        c.pack_start(row, False, False, 0)
        box.pack_start(c, False, False, 0)

        c = self.card("白板（教学 / 开会）")
        c.pack_start(self.info("多页画布、画笔 / 荧光笔 / 橡皮、导出 PNG 与 PDF，支持全屏演示。"),
                     False, False, 0)
        row = Gtk.Box(spacing=8)
        row.pack_start(self.btn("打开白板", lambda: L.spawn("avery-whiteboard")), False, False, 0)
        c.pack_start(row, False, False, 0)
        box.pack_start(c, False, False, 0)

        c = self.card("壁纸与锁屏")
        c.pack_start(self.info("桌面壁纸和锁屏壁纸可以分别设置，支持任意本地图片。"), False, False, 0)
        row = Gtk.Box(spacing=8)
        row.pack_start(self.btn("设置壁纸", lambda: L.spawn("avery-wallpaper")), False, False, 0)
        c.pack_start(row, False, False, 0)
        box.pack_start(c, False, False, 0)

        c = self.card("输入法与词库")
        c.pack_start(self.info("候选词数量、模糊音、云拼音开关，以及行业词库一键导入（本地词库，不联网）。"),
                     False, False, 0)
        row = Gtk.Box(spacing=8)
        row.pack_start(self.btn("打开输入法设置", lambda: L.spawn("avery-ime")), False, False, 0)
        c.pack_start(row, False, False, 0)
        box.pack_start(c, False, False, 0)

        c = self.card("软件卸载")
        c.pack_start(self.info("只列出你自己装的软件，系统组件自动过滤，卸载前二次确认。"), False, False, 0)
        row = Gtk.Box(spacing=8)
        row.pack_start(self.btn("卸载软件", lambda: L.spawn("avery-uninstall")), False, False, 0)
        c.pack_start(row, False, False, 0)
        box.pack_start(c, False, False, 0)

        c = self.card("应用工坊（AI 写软件）")
        c.pack_start(self.info("用一句话描述需求，Avery AI 直接生成一个可运行的专属小程序，"
                               "自动生成中文应用图标；没配 AI 也可以用内置模板。"), False, False, 0)
        row = Gtk.Box(spacing=8)
        row.pack_start(self.btn("打开应用工坊", lambda: L.spawn("avery-forge")), False, False, 0)
        row.pack_start(self.btn("我的应用目录", lambda: L.spawn("thunar %s" % os.path.expanduser("~/应用"))),
                       False, False, 0)
        c.pack_start(row, False, False, 0)
        box.pack_start(c, False, False, 0)

        c = self.card("权限与快捷键")
        c.pack_start(self.info("软件权限在「隐私和安全」里统一管理；Super 组合键可以随时查。"), False, False, 0)
        row = Gtk.Box(spacing=8)
        row.pack_start(self.btn("权限中心", lambda: L.spawn("avery-permctl gui")), False, False, 0)
        row.pack_start(self.btn("快捷键速查", lambda: L.spawn("avery-shortcuts --help")), False, False, 0)
        c.pack_start(row, False, False, 0)
        box.pack_start(c, False, False, 0)

        c = self.card("系统更新（补丁包）")
        c.pack_start(self.info("openAveryOS 7 用补丁包升级，不必重装：sudo avery-patch apply 补丁文件。"),
                     False, False, 0)
        c.pack_start(self.info(sh("avery-patch list 2>/dev/null | head -3"), mono=True), False, False, 0)
        box.pack_start(c, False, False, 0)
        return box

    def page_health(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.pack_start(self.head("健康使用设备", "本机屏幕使用时长（纯本地统计，不上传）"),
                       False, False, 0)
        c = self.card("今天")
        self.lbl_health = Gtk.Label(); self.lbl_health.set_xalign(0)
        self.lbl_health.get_style_context().add_class("big")
        c.pack_start(self.lbl_health, False, False, 0)
        c.pack_start(self.info("统计方式：每 30 秒采样鼠标与活动窗口；连续 10 分钟无输入按空闲处理。"),
                     False, False, 0)
        box.pack_start(c, False, False, 0)

        c2 = self.card("最近 7 天")
        self.lbl_week = self.info("")
        c2.pack_start(self.lbl_week, False, False, 0)
        box.pack_start(c2, False, False, 0)

        c3 = self.card("提醒")
        hc = L.load_json("health.json", {}) or {}
        c3.pack_start(self.switch("开启使用提醒", hc.get("remind", False), self.set_remind,
                                  "连续使用超过设定时长时，用系统通知提醒休息。"), False, False, 0)
        self.spin_limit = Gtk.SpinButton.new_with_range(30, 480, 15)
        self.spin_limit.set_value(int(hc.get("limit", 120)))
        c3.pack_start(self.kv("提醒阈值（分钟）", self.spin_limit), False, False, 0)
        c3.pack_start(self.btn("保存", self.save_health), False, False, 0)
        box.pack_start(c3, False, False, 0)
        GLib.idle_add(self.refresh_health)
        return box

    def refresh_health(self):
        def work():
            today = sh("avery-screentime --today")
            week = sh("avery-screentime --week")
            GLib.idle_add(self.lbl_health.set_text, today or L.tr("0 分钟"))
            GLib.idle_add(self.lbl_week.set_text, week or L.tr("还没有数据"))
        threading.Thread(target=work, daemon=True).start()
        return False

    def set_remind(self, on):
        hc = L.load_json("health.json", {}) or {}
        hc["remind"] = on
        L.save_json("health.json", hc)

    def save_health(self):
        hc = L.load_json("health.json", {}) or {}
        hc["limit"] = int(self.spin_limit.get_value())
        L.save_json("health.json", hc)
        self.toast("已保存")

    # ---------------- 辅助功能 ----------------
    def page_access(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.pack_start(self.head("辅助功能", "字体、对比度、鼠标指针与屏幕阅读"), False, False, 0)
        c = self.card("显示")
        self.font_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 80, 200, 10)
        self.font_scale.set_value(100)
        c.pack_start(self.kv("字体大小（%）", self.font_scale), False, False, 0)
        c.pack_start(self.btn("应用字体大小", self.apply_font), False, False, 0)
        hc = sh("xfconf-query -c xsettings -p /Net/ThemeName 2>/dev/null").strip()
        c.pack_start(self.switch("高对比度主题", hc.endswith("-dark") or "HighContrast" in hc,
                                 self.toggle_contrast), False, False, 0)
        box.pack_start(c, False, False, 0)

        c2 = self.card("鼠标与键盘")
        self.cursor = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 16, 64, 4)
        self.cursor.set_value(24)
        c2.pack_start(self.kv("指针大小", self.cursor), False, False, 0)
        c2.pack_start(self.btn("应用指针大小", self.apply_cursor), False, False, 0)
        c2.pack_start(self.btn("键盘辅助功能（系统真实设置）",
                              lambda: L.spawn("xfce4-accessibility-settings")), False, False, 0)
        c2.pack_start(self.info("粘滞键、慢速键、弹跳键在 XFCE 辅助功能面板中设置；这里不再放假开关。"),
                      False, False, 0)
        box.pack_start(c2, False, False, 0)

        c3 = self.card("屏幕阅读 / 屏幕键盘")
        has_orca = bool(sh("command -v orca"))
        has_kb = bool(sh("command -v onboard") or sh("command -v florence"))
        c3.pack_start(self.info(L.tr("屏幕阅读器（Orca）：%s") % (L.tr("已安装，点下面启动") if has_orca else L.tr("未安装"))),
                      False, False, 0)
        row = Gtk.Box(spacing=8)
        if has_orca:
            row.pack_start(self.btn("启动 Orca", lambda: L.spawn("orca")), False, False, 0)
        else:
            row.pack_start(self.btn("安装 Orca", lambda: self.install_pkg("gnome-orca")), False, False, 0)
        if has_kb:
            row.pack_start(self.btn("打开屏幕键盘",
                                    lambda: L.spawn("onboard" if sh("command -v onboard") else "florence")),
                           False, False, 0)
        else:
            row.pack_start(self.btn("安装屏幕键盘", lambda: self.install_pkg("onboard")), False, False, 0)
        c3.pack_start(row, False, False, 0)
        box.pack_start(c3, False, False, 0)
        return box

    def install_pkg(self, pkg):
        self.toast(L.tr("正在安装 %s…") % pkg)
        def work():
            try:
                r = subprocess.run(ROOT + ["apt-install", pkg], capture_output=True,
                                   text=True, timeout=900)
                out = (r.stdout + r.stderr).strip()
                msg = (L.tr("%s 安装完成") % pkg) if r.returncode == 0 else (L.tr("%s 安装失败：%s") % (pkg, out[-90:]))
            except Exception as e:
                msg = L.tr("%s 安装失败：%s") % (pkg, e)
            GLib.idle_add(self.toast, msg)
        threading.Thread(target=work, daemon=True).start()

    def apply_font(self):
        pct = int(self.font_scale.get_value())
        size = 10.0 * pct / 100.0
        ok1 = xfset("xsettings", "/Gtk/FontName", "Noto Sans CJK SC %.1f" % size)
        ok2 = xfset("xsettings", "/Xft/DPI", int(96 * pct / 100), "int")
        self.toast(L.tr("字体已调整到 %d%%") % pct if ok1 and ok2 else "字体设置写入失败")

    def toggle_contrast(self, on):
        th = "Greybird-dark" if on else "Greybird"
        ok1 = xfset("xsettings", "/Net/ThemeName", th)
        ok2 = xfset("xfwm4", "/general/theme", th)
        self.toast(L.tr("主题：") + th if ok1 and ok2 else "主题写入失败")

    def apply_cursor(self):
        px = int(self.cursor.get_value())
        if xfset("xsettings", "/Gtk/CursorThemeSize", px, "int"):
            self.toast(L.tr("指针大小 %d") % px)
        else:
            self.toast("指针大小写入失败")

    # ---------------- 存储 ----------------
    def page_storage(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.pack_start(self.head("存储", "分区占用、清理与空间分析"), False, False, 0)
        c = self.card("分区")
        for d in self.hw.get("disks", []):
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            row.pack_start(self.kv(d["mount"], L.tr("%s / %s 已用（%s）") % (d["used"], d["size"], d["pct"])),
                           False, False, 0)
            bar = Gtk.ProgressBar()
            try:
                bar.set_fraction(min(1.0, float(d["pct"].rstrip("%")) / 100))
            except Exception:
                pass
            row.pack_start(bar, False, False, 0)
            c.pack_start(row, False, False, 0)
        box.pack_start(c, False, False, 0)

        c2 = self.card("清理")
        c2.pack_start(self.info("会清理：APT 缓存、systemd 日志（保留 32MB）、"
                                "/tmp 中未被进程占用的临时文件（Avery 自己的文件、X11/ICE socket 除外）。"
                                "不会动你的文档、回收站和已装软件。"), False, False, 0)
        c2.pack_start(self.btn("一键清理", self.clean), False, False, 0)
        c2.pack_start(self.btn("清空回收站", self.empty_trash), False, False, 0)
        self.lbl_clean = self.info("")
        c2.pack_start(self.lbl_clean, False, False, 0)
        box.pack_start(c2, False, False, 0)

        c3 = self.card("主目录大文件 / 大目录（Top 10）")
        self.lbl_du = self.info("")
        c3.pack_start(self.lbl_du, False, False, 0)
        c3.pack_start(self.btn("扫描", self.scan_du), False, False, 0)
        box.pack_start(c3, False, False, 0)
        return box

    def clean(self):
        before = sh("df -k / | awk 'NR==2{print $4}'").strip()
        try:
            r = subprocess.run(ROOT + ["clean-storage"], capture_output=True, text=True, timeout=180)
            out = (r.stdout + r.stderr).strip()
            ok = r.returncode == 0
        except Exception as e:
            out, ok = str(e), False
        after = sh("df -k / | awk 'NR==2{print $4}'").strip()
        try:
            freed = max(0, (int(after) - int(before)) // 1024)
        except Exception:
            freed = 0
        self.lbl_clean.set_text((L.tr("释放约 %d MB。") % freed if ok else L.tr("清理未完成。")) + out[-120:])
        self.toast(L.tr("清理完成，释放约 %d MB") % freed if ok else L.tr("清理失败：") + out[:80])

    def empty_trash(self):
        d = Gtk.MessageDialog(transient_for=self, modal=True,
                              message_type=Gtk.MessageType.WARNING,
                              buttons=Gtk.ButtonsType.OK_CANCEL, text=L.tr("清空回收站？"))
        d.format_secondary_text(L.tr("此操作不可撤销。"))
        confirmed = d.run() == Gtk.ResponseType.OK
        d.destroy()
        if not confirmed:
            return
        ok = True
        for sub in ("files", "info"):
            p = os.path.expanduser("~/.local/share/Trash/" + sub)
            for name in glob.glob(p + "/*") + glob.glob(p + "/.[!.]*"):
                try:
                    if os.path.isdir(name) and not os.path.islink(name):
                        import shutil; shutil.rmtree(name)
                    else:
                        os.remove(name)
                except Exception:
                    ok = False
        self.toast("回收站已清空" if ok else "部分文件未能删除，请检查占用")

    def scan_du(self):
        self.lbl_du.set_text(L.tr("扫描中…"))
        def work():
            out = sh("du -h -d1 %s 2>/dev/null | sort -hr | head -11"
                     % shlex.quote(os.path.expanduser("~")), 120)
            GLib.idle_add(self.lbl_du.set_text, out or L.tr("没有读到"))
        threading.Thread(target=work, daemon=True).start()

    # ---------------- 电源和电池 ----------------
    def page_power(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.pack_start(self.head("电源和电池",
                                 "有电池时显示电量与省电；没有电池就只保留屏幕与休眠策略"),
                       False, False, 0)
        if self.has_bat:
            for b in self.hw.get("battery", []):
                c = self.card(L.tr("电池 %s") % b["name"])
                lbl = Gtk.Label(); lbl.set_xalign(0); lbl.get_style_context().add_class("big")
                lbl.set_text("%s%%" % b["capacity"])
                c.pack_start(lbl, False, False, 0)
                bar = Gtk.ProgressBar()
                bar.set_fraction((b["capacity"] or 0) / 100.0)
                c.pack_start(bar, False, False, 0)
                c.pack_start(self.info(L.tr("状态：%s · 型号：%s") % (b["status"], b["model"] or L.tr("未知"))),
                             False, False, 0)
                box.pack_start(c, False, False, 0)
            c2 = self.card("省电与合盖")
            c2.pack_start(self.btn("配置低亮度 / 合盖动作（XFCE 电源管理）",
                                  lambda: L.spawn("xfce4-power-manager-settings")), False, False, 0)
            box.pack_start(c2, False, False, 0)
        else:
            c = self.card("没有检测到电池")
            c.pack_start(self.info(L.tr("本机是 %s，没有电池供电，所以电量、省电模式这类项目不存在——这里不放灰色无效开关。") % (
                                       L.tr("虚拟机") if self.hw.get("type") == "vm" else L.tr("台式机"))),
                         False, False, 0)
            c.pack_start(self.kv("电源状态", "外接供电（AC）"), False, False, 0)
            box.pack_start(c, False, False, 0)

        c3 = self.card("屏幕与休眠")
        c3.pack_start(self.btn("配置关屏 / 休眠 / 自动锁屏（系统真实设置）",
                              lambda: L.spawn("xfce4-power-manager-settings")), False, False, 0)
        c3.pack_start(self.info("这些策略由 xfce4-power-manager 与 light-locker 执行；"
                                "在虚拟机里关闭屏幕不影响宿主机。"), False, False, 0)
        box.pack_start(c3, False, False, 0)
        return box

    # ---------------- 触控板 ----------------
    def page_touchpad(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.pack_start(self.head("触控板", "只在检测到触控板硬件时出现"), False, False, 0)
        c = self.card("设备")
        c.pack_start(self.info(L.tr("检测到：") + "、".join(self.hw.get("touchpad", {}).get("names", []))),
                     False, False, 0)
        c.pack_start(self.switch("轻点即点击", True, self.tp_tap), False, False, 0)
        c.pack_start(self.switch("双指滚动", True, lambda v: self.tp_prop("libinput Scroll Method Enabled",
                                                                         "1 0 0" if v else "0 0 0")),
                     False, False, 0)
        c.pack_start(self.switch("打字时禁用触控板", True, lambda v: self.tp_prop(
            "libinput Disable While Typing Enabled", "1" if v else "0")), False, False, 0)
        self.tp_speed = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, -1, 1, 0.1)
        c.pack_start(self.kv("指针速度", self.tp_speed), False, False, 0)
        c.pack_start(self.btn("应用速度", lambda: self.tp_prop(
            "libinput Accel Speed", "%.1f" % self.tp_speed.get_value())), False, False, 0)
        box.pack_start(c, False, False, 0)
        return box

    def tp_id(self):
        for ln in sh("xinput list 2>/dev/null").splitlines():
            if re.search(r"touchpad|trackpad|synaptics", ln, re.I):
                m = re.search(r"id=(\d+)", ln)
                if m:
                    return m.group(1)
        return ""

    def tp_tap(self, on):
        self.tp_prop("libinput Tapping Enabled", "1" if on else "0")

    def tp_prop(self, prop, val):
        i = self.tp_id()
        if i:
            run(["xinput", "set-prop", i, prop] + val.split())
            self.toast(L.tr("已设置 %s") % prop.split()[-1])

    # ---------------- 生物识别和密码 ----------------
    def page_bio(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.pack_start(self.head("生物识别和密码", "指纹、登录密码与锁屏"), False, False, 0)
        c = self.card("指纹")
        has_fp = bool(sh("lsusb 2>/dev/null | grep -i fingerprint")) or os.path.exists("/dev/fingerprint")
        if has_fp:
            c.pack_start(self.info("检测到指纹设备；可安装 fprintd 后在本页登记指纹。"), False, False, 0)
            c.pack_start(self.btn("安装 fprintd", lambda: self.install_pkg("fprintd")), False, False, 0)
        else:
            c.pack_start(self.info("没有检测到指纹硬件（虚拟机通常也没有），因此不显示指纹登记入口。"),
                         False, False, 0)
        box.pack_start(c, False, False, 0)

        c2 = self.card("登录密码")
        c2.pack_start(self.kv("当前用户", os.environ.get("USER", "avery")), False, False, 0)
        self.pw1 = Gtk.Entry(); self.pw1.set_visibility(False); self.pw1.set_placeholder_text(L.tr("新密码"))
        self.pw2 = Gtk.Entry(); self.pw2.set_visibility(False); self.pw2.set_placeholder_text(L.tr("再输一次"))
        c2.pack_start(self.pw1, False, False, 0)
        c2.pack_start(self.pw2, False, False, 0)
        c2.pack_start(self.btn("修改密码", self.change_pw), False, False, 0)
        c2.pack_start(self.info("密码只通过标准输入交给 chpasswd，不会写进日志或命令行。"),
                      False, False, 0)
        box.pack_start(c2, False, False, 0)

        c3 = self.card("锁屏")
        c3.pack_start(self.btn("配置空闲自动锁屏（light-locker 设置）",
                              lambda: L.spawn("light-locker-settings")), False, False, 0)
        c3.pack_start(self.btn("立即锁屏", lambda: self.do_lock()), False, False, 0)
        c3.pack_start(self.info("会话锁由 light-locker 执行并走 PAM 校验；"
                                "它挡得住 X 会话，不是自绘图片。"), False, False, 0)
        box.pack_start(c3, False, False, 0)
        return box

    def do_lock(self):
        """锁屏回真实结果：没设密码或没有 locker 时不能说"已锁定"。"""
        try:
            r = subprocess.run(["avery-lockscreen"], capture_output=True, text=True, timeout=15)
        except Exception as e:
            self.toast(L.tr("锁屏失败：%s") % e)
            return
        if r.returncode == 0:
            self.toast("已锁定")
        elif r.returncode == 1:
            self.toast("没有可用的锁屏服务；未锁定。请安装 light-locker")
        else:
            self.toast("已请求锁屏，但未检测到锁屏窗口")

    def change_pw(self):
        a, b = self.pw1.get_text(), self.pw2.get_text()
        if len(a) < 6:
            self.toast("密码至少 6 位"); return
        if a != b:
            self.toast("两次输入不一致"); return
        try:
            r = subprocess.run(ROOT + ["set-password"], input=a + "\n" + a + "\n",
                               text=True, capture_output=True, timeout=30)
            out = (r.stdout + r.stderr).strip()
            ok = r.returncode == 0
        except Exception as e:
            out, ok = str(e), False
        self.pw1.set_text(""); self.pw2.set_text("")
        if ok:
            root("pass-set", "on")
            root("set-autologin", "off")
            self.toast("密码已修改；密码状态与自动登录已同步")
        else:
            self.toast(out.strip()[:160] or L.tr("密码未修改"))

    # ---------------- 隐私和安全 ----------------
    def page_privacy(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.pack_start(self.head("隐私和安全", "防火墙、应用隔离、设备权限与审计"), False, False, 0)
        c = self.card("防火墙")
        st = sh("sudo -n ufw status 2>/dev/null | head -3")
        on = ("active" in st) or ("激活" in st)
        c.pack_start(self.switch("启用防火墙（默认拒绝入站）", on, self.toggle_fw), False, False, 0)
        c.pack_start(self.info(L.tr("当前：%s") % (st.replace("\n", " · ") or L.tr("未启用"))), False, False, 0)
        box.pack_start(c, False, False, 0)

        c2 = self.card("应用隔离")
        aa = sh("sudo -n aa-status 2>/dev/null | head -2").replace("\n", " ") or "未启用"
        c2.pack_start(self.kv("AppArmor", aa), False, False, 0)
        c2.pack_start(self.kv("安全更新", "unattended-upgrades " +
                              L.tr("已启用" if sh("systemctl is-enabled unattended-upgrades 2>/dev/null")
                               else "未启用")), False, False, 0)
        box.pack_start(c2, False, False, 0)

        c3 = self.card("设备权限")
        cam = L.tr("有") if self.hw.get("camera") else L.tr("无")
        c3.pack_start(self.kv("摄像头", cam + (L.tr("（检测到 /dev/video*；是否可访问取决于程序权限）")
                                               if self.hw.get("camera") else "")), False, False, 0)
        c3.pack_start(self.kv("麦克风", "已接入 PulseAudio" if sh("pactl list short sources")
                              else "未检测到"), False, False, 0)
        c3.pack_start(self.kv("定位", "未启用（系统不上报位置）"), False, False, 0)
        c3.pack_start(self.kv("遥测", "Avery 自带组件不主动上传使用统计；使用云端 AI 时，对话按请求发送给所配置服务"), False, False, 0)
        box.pack_start(c3, False, False, 0)

        c4p = self.card("应用权限")
        c4p.pack_start(self.info("这里显示已接入 Avery 授权组件的调用记录与自愿授权状态。"
                                 "它不是第三方应用强制沙箱；普通 Linux 软件仍由系统用户权限和 AppArmor 等机制约束。"),
                       False, False, 0)
        perms = sh("avery-permctl list 2>/dev/null")
        c4p.pack_start(self.info(perms or L.tr("暂无应用申请过权限"), mono=True), False, False, 0)
        rowp = Gtk.Box(spacing=8)
        rowp.pack_start(self.btn("打开权限中心", lambda: L.spawn("avery-permctl gui")), False, False, 0)
        rowp.pack_start(self.btn("重置全部授权", lambda: self.reset_perms()), False, False, 0)
        c4p.pack_start(rowp, False, False, 0)
        box.pack_start(c4p, False, False, 0)

        c4 = self.card("审计")
        c4.pack_start(self.info("AI 执行的每条命令、每次文件操作都写入 ~/.local/share/avery/audit.log，"
                                "可在任务管理器里查看。"), False, False, 0)
        c4.pack_start(self.btn("查看审计日志", lambda: L.spawn("mousepad %s" % L.AUDIT)),
                      False, False, 0)
        c4.pack_start(self.btn("查看登录记录", lambda: self.show_text("最近登录记录", sh("last -n 50 2>&1", 10))),
                      False, False, 0)
        box.pack_start(c4, False, False, 0)
        return box

    def reset_perms(self):
        import json as _j
        f = os.path.expanduser("~/.config/avery/permissions.json")
        try:
            with open(f, "w", encoding="utf-8") as fh:
                _j.dump({"apps": {}}, fh)
            self.toast("已重置全部应用授权，下次使用会重新询问")
        except Exception as e:
            self.toast(L.tr("重置失败：%s") % e)

    def toggle_fw(self, on):
        out = root("ufw-on" if on else "ufw-off", timeout=40)
        self.toast(L.tr("防火墙：") + L.tr("已开启" if on else "已关闭") + " · " + out.strip()[:40])

    # ---------------- 用户 ----------------
    def page_user(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.pack_start(self.head("用户", "账户、头像与自动登录"), False, False, 0)
        c = self.card("当前账户")
        me = os.environ.get("USER", "avery")
        c.pack_start(self.kv("用户名", me), False, False, 0)
        c.pack_start(self.kv("主目录", os.path.expanduser("~")), False, False, 0)
        c.pack_start(self.kv("用户组", sh("id -nG %s" % me)), False, False, 0)
        c.pack_start(self.kv("其他账户", sh("awk -F: '$3>=1000 && $3<65534 {print $1}' /etc/passwd")
                             .replace("\n", L.tr("、")) or L.tr("无")), False, False, 0)
        box.pack_start(c, False, False, 0)

        c2 = self.card("头像")
        face = os.path.expanduser("~/.face")
        c2.pack_start(self.info(L.tr("当前头像：%s") % (L.tr("已设置") if os.path.exists(face) else L.tr("默认（A 字标）"))),
                      False, False, 0)
        c2.pack_start(self.btn("从图片设置头像（选择文件）", self.pick_face), False, False, 0)
        box.pack_start(c2, False, False, 0)

        c3 = self.card("登录")
        al = sh("grep -rh '^autologin-user=' /etc/lightdm/lightdm.conf "
                "/etc/lightdm/lightdm.conf.d/ 2>/dev/null | tail -1")
        c3.pack_start(self.switch(L.tr("开机自动登录到 %s") % me, bool(al.strip()), self.set_autologin,
                                  "自动登录会跳过密码输入；共用电脑建议关闭。"), False, False, 0)
        c3.pack_start(self.btn("修改密码…", lambda: self.show_page("bio")), False, False, 0)
        box.pack_start(c3, False, False, 0)
        return box

    def pick_face(self):
        dlg = Gtk.FileChooserDialog(title=L.tr("选择头像图片"), transient_for=self,
                                    action=Gtk.FileChooserAction.OPEN)
        dlg.add_buttons(L.tr("取消"), Gtk.ResponseType.CANCEL, L.tr("选择"), Gtk.ResponseType.OK)
        f = Gtk.FileFilter(); f.set_name(L.tr("图片")); f.add_mime_type("image/*")
        dlg.add_filter(f)
        if dlg.run() == Gtk.ResponseType.OK:
            src = dlg.get_filename()
            dst = os.path.expanduser("~/.face")
            try:
                # 文件名可能含单引号/空格/$()：旧版 sh("cp '%s' '%s'") 会失败甚至注入
                import shutil as _shutil
                _shutil.copyfile(src, dst)
                subprocess.run(["convert", dst, "-resize", "256x256^",
                                "-gravity", "center", "-extent", "256x256", dst],
                               capture_output=True, timeout=20)
                self.toast("头像已更新")
            except Exception as e:
                self.toast(L.tr("设置失败：%s") % e)
        dlg.destroy()

    def set_autologin(self, on):
        me = os.environ.get("USER", "avery")
        out = root("set-autologin", me if on else "off")
        self.toast(out.strip()[:60])

    # ---------------- AI 助手 ----------------
    def page_ai(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.pack_start(self.head("AI 助手", "接入任意 OpenAI 兼容接口；Key 只存在本机，权限 0600"),
                       False, False, 0)
        cfg = L.ai_config()
        c = self.card("接口")
        self.sw_ai = Gtk.Switch(); self.sw_ai.set_active(bool(cfg.get("enabled", True)))
        c.pack_start(self.kv("启用", self.sw_ai), False, False, 0)

        self.e_base = Gtk.Entry(); self.e_base.set_text(cfg.get("base", ""))
        self.e_base.set_editable(True); self.e_base.set_can_focus(True)
        self.e_base.set_placeholder_text(L.tr("https://api.openai.com/v1 或 https://api.deepseek.com/v1"))
        c.pack_start(self.kv("接口地址", self.e_base), False, False, 0)

        keyrow = Gtk.Box(spacing=6)
        self.e_key = Gtk.Entry(); self.e_key.set_text(cfg.get("key", ""))
        self.e_key.set_editable(True); self.e_key.set_can_focus(True)
        self.e_key.set_visibility(False); self.e_key.set_placeholder_text("sk-…")
        keyrow.pack_start(self.e_key, True, True, 0)
        self.btn_show = Gtk.Button(label=L.tr("显示"))
        self.btn_show.connect("clicked", self.toggle_key)
        keyrow.pack_start(self.btn_show, False, False, 0)
        bp = Gtk.Button(label=L.tr("粘贴"))
        bp.connect("clicked", self.paste_key)
        keyrow.pack_start(bp, False, False, 0)
        c.pack_start(self.kv("API Key", keyrow), False, False, 0)

        self.e_org = Gtk.Entry(); self.e_org.set_text(cfg.get("org", ""))
        self.e_org.set_placeholder_text(L.tr("可选：组织 / 项目 ID（org-…）"))
        c.pack_start(self.kv("组织 / 项目", self.e_org), False, False, 0)

        self.e_hdr = Gtk.Entry(); self.e_hdr.set_text(cfg.get("headers", ""))
        self.e_hdr.set_placeholder_text('可选：额外请求头 JSON，如 {"api-key":"…"}')
        c.pack_start(self.kv("额外请求头", self.e_hdr), False, False, 0)

        self.cmb_model = Gtk.ComboBoxText.new_with_entry()
        for m in ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini", "deepseek-chat", "qwen-plus",
                  "glm-4-flash", "moonshot-v1-8k", "llama-3.3-70b-versatile"]:
            self.cmb_model.append_text(m)
        self.cmb_model.get_child().set_text(cfg.get("model", "gpt-4o-mini"))
        c.pack_start(self.kv("模型", self.cmb_model), False, False, 0)

        self.sp_t = Gtk.SpinButton.new_with_range(0, 2, 0.1)
        self.sp_t.set_value(float(cfg.get("temperature", 0.4)))
        c.pack_start(self.kv("温度", self.sp_t), False, False, 0)
        self.sp_n = Gtk.SpinButton.new_with_range(200, 8000, 100)
        self.sp_n.set_value(int(cfg.get("max_tokens", 1200)))
        c.pack_start(self.kv("最大回复长度", self.sp_n), False, False, 0)
        self.sp_to = Gtk.SpinButton.new_with_range(15, 300, 5)
        self.sp_to.set_value(int(cfg.get("timeout", 90)))
        c.pack_start(self.kv("超时（秒）", self.sp_to), False, False, 0)

        row = Gtk.Box(spacing=8)
        row.pack_start(self.btn("保存", self.save_ai), False, False, 0)
        row.pack_start(self.btn("测试连接", self.test_ai), False, False, 0)
        c.pack_start(row, False, False, 0)
        self.lbl_ai = self.info("")
        c.pack_start(self.lbl_ai, False, False, 0)
        box.pack_start(c, False, False, 0)

        c3 = self.card("工作方式")
        self.cmb_perm = Gtk.ComboBoxText()
        for k, v in (("ask", "严格：每步都要我确认"),
                     ("smart", "智能：只确认有风险的动作（推荐）"),
                     ("auto", "自动：全部自动执行，仅拦高危命令")):
            self.cmb_perm.append(k, L.tr(v))
        cur = str(cfg.get("permission", "smart"))
        self.cmb_perm.set_active_id(cur if cur in ("ask", "smart", "auto") else "smart")
        c3.pack_start(self.kv("确认策略", self.cmb_perm), False, False, 0)
        self.sw_stream = self.switch("流式输出（边生成边显示）", bool(cfg.get("stream", True)),
                                     lambda v: None)
        c3.pack_start(self.sw_stream, False, False, 0)
        self.sp_rounds = Gtk.SpinButton.new_with_range(2, 30, 1)
        self.sp_rounds.set_value(int(cfg.get("max_rounds", 10)))
        c3.pack_start(self.kv("最多连续工具轮数", self.sp_rounds), False, False, 0)
        c3.pack_start(self.info("AI 会自己拆步骤：查硬件 → 开应用 → 点界面 → 汇总结果，"
                                "最多连续执行这么多轮，防止绕圈。"), False, False, 0)
        box.pack_start(c3, False, False, 0)

        c2 = self.card("能力开关")
        self.sw_shell = self.switch("允许 AI 执行终端命令（默认关闭）", bool(cfg.get("allow_shell", False)),
                                    lambda v: None)
        self.sw_web = self.switch("允许联网搜索", bool(cfg.get("web_default")), lambda v: None)
        self.sw_browser = self.switch("允许接管浏览器", bool(cfg.get("allow_browser", True)),
                                      lambda v: None)
        self.sw_mouse = self.switch("允许模拟鼠标点击 / 按键", bool(cfg.get("allow_mouse", True)),
                                    lambda v: None)
        self.sw_typing = self.switch("允许 AI 自动输入文字",
                                    bool(cfg.get("allow_typing", True)), lambda v: None)
        self.sw_auto = self.switch("自动执行命令（不再逐条弹确认）",
                                   bool(cfg.get("auto_approve", False)), lambda v: None)
        for w in (self.sw_shell, self.sw_web, self.sw_browser, self.sw_mouse,
                  self.sw_typing, self.sw_auto):
            c2.pack_start(w, False, False, 0)
        c2.pack_start(self.info("AI 能调用的底层能力：系统信息、设备清单、工作区切换、"
                                "窗口控制（聚焦/最小化/关闭）、打开应用、文件整理、命令执行（带确认）。"),
                      False, False, 0)
        box.pack_start(c2, False, False, 0)
        self.e_key.connect("focus-in-event", lambda *a: (self.lbl_ai.set_text(
            "直接输入或点「粘贴」；Key 保存在 ~/.config/avery/ai.json（仅本人可读）"), False)[1])
        return box

    def toggle_key(self, *a):
        vis = not self.e_key.get_visibility()
        self.e_key.set_visibility(vis)
        self.btn_show.set_label(L.tr("隐藏") if vis else L.tr("显示"))

    def paste_key(self, *a):
        try:
            cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            txt = (cb.wait_for_text() or "").strip()
            if txt:
                self.e_key.set_text(txt)
                self.lbl_ai.set_text(L.tr("已粘贴 %d 个字符") % len(txt))
            else:
                self.lbl_ai.set_text(L.tr("剪贴板是空的"))
        except Exception as e:
            self.lbl_ai.set_text(L.tr("粘贴失败：%s") % e)

    def collect_ai(self):
        return {"enabled": self.sw_ai.get_active(),
                "base": self.e_base.get_text().strip(),
                "key": self.e_key.get_text().strip(),
                "org": self.e_org.get_text().strip(),
                "headers": self.e_hdr.get_text().strip(),
                "model": self.cmb_model.get_child().get_text().strip(),
                "temperature": round(self.sp_t.get_value(), 2),
                "max_tokens": int(self.sp_n.get_value()),
                "timeout": int(self.sp_to.get_value()),
                "allow_shell": bool(sh("true") and self._sw(self.sw_shell)),
                "allow_browser": bool(self._sw(self.sw_browser)),
                "allow_mouse": bool(self._sw(self.sw_mouse)),
                "auto_approve": bool(self._sw(self.sw_auto)),
                "web_default": bool(self._sw(self.sw_web)),
                "allow_typing": bool(self._sw(self.sw_typing)),
                "permission": self.cmb_perm.get_active_id() or "smart",
                "stream": bool(self._sw(self.sw_stream)),
                "max_rounds": int(self.sp_rounds.get_value())}

    def _sw(self, wrap):
        if isinstance(wrap, Gtk.Switch):
            return wrap.get_active()
        for c in wrap.get_children():
            if isinstance(c, Gtk.Switch):
                return c.get_active()
            if isinstance(c, Gtk.Box):
                r = self._sw(c)
                if r is not None:
                    return r
        return False

    def save_ai(self):
        cfg = self.collect_ai()
        if cfg["key"] and not cfg["base"]:
            self.lbl_ai.set_text(L.tr("请填写接口地址，例如 https://api.openai.com/v1"))
            return
        L.save_json("ai.json", cfg, secret=True)
        self.lbl_ai.set_text(L.tr("已保存（%s · %s）") % (cfg["model"], cfg["base"][:40]))
        self._restart_dock()

    def test_ai(self):
        cfg = self.collect_ai()
        if not cfg["key"]:
            self.lbl_ai.set_text(L.tr("先填 API Key 再测试"))
            return
        self.lbl_ai.set_text(L.tr("测试中…"))
        t0 = time.time()

        def work():
            try:
                body = {"model": cfg["model"],
                        "messages": [{"role": "user", "content": L.tr("只回复两个字：正常")}],
                        "max_tokens": 8}
                hdrs = {"Authorization": "Bearer " + cfg["key"],
                        "Content-Type": "application/json"}
                if cfg.get("org"):
                    hdrs["OpenAI-Organization"] = cfg["org"]
                if cfg.get("headers"):
                    try:
                        hdrs.update(json.loads(cfg["headers"]))
                    except Exception:
                        pass
                req = urllib.request.Request(cfg["base"].rstrip("/") + "/chat/completions",
                                             data=json.dumps(body).encode(), headers=hdrs)
                raw, relax = L.open_url(req, timeout=int(cfg["timeout"]))
                data = json.loads(raw.decode())
                ans = data["choices"][0]["message"].get("content", "")
                usage = data.get("usage", {})
                GLib.idle_add(self.lbl_ai.set_text,
                              L.tr("✅ 连接成功 · %.1f 秒 · 模型回复「%s」· 用量 %s%s")
                              % (time.time() - t0, ans.strip()[:40], usage.get("total_tokens", "?"),
                                 L.tr("（跳过证书校验）") if relax else ""))
            except urllib.error.HTTPError as e:
                try:
                    d = e.read().decode()[:200]
                except Exception:
                    d = ""
                GLib.idle_add(self.lbl_ai.set_text, "❌ HTTP %s %s\n%s" % (e.code, e.reason, d))
            except Exception as e:
                GLib.idle_add(self.lbl_ai.set_text, L.tr("❌ 失败：%s") % str(e)[:160])
        threading.Thread(target=work, daemon=True).start()


def main():
    page = None
    for i, a in enumerate(sys.argv):
        if a == "--page" and i + 1 < len(sys.argv):
            page = sys.argv[i + 1]
    Win(page=page)
    Gtk.main()


if __name__ == "__main__":
    main()
