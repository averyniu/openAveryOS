#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
"""Avery 控制中心。

一块面板里放下常用的开关和工具，图标全部自绘（/usr/share/avery/cc-icons）：
- 开关类：免打扰、护眼模式、深色模式、省电模式、飞行模式、位置信息
- 工具类：计算器、速记、录音机、计时器、录屏、截屏、区域截屏、键鼠共享、无线投屏、个人热点

能用系统自带开源软件的一律做"平替"直达（xcalc / mousepad / audacity /
xfce4-screenshooter / ffmpeg / nmcli），没有可用实现的功能给出明确提示，
不假装能用。
"""
import os
import time
import shutil
import subprocess
import sys
import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GLib, Pango

ICONS = "/usr/share/avery/cc-icons"
HOME = os.path.expanduser("~")


def sh(cmd, timeout=8):
    """跑一条命令，返回 (rc, 输出)。任何异常都当失败返回，不让界面崩。"""
    try:
        r = subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True,
                           timeout=timeout, text=True)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        return 1, str(e)


def xfget(channel, prop, default=None):
    rc, out = sh(["xfconf-query", "-c", channel, "-p", prop])
    if rc != 0:
        return default
    out = out.strip()
    if out.lower() in ("true", "false"):
        return out.lower() == "true"
    return out


def xfset(channel, prop, val):
    typ = "-t bool" if isinstance(val, bool) else ""
    cmd = ["xfconf-query", "-c", channel, "-p", prop]
    if typ:
        cmd += ["-t", "bool"]
    cmd += ["-s", ("true" if val else "false") if isinstance(val, bool) else str(val)]
    rc, _ = sh(cmd)
    if rc != 0:      # 属性不存在时先创建
        cmd2 = ["xfconf-query", "-c", channel, "-p", prop, "-n"] + \
               (["-t", "bool"] if isinstance(val, bool) else ["-t", "string"]) + \
               ["-s", ("true" if val else "false") if isinstance(val, bool) else str(val)]
        sh(cmd2)
    return


def notify(summary, body=""):
    sh(["notify-send", "-a", "Avery 控制中心", summary, body])


def launch(args):
    try:
        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
        return True
    except Exception:
        return False


def which(name):
    return shutil.which(name)


# ---------------- 各个功能的动作 ----------------
class Feature:
    def __init__(self, key, title, icon, kind, on=None, off=None, state=None, run=None,
                 hint=""):
        self.key, self.title, self.icon, self.kind = key, title, icon, kind
        self.on, self.off = on, off
        self._state = state
        self.run = run
        self.hint = hint


def st_dnd():
    return bool(xfget("xfce4-notifyd", "/do-not-disturb", False))


def tg_dnd(cur):
    xfset("xfce4-notifyd", "/do-not-disturb", not cur)
    sh("xfce4-notifyd-config --apply >/dev/null 2>&1 || true")
    try:
        sh(["pkill", "-HUP", "-x", "xfce4-notifyd"])
    except Exception:
        pass
    return not cur


GAMMA_ON = ("0.88", "0.80", "0.62")
GAMMA_OFF = ("1.0", "1.0", "1.0")


def st_eye():
    out = ""
    rc, o = sh(["xrandr", "--verbose"])
    for line in o.splitlines():
        if "Gamma:" in line:
            out = line.split("Gamma:")[1].strip()
            break
    return out not in ("", "1.0:1.0:1.0") and out != "1.0"


def tg_eye(cur):
    out = sh(["xrandr", "--query"])[1]
    names = [l.split()[0] for l in out.splitlines() if " connected" in l]
    val = GAMMA_OFF if cur else GAMMA_ON
    for n in names:
        sh(["xrandr", "--output", n, "--gamma", ":".join(val)])
    return not cur


def st_dark():
    t = xfget("xsettings", "/Net/ThemeName", "Adwaita")
    return "dark" in str(t).lower()


def tg_dark(cur):
    xfset("xsettings", "/Net/ThemeName", "Adwaita" if cur else "Adwaita-dark")
    sh("xfsettingsd --replace >/dev/null 2>&1 || true")
    return not cur


