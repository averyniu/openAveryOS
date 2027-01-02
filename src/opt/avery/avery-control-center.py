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
import sys
import re
import json
import time
import shutil
import subprocess
import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GLib, Pango

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import averylib as L  # noqa: E402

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
    sh(["notify-send", "-a", L.tr("Avery 控制中心"), summary, body])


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
    orig = bool(xfget("xfce4-notifyd", "/do-not-disturb", False))
    xfset("xfce4-notifyd", "/do-not-disturb", not cur)
    try:
        sh(["pkill", "-HUP", "-x", "xfce4-notifyd"])
    except Exception:
        pass
    now = st_dnd()
    if now == orig:                     # 没变化：多半是 xfconfd 不可用
        return orig
    return now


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
    if not names:                       # 没有可用输出（无头/远程桌面）：不要假装打开了
        return cur
    val = GAMMA_OFF if cur else GAMMA_ON
    for n in names:
        sh(["xrandr", "--output", n, "--gamma", ":".join(val)])
    return st_eye()


def st_dark():
    t = xfget("xsettings", "/Net/ThemeName", "Adwaita")
    return "dark" in str(t).lower()


def tg_dark(cur):
    xfset("xsettings", "/Net/ThemeName", "Greybird" if cur else "Adwaita-dark")
    # xfconf 会实时通知；前台 xfsettingsd --replace 会常驻并卡住控制中心。
    return st_dark()


def st_saver():
    return bool(xfget("xfce4-power-manager", "/xfce4-power-manager/dpms-enabled", True))


def tg_saver(cur):
    # 省电：收紧 DPMS 熄灭时间；关闭时恢复成常见的 10/15 分钟，不留半截状态
    xfset("xfce4-power-manager", "/xfce4-power-manager/dpms-enabled", not cur)
    if not cur:
        xfset("xfce4-power-manager", "/xfce4-power-manager/dpms-on-ac-sleep", 5)
        xfset("xfce4-power-manager", "/xfce4-power-manager/dpms-on-ac-off", 10)
    else:
        xfset("xfce4-power-manager", "/xfce4-power-manager/dpms-on-ac-sleep", 10)
        xfset("xfce4-power-manager", "/xfce4-power-manager/dpms-on-ac-off", 15)
    return st_saver()


def st_air():
    rc, o = sh(["rfkill", "list"])
    return "Soft blocked: yes" in o


def tg_air(cur):
    rc, out = sh(["rfkill", "unblock", "all"] if cur else ["rfkill", "block", "all"])
    if rc != 0 and "Permission denied" in out:      # 普通用户没有权限时要如实说
        return cur
    return st_air()


def st_loc():
    rc, o = sh(["systemctl", "is-active", "geoclue"])
    return o.strip() == "active"


def tg_loc(cur):
    if cur:
        sh(["sudo", "-n", "systemctl", "stop", "geoclue"])
    else:
        sh(["sudo", "-n", "systemctl", "start", "geoclue"])
    return st_loc()


# ---------------- 计时器 / 录屏 交互 ----------------
def timer_dialog():
    dlg = Gtk.Dialog(title=L.tr("计时器"), flags=0)
    dlg.add_buttons(L.tr("取消"), Gtk.ResponseType.CANCEL, L.tr("开始"), Gtk.ResponseType.OK)
    box = dlg.get_content_area()
    box.set_spacing(8)
    box.set_border_width(14)
    lab = Gtk.Label(label=L.tr("多少分钟？（1-180）"))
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
        notify(L.tr("计时器已开始"), L.tr("%d 分钟后提醒你") % mins)
    dlg.destroy()


def _timer_worker(mins):
    import time
    time.sleep(mins * 60)
    notify(L.tr("时间到"), L.tr("%d 分钟计时结束") % mins)