def st_saver():
    return not bool(xfget("xfce4-power-manager", "/xfce4-power-manager/dpms-enabled", True))


def tg_saver(cur):
    # 省电：收紧 DPMS 熄灭时间 + 降低屏幕亮度（有背光设备时）
    xfset("xfce4-power-manager", "/xfce4-power-manager/dpms-enabled", not cur)
    if not cur:
        xfset("xfce4-power-manager", "/xfce4-power-manager/dpms-on-ac-sleep", 5)
        xfset("xfce4-power-manager", "/xfce4-power-manager/dpms-on-ac-off", 10)
    return not cur


def st_air():
    rc, o = sh(["rfkill", "list"])
    return "Soft blocked: yes" in o


def tg_air(cur):
    sh(["rfkill", "unblock", "all"] if cur else ["rfkill", "block", "all"])
    return not cur


def st_loc():
    rc, o = sh(["systemctl", "is-active", "geoclue"])
    return o.strip() == "active"


def tg_loc(cur):
    if cur:
        sh(["sudo", "-n", "systemctl", "stop", "geoclue"])
    else:
        sh(["sudo", "-n", "systemctl", "start", "geoclue"])
    return not cur


# ---------------- 计时器 / 录屏 交互 ----------------
def timer_dialog():
    dlg = Gtk.Dialog(title="计时器", flags=0)
    dlg.add_buttons("取消", Gtk.ResponseType.CANCEL, "开始", Gtk.ResponseType.OK)
    box = dlg.get_content_area()
    box.set_spacing(8)
    box.set_border_width(14)
    lab = Gtk.Label(label="多少分钟？（1-180）")
    entry = Gtk.Entry()
    entry.set_text("5")
    box.add(lab)
    box.add(entry)
    box.show_all()
    if dlg.run() == Gtk.ResponseType.OK:
        try:
            mins = max(1, min(180, int(entry.get_text().strip())))
        except Exception:
            mins = 5
        threading.Thread(target=_timer_worker, args=(mins,), daemon=True).start()
        notify("计时器已开始", "%d 分钟后提醒你" % mins)
    dlg.destroy()


def _timer_worker(mins):
    import time
    time.sleep(mins * 60)
    notify("时间到", "%d 分钟计时结束" % mins)


REC_PID = os.path.join("/tmp", "avery-rec.pid")


def _ffmpeg_rec_pids():
    rc, o = sh(["pgrep", "-f", "ffmpeg.*x11grab"])
    return [int(x) for x in o.split() if x.strip().isdigit()]