_REC_DIR = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
REC_PID = os.path.join(_REC_DIR, "avery-rec.pid" if _REC_DIR != "/tmp" else "avery-rec-%d.pid" % os.getuid())
REC_LOCK = REC_PID + ".lock"


def _display_target():
    """x11grab 要的是 display.screen（如 :0.0）。DISPLAY 已经是 :0.0 时不能再拼一遍。"""
    d = os.environ.get("DISPLAY", ":0")
    tail = d.split(":")[-1]
    return d if "." in tail else d + ".0"


def _screen_size():
    """真实分辨率。旧版写死 1920x1080，分辨率不符时 ffmpeg 直接退出，
    表现就是"点录屏没反应"（v106 修）"""
    try:
        out = subprocess.run(["xdpyinfo"], capture_output=True, text=True, timeout=5).stdout
        m = re.search(r"dimensions:\s+(\d+)x(\d+)", out)
        if m:
            return "%sx%s" % (m.group(1), m.group(2))
    except Exception:
        pass
    return "1920x1080"


def _rec_pid():
    """只认自己写下的 pid，并核对它还是 x11grab 的 ffmpeg。
    旧版 pgrep -f "ffmpeg.*x11grab" 会把别人的录屏一起 SIGINT（v106 修）"""
    try:
        pid = int(open(REC_PID).read().strip())
    except Exception:
        return 0
    try:
        with open("/proc/%d/cmdline" % pid, "rb") as f:
            cmd = f.read().decode("utf-8", "replace")
    except Exception:
        return 0
    return pid if "x11grab" in cmd and "Avery录屏-" in cmd else 0


def _screenrec_unlocked():
    """开始/结束录屏。结束用 SIGINT 让 ffmpeg 正常写完 moov，避免文件损坏。"""
    pid = _rec_pid()
    if pid:
        import signal
        try:
            os.kill(pid, signal.SIGINT)
        except Exception:
            pass
        for _ in range(30):
            if not _rec_pid():
                break
            time.sleep(0.2)
        try:
            os.unlink(REC_PID)
        except Exception:
            pass
        notify(L.tr("录屏已结束"), L.tr("文件保存在 视频 目录"))
        return
    outdir = os.path.join(HOME, "视频")
    os.makedirs(outdir, exist_ok=True)
    out = os.path.join(outdir, "Avery录屏-%s.mp4" % time.strftime("%Y%m%d-%H%M%S"))
    logpath = out + ".log"
    logf = open(logpath, "wb")
    p = subprocess.Popen(["ffmpeg", "-y", "-f", "x11grab", "-framerate", "20",
                          "-video_size", _screen_size(),
                          "-i", _display_target(),
                          "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
                          "-pix_fmt", "yuv420p", out],
                         stdout=subprocess.DEVNULL, stderr=logf)
    logf.close()                 # 父进程不保留录像日志 FD
    time.sleep(1.5)
    if p.poll() is not None:
        # 起不来要说清楚原因，不能让按钮点了没动静
        try:
            lines = open(logpath, encoding="utf-8", errors="replace").read().strip().splitlines()
            err = lines[-1] if lines else ""
        except Exception:
            err = ""
        notify(L.tr("录屏没起来"), (err[:120] or L.tr("ffmpeg 启动失败，检查 x11grab / 分辨率")))
        return
    open(REC_PID, "w").write(str(p.pid))
    notify(L.tr("录屏中"), L.tr("再点一次「录屏」结束（文件在 视频 目录）"))