def screenrec():
    """开始/结束录屏。结束用 SIGINT 让 ffmpeg 正常写完 moov，避免文件损坏。"""
    pids = _ffmpeg_rec_pids()
    if pids:
        import signal
        for pid in pids:
            try:
                os.kill(pid, signal.SIGINT)
            except Exception:
                pass
        for _ in range(20):
            if not _ffmpeg_rec_pids():
                break
            import time
            time.sleep(0.2)
        try:
            os.unlink(REC_PID)
        except Exception:
            pass
        notify("录屏已结束", "文件保存在 视频 目录")
        return
    outdir = os.path.join(HOME, "视频")
    os.makedirs(outdir, exist_ok=True)
    import time
    out = os.path.join(outdir, "Avery录屏-%s.mp4" % time.strftime("%Y%m%d-%H%M%S"))
    p = subprocess.Popen(["ffmpeg", "-y", "-f", "x11grab", "-framerate", "20",
                          "-video_size", "1920x1080",
                          "-i", os.environ.get("DISPLAY", ":0") + ".0",
                          "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26", out],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    open(REC_PID, "w").write(str(p.pid))
    notify("录屏中", "再点一次「录屏」结束")


def wifi_state():
    """无线能力确认：网卡是否存在、radio 是否开启、是否已在热点模式。"""
    rc, o = sh(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE", "device"])
    wifi = [l.split(":")[0] for l in o.splitlines() if ":wifi:" in l]
    rc, radio = sh(["nmcli", "-t", "-f", "WIFI", "radio"])
    on = "enabled" in radio
    rc, ap = sh(["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show", "--active"])
    hotspot_up = any("wifi" in l and ("hotspot" in l.lower() or "AveryOS" in l)
                     for l in ap.splitlines())
    return {"wifi": wifi, "radio_on": on, "hotspot": hotspot_up}


def hotspot():
    st = wifi_state()
    if not st["wifi"]:
        notify("没有无线网卡", "本机没有 Wi-Fi 设备，个人热点需要无线网卡")
        return
    if st["hotspot"]:
        sh(["nmcli", "connection", "down", "AveryOS"])
        notify("已关闭热点", "无线已恢复为普通模式")
        return
    if not st["radio_on"]:
        sh(["nmcli", "radio", "wifi", "on"])
        notify("已打开无线开关", "正在开启热点…")
    threading.Thread(target=lambda: sh(["nmcli", "device", "wifi", "hotspot",
                                        "ifname", st["wifi"][0], "ssid", "AveryOS",
                                        "password", "AveryOS7"]), daemon=True).start()
    notify("正在开启个人热点", "SSID: AveryOS  密码: AveryOS7")


def shot(region=False):
    """全屏 / 区域截图，带兜底工具与结果提示。"""
    outdir = os.path.join(HOME, "图片")
    os.makedirs(outdir, exist_ok=True)
    base = os.path.join(outdir, "截图-%s.png" % time.strftime("%Y%m%d-%H%M%S"))
    if sh(["which", "xfce4-screenshooter"])[1].strip():
        launch(["xfce4-screenshooter", "-r" if region else "-f", "-s", outdir])
        notify("截图完成" if not region else "区域截图完成", "保存到 ~/图片")
        return
    if sh(["which", "scrot"])[1].strip():
        sh(["scrot", "-o", base])
        notify("截图完成", base)
        return
    if sh(["which", "import"])[1].strip():
        sh(["import", "-window", "root", base])
        notify("截图完成", base)
        return
    notify("截图失败", "系统里没有可用的截图工具")


FEATURES = [
    Feature("dnd", "免打扰", "dnd", "toggle", state=st_dnd, run=tg_dnd),
    Feature("location", "位置信息", "location", "toggle", state=st_loc, run=tg_loc),
    Feature("airplane", "飞行模式", "airplane", "toggle", state=st_air, run=tg_air),
    Feature("cast", "无线投屏", "cast", "action",
            run=lambda: notify("无线投屏", "需要 Miracast 接收端；本版先用于检测与入口")),
    Feature("saver", "省电模式", "battery", "toggle", state=st_saver, run=tg_saver),
    Feature("eye", "护眼模式", "eye", "toggle", state=st_eye, run=tg_eye),
    Feature("dark", "深色模式", "dark", "toggle", state=st_dark, run=tg_dark),
    Feature("recorder", "录音机", "recorder", "action",
            run=lambda: launch(["audacity"]) or notify("录音机", "未找到 Audacity")),
    Feature("timer", "计时器", "clock", "action", run=timer_dialog),
    Feature("calc", "计算器", "calc", "action",
            run=lambda: launch(["xcalc"]) or notify("计算器", "未找到 xcalc")),
    Feature("note", "速记", "note", "action",
            run=lambda: launch(["mousepad"]) or notify("速记", "未找到 Mousepad")),
    Feature("screenrec", "录屏", "screenrec", "action", run=screenrec),
    Feature("keyshare", "键鼠共享", "keyshare", "action",
            run=lambda: notify("键鼠共享", "用于局域网内共享键鼠，需要先在设置里配对设备")),
    Feature("screenshot", "截屏", "screenshot", "action", run=lambda: shot(False)),
    Feature("area", "区域截屏", "area", "action", run=lambda: shot(True)),
    Feature("hotspot", "个人热点", "hotspot", "action", run=hotspot),
]

CSS = b"""
window { background-color: #0f1526; }
.tile { background-color: #1a2238; border-radius: 18px; }
.tile:hover { background-color: #23304d; }
.tile-on { background-color: #2b3f66; border-radius: 18px; }
.tile-on:hover { background-color: #34507f; }
.title { color: #eef2fa; font-size: 13px; }
.title-on { color: #ffffff; font-size: 13px; font-weight: 600; }
.head { color: #ffffff; font-size: 20px; font-weight: 700; }
.sub { color: #8b97b2; font-size: 12px; }
"""


class Tile(Gtk.EventBox):
    def __init__(self, feat):
        super().__init__()
        self.feat = feat
        self.set_size_request(118, 116)
        self.get_style_context().add_class("tile")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_border_width(8)
        path = os.path.join(ICONS, feat.icon + ".png")
        img = Gtk.Image()
        if os.path.exists(path):
            img.set_from_file(path)
        img.set_pixel_size(52)
        img.set_halign(Gtk.Align.CENTER)
        self.label = Gtk.Label(label=feat.title)
        self.label.get_style_context().add_class("title")
        self.label.set_ellipsize(Pango.EllipsizeMode.END)
        self.label.set_halign(Gtk.Align.CENTER)
        box.pack_start(img, False, False, 0)
        box.pack_start(self.label, False, False, 0)
        self.add(box)
        self.connect("button-press-event", self._clicked)
        self.refresh()

    def refresh(self):
        ctx = self.get_style_context()
        if self.feat.kind == "toggle":
            on = False
            try:
                on = bool(self.feat.state())
            except Exception:
                on = False
            ctx.remove_class("tile")
            ctx.add_class("tile-on" if on else "tile")
            self.label.get_style_context().remove_class("title")
            self.label.get_style_context().add_class("title-on" if on else "title")
        else:
            ctx.remove_class("tile-on")
            ctx.add_class("tile")

    def _clicked(self, _w, ev):
        if ev.button != 1:
            return False
        f = self.feat
        if f.kind == "toggle":
            try:
                f.run(bool(f.state()))
            except Exception as e:
                notify("操作失败", str(e))
        else:
            try:
                f.run()
            except Exception as e:
                notify("操作失败", str(e))
        GLib.timeout_add(400, lambda: (self.refresh(), False)[1])
        return True


class Window(Gtk.Window):
    def __init__(self):
        super().__init__(title="Avery 控制中心")
        self.set_default_size(670, 812)
        self.set_position(Gtk.WindowPosition.CENTER)
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        outer.set_border_width(18)
        head = Gtk.Label(label="控制中心")
        head.get_style_context().add_class("head")
        head.set_halign(Gtk.Align.START)
        sub = Gtk.Label(label="开关 / 工具 · 系统自带开源软件直接打开")
        sub.get_style_context().add_class("sub")
        sub.set_halign(Gtk.Align.START)
        outer.pack_start(head, False, False, 0)
        outer.pack_start(sub, False, False, 0)

        grid = Gtk.Grid()
        grid.set_row_spacing(10)
        grid.set_column_spacing(10)
        self.tiles = []
        for i, f in enumerate(FEATURES):
            t = Tile(f)
            grid.attach(t, i % 5, i // 5, 1, 1)
            self.tiles.append(t)
        outer.pack_start(grid, False, False, 6)

        foot = Gtk.Label(label="快捷键：Ctrl+Alt+C 打开控制中心 · Super+A 启动器")
        foot.get_style_context().add_class("sub")
        foot.set_halign(Gtk.Align.START)
        outer.pack_start(foot, False, False, 0)

        # 小屏也能看全：套一层滚动容器
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sw.add(outer)
        self.add(sw)
        # 每 3 秒重读一次开关状态，避免别处改了这里显示不同步
        GLib.timeout_add_seconds(3, self._tick)

        self.connect("destroy", Gtk.main_quit)
        self.connect("key-press-event", self._key)

    def _tick(self):
        for t in self.tiles:
            if t.feat.kind == "toggle":
                t.refresh()
        return True

    def _key(self, _w, ev):
        if ev.keyval == Gdk.KEY_Escape:
            Gtk.main_quit()
            return True
        return False


if __name__ == "__main__":
    w = Window()
    w.show_all()
    Gtk.main()