def screenrec():
    """控制中心与快捷菜单共用同一把锁，避免同时点到而启动两份 ffmpeg。"""
    import fcntl
    os.makedirs(_REC_DIR, exist_ok=True)
    with open(REC_LOCK, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _screenrec_unlocked()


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


def _hotspot_conf():
    """热点名/密码不再写死。写死 SSID=AveryOS、密码=AveryOS7 既弱口令，
    两台机器还会互相顶掉同名连接（v106 修）"""
    path = os.path.join(HOME, ".config", "avery", "hotspot.json")
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        if d.get("ssid") and d.get("password"):
            return d
    except Exception:
        pass
    import random, string
    alph = string.ascii_letters + string.digits
    d = {"ssid": "AveryOS-" + "".join(random.choice(string.ascii_uppercase + string.digits) for _ in range(4)),
         "password": "".join(random.choice(alph) for _ in range(10))}
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.chmod(path, 0o600)
    except Exception:
        pass
    return d


def _hotspot_conn():
    """当前活动热点连接名。旧版固定 down "AveryOS"，而 nmcli 建的连接通常叫 Hotspot，
    结果"关热点"永远关不掉（v106 修）"""
    rc, o = sh(["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show", "--active"])
    for line in o.splitlines():
        if line.strip().endswith(":wifi"):
            nm = line.strip()[: -len(":wifi")]
            if "hotspot" in nm.lower() or nm.startswith("AveryOS"):
                return nm
    return ""


def hotspot():
    st = wifi_state()
    if not st["wifi"]:
        notify(L.tr("没有无线网卡"), L.tr("本机没有 Wi-Fi 设备，个人热点需要无线网卡"))
        return
    conn = _hotspot_conn() or (st["hotspot"] and "AveryOS")
    if conn:
        sh(["nmcli", "connection", "down", conn])
        left = _hotspot_conn()
        if left:
            notify(L.tr("热点没关掉"), L.tr("连接 %s 仍在运行，可到设置里手动断开") % left)
        else:
            notify(L.tr("已关闭热点"), L.tr("无线已恢复为普通模式"))
        return
    if not st["radio_on"]:
        sh(["nmcli", "radio", "wifi", "on"])
    conf = _hotspot_conf()

    def _up():
        sh(["nmcli", "connection", "delete", conf["ssid"]])
        r = sh(["nmcli", "device", "wifi", "hotspot", "ifname", st["wifi"][0],
                "ssid", conf["ssid"], "password", conf["password"]])
        if _hotspot_conn():
            notify(L.tr("热点已开启"), L.tr("SSID: %s\n密码: %s") % (conf["ssid"], conf["password"]))
        else:
            notify(L.tr("热点没起来"), (r[1] or "").strip()[:120] or L.tr("nmcli 启动失败"))

    notify(L.tr("正在开启个人热点"), L.tr("SSID: %s") % conf["ssid"])
    threading.Thread(target=_up, daemon=True).start()


def shot(region=False):
    """全屏 / 区域截图：以"文件是否真的出现"为成功标准。"""
    outdir = os.path.join(HOME, "图片")
    try:
        os.makedirs(outdir, exist_ok=True)
    except Exception as e:
        notify(L.tr("截图失败"), L.tr("无法创建图片目录：%s") % e)
        return
    stamp = time.strftime("%Y%m%d-%H%M%S")
    base = os.path.join(outdir, "截图-%s.png" % stamp)
    if which("import") and not region:
        argv = ["import", "-window", "root", base]
    elif which("scrot") and not region:
        argv = ["scrot", base]
    elif which("maim"):
        argv = ["maim", "-s", base] if region else ["maim", base]
    elif which("xfce4-screenshooter"):
        argv = ["xfce4-screenshooter", "-r" if region else "-f", "-s", outdir]
    else:
        notify(L.tr("截图失败"), L.tr("系统里没有可用的截图工具（import / scrot / maim / xfce4-screenshooter）"))
        return
    try:
        before = set(os.listdir(outdir))
    except Exception:
        before = set()
    if not launch(argv):
        notify(L.tr("截图失败"), L.tr("截图工具启动失败：%s") % argv[0])
        return

    def _check(tries=0):
        try:
            now = set(os.listdir(outdir))
        except Exception:
            now = set()
        # 不依赖具体文件名：xfce4-screenshooter 自己起名（Screenshot…），按“新出现图片”判定
        new = [f for f in (now - before) if f.lower().endswith((".png", ".jpg", ".jpeg"))]
        hit = os.path.exists(base) or bool(new)
        if hit:
            notify(L.tr("区域截图完成") if region else L.tr("截图完成"), L.tr("保存到 ~/图片"))
            return False
        if tries >= 8:                  # 8 秒还没有：区域截图被取消，或工具失败
            notify(L.tr("没有生成截图"), L.tr("如果是区域截图，可能是取消了选择；否则请检查截图工具"))
            return False
        GLib.timeout_add_seconds(1, _check, tries + 1)
        return False
    GLib.timeout_add_seconds(1, _check, 0)


FEATURES = [
    Feature("dnd", "免打扰", "dnd", "toggle", state=st_dnd, run=tg_dnd),
    Feature("location", "位置信息", "location", "toggle", state=st_loc, run=tg_loc),
    Feature("airplane", "飞行模式", "airplane", "toggle", state=st_air, run=tg_air),
    Feature("cast", "无线投屏", "cast", "action",
            run=lambda: notify(L.tr("无线投屏：本版未实现"),
                               L.tr("只做了入口检测。要做需要 Miracast/Chromecast 接收端与网络发现，已在待办里，暂不承诺可用。"))),
    Feature("saver", "省电模式", "battery", "toggle", state=st_saver, run=tg_saver),
    Feature("eye", "护眼模式", "eye", "toggle", state=st_eye, run=tg_eye),
    Feature("dark", "深色模式", "dark", "toggle", state=st_dark, run=tg_dark),
    Feature("recorder", "录音机", "recorder", "action",
            run=lambda: launch(["audacity"]) or notify(L.tr("录音机"), L.tr("未找到 Audacity"))),
    Feature("timer", "计时器", "clock", "action", run=timer_dialog),
    Feature("calc", "计算器", "calc", "action",
            run=lambda: launch(["xcalc"]) or notify(L.tr("计算器"), L.tr("未找到 xcalc"))),
    Feature("note", "速记", "note", "action",
            run=lambda: launch(["mousepad"]) or notify(L.tr("速记"), L.tr("未找到 Mousepad"))),
    Feature("screenrec", "录屏", "screenrec", "action", run=screenrec),
    Feature("keyshare", "键鼠共享", "keyshare", "action",
            run=lambda: notify(L.tr("键鼠共享：本版未实现"),
                               L.tr("设置里还没有配对界面，此入口不做任何连接操作。"))),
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
        self.label = Gtk.Label(label=L.tr(feat.title))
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
                cur = bool(f.state())
                got = f.run(cur)
                # 目标状态和回读状态对不上：说明系统没接受（权限/xfconf/后端服务问题）
                if isinstance(got, bool) and got == cur:
                    notify(L.tr("%s 未生效") % L.tr(f.title),
                           L.tr("系统没有接受这次更改，可能缺少权限或对应服务未运行。"))
            except Exception as e:
                notify(L.tr("操作失败"), str(e))
        else:
            try:
                f.run()
            except Exception as e:
                notify(L.tr("操作失败"), str(e))
        GLib.timeout_add(400, lambda: (self.refresh(), False)[1])
        return True


class Window(Gtk.Window):
    def __init__(self):
        super().__init__(title=L.tr("Avery 控制中心"))
        self.set_default_size(670, 812)
        self.set_position(Gtk.WindowPosition.CENTER)
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        outer.set_border_width(18)
        head = Gtk.Label(label=L.tr("控制中心"))
        head.get_style_context().add_class("head")
        head.set_halign(Gtk.Align.START)
        sub = Gtk.Label(label=L.tr("开关 / 工具 · 系统自带开源软件直接打开"))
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

        foot = Gtk.Label(label=L.tr("快捷键：Ctrl+Alt+C 打开控制中心 · Super+A 启动器"))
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
