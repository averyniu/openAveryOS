#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
"""Avery 快捷菜单（胶囊上的「总菜单」按钮）。

只占胶囊一个按钮，点开后从胶囊上方划出一块二级菜单，里面是：
- 消息侧边栏（未读通知折叠展开）
- 输入法切换（中/英，fcitx5-remote）
- 声音快捷调整（音量 ±、静音，pactl）
- 电池余量（有电池才显示，台式机/纯电源供电自动隐藏）
- 任务中心（列出所有窗口，点一下就切过去，wmctrl）
- 快速截屏、录屏

设计原则：依赖的系统工具缺失时，对应条目自动不显示（不显示假按钮）。
"""
import glob
import os
import re
import shutil
import subprocess
import time

import sys

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import averylib as L  # noqa: E402

ICONS = "/usr/share/avery/cc-icons"
HOME = os.path.expanduser("~")


def sh(cmd, timeout=6):
    try:
        r = subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True,
                           timeout=timeout, text=True)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        return 1, str(e)


def has(cmd):
    return shutil.which(cmd) is not None


def notify(summary, body=""):
    sh(["notify-send", "-a", L.tr("Avery 快捷菜单"), summary, body])


# ---------------- 电池 ----------------
def battery():
    """返回 (百分比, 是否在充电, 是否有电池)。台式机没有 BAT* 就是 False。"""
    best = None
    for d in sorted(glob.glob("/sys/class/power_supply/BAT*")):
        try:
            cap = int(open(os.path.join(d, "capacity")).read().strip())
        except Exception:
            continue
        status = ""
        try:
            status = open(os.path.join(d, "status")).read().strip()
        except Exception:
            pass
        if best is None or cap < best[0]:
            best = (cap, status in ("Charging", "Full"))
    if not best:
        return None
    return best


# ---------------- 音量 ----------------
def volume():
    if not has("pactl"):
        return None
    rc, out = sh(["pactl", "get-sink-volume", "@DEFAULT_SINK@"])
    m = re.search(r"(\d+)%", out)
    vol = int(m.group(1)) if m else 0
    rc, out2 = sh(["pactl", "get-sink-mute", "@DEFAULT_SINK@"])
    mute = "yes" in out2
    return vol, mute


def set_volume(delta=None, mute_toggle=False):
    if delta:
        sh(["pactl", "set-sink-volume", "@DEFAULT_SINK@",
            "%+d%%" % delta if delta < 0 else "+%d%%" % delta])
    if mute_toggle:
        sh(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"])


def set_volume_abs(pct):
    """拖动滑块时按绝对百分比设置（0-100，超过 100 允许但压到 100）。"""
    pct = max(0, min(100, int(round(pct))))
    sh(["pactl", "set-sink-volume", "@DEFAULT_SINK@", "%d%%" % pct])
    rc, out = sh(["pactl", "get-sink-mute", "@DEFAULT_SINK@"])
    if pct > 0 and "yes" in out:
        sh(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "0"])


# ---------------- 输入法 ----------------
def ime_state():
    if not has("fcitx5-remote"):
        return None
    rc, out = sh(["fcitx5-remote"])
    # 1 = inactive(english), 2 = active(chinese)
    return out.strip()


def ime_toggle():
    sh(["fcitx5-remote", "-t"])


# ---------------- 通知（消息侧边栏） ----------------
def notifications():
    """读 xfce4-notifyd 的落盘日志；没有就返回空列表。"""
    cands = []
    for pat in ("~/.cache/xfce4/notifyd/**/*.log", "~/.config/xfce4/notifyd/**/*.log",
                "~/.cache/xfce4/notifyd/log"):
        cands.extend(glob.glob(os.path.expanduser(pat), recursive=True))
    items = []
    for path in cands:
        try:
            with open(path, "r", errors="ignore") as f:
                lines = [l.strip() for l in f if l.strip()]
        except Exception:
            continue
        for line in lines[-40:]:
            parts = line.split("\t")
            if len(parts) >= 3:
                items.append((parts[2], parts[3] if len(parts) > 3 else "", parts[0]))
            elif len(parts) == 2:
                items.append((parts[1], "", parts[0]))
            else:
                items.append((line[:80], "", ""))
    return items[-30:]


# ---------------- 任务中心 ----------------
def windows_list():
    if not has("wmctrl"):
        return []
    rc, out = sh(["wmctrl", "-l"])
    ws = []
    for line in out.splitlines():
        parts = line.split(None, 3)
        if len(parts) < 4:
            continue
        title = parts[3].strip()
        if not title:
            continue
        # 过滤自身界面：胶囊、快捷菜单、启动器、桌面层、任务管理器标题栏等
        low = title.lower()
        if any(k in low for k in ("avery dock", "快捷菜单", "启动器", "avery launcher",
                                  "quick menu", "avery 桌面", "avery桌面", "desktop")):
            continue
        ws.append((parts[0], title))
    return ws


def activate_window(win_id):
    # 已最小化窗口先还原，再激活；否则任务中心点了没有反应。
    sh(["wmctrl", "-i", "-r", win_id, "-b", "remove,hidden"])
    sh(["wmctrl", "-i", "-a", win_id])


# ---------------- 录屏 ----------------
_REC_DIR = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
REC_PID_FILE = os.path.join(_REC_DIR, "avery-rec.pid" if _REC_DIR != "/tmp" else "avery-rec-%d.pid" % os.getuid())
REC_LOCK = REC_PID_FILE + ".lock"


def rec_pids():
    """只认系统录屏 pid 文件里记的那个进程，并且核对 cmdline 是 Avery 录屏的 ffmpeg。
    旧版 pgrep -f ffmpeg.*x11grab 会把别人的录屏一起打断，还会和主录屏各记各的
    状态导致同时录两份（v106 修）"""
    try:
        pid = int(open(REC_PID_FILE).read().strip())
    except Exception:
        return []
    try:
        with open("/proc/%d/cmdline" % pid, "rb") as f:
            cmd = f.read().decode("utf-8", "replace")
    except Exception:
        return []
    return [pid] if "x11grab" in cmd and "Avery录屏-" in cmd else []


def _toggle_record_unlocked():
    pids = rec_pids()
    if pids:
        import signal
        for p in pids:
            try:
                os.kill(p, signal.SIGINT)
            except Exception:
                pass
        try:
            os.unlink(REC_PID_FILE)
        except Exception:
            pass
        return False
    outdir = os.path.join(HOME, "视频")
    os.makedirs(outdir, exist_ok=True)
    import time
    out = os.path.join(outdir, "Avery录屏-%s.mp4" % time.strftime("%Y%m%d-%H%M%S"))
    # 分辨率/display 不能写死；和主录屏同一套规则（v106 修）
    d = os.environ.get("DISPLAY", ":0")
    target = d if "." in d.split(":")[-1] else d + ".0"
    size = "1920x1080"
    try:
        info = subprocess.run(["xdpyinfo"], capture_output=True, text=True, timeout=5).stdout
        import re as _re
        mm = _re.search(r"dimensions:\s+(\d+)x(\d+)", info)
        if mm:
            size = "%sx%s" % (mm.group(1), mm.group(2))
    except Exception:
        pass
    logpath = out + ".log"
    with open(logpath, "wb") as logf:
        proc = subprocess.Popen(["ffmpeg", "-y", "-f", "x11grab", "-framerate", "20",
                                 "-video_size", size, "-i", target,
                                 "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
                                 "-pix_fmt", "yuv420p", out],
                                stdout=subprocess.DEVNULL, stderr=logf,
                                start_new_session=True)
    time.sleep(1.2)
    if proc.poll() is not None:
        # 与控制中心一致：进程已退出就绝不能显示“录屏中”。
        return None
    with open(REC_PID_FILE, "w") as f:
        f.write(str(proc.pid))
    return True


def toggle_record():
    import fcntl
    os.makedirs(_REC_DIR, exist_ok=True)
    with open(REC_LOCK, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _toggle_record_unlocked()


CSS = b"""
window { background-color: #131a2c; }
.frame { background-color: #131a2c; border-radius: 20px; }
.head { color: #ffffff; font-size: 15px; font-weight: 700; }
.sub { color: #8b97b2; font-size: 12px; }
.tile { background-color: #1c2540; border-radius: 14px; }
.tile:hover { background-color: #26314f; }
.lbl { color: #eef2fa; font-size: 12px; }
.val { color: #ffffff; font-size: 15px; font-weight: 700; }
.msg { color: #cfd6e6; font-size: 12px; }
"""


class QuickMenu(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.set_decorated(False)
        self.set_skip_taskbar_hint(True)
        self.set_keep_above(True)
        self.set_type_hint(Gdk.WindowTypeHint.POPUP_MENU)
        self.set_default_size(420, 560)
        self.set_position(Gtk.WindowPosition.CENTER)

        prov = Gtk.CssProvider()
        prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        outer.set_border_width(16)
        outer.get_style_context().add_class("frame")

        head = Gtk.Label(label=L.tr("快捷菜单"))
        head.get_style_context().add_class("head")
        head.set_halign(Gtk.Align.START)
        outer.pack_start(head, False, False, 0)

        # 一、输入法 + 音量 + 电池（一行状态条）
        strip = Gtk.Box(spacing=10)
        outer.pack_start(strip, False, False, 0)

        self.ime_btn = self._widget("输入法", self._ime_text(), self._toggle_ime)
        strip.pack_start(self.ime_btn, True, True, 0)

        self.vol_btn = self._widget("声音", self._vol_text(), self._vol_click)
        strip.pack_start(self.vol_btn, True, True, 0)

        bat = battery()
        if bat:
            self.bat_btn = self._widget("电池", "%d%%" % bat[0] + ("" if not bat[1] else " ⚡"),
                                        None)
            strip.pack_start(self.bat_btn, True, True, 0)
        else:
            self.bat_btn = None

        # 二、音量：可拖动进度条（拖动即实时生效）
        vrow = Gtk.Box(spacing=8)
        self.sliding = False
        self.vol_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.vol_scale.set_hexpand(True)
        self.vol_scale.set_draw_value(True)
        self.vol_scale.set_value_pos(Gtk.PositionType.RIGHT)
        self.vol_scale.set_size_request(240, -1)
        v0 = volume()
        if v0:
            self.vol_scale.set_value(v0[0])
        self.vol_scale.connect("button-press-event", self._slide_start)
        self.vol_scale.connect("button-release-event", self._slide_end)
        self.vol_scale.connect("value-changed", self._vol_slide)
        vrow.pack_start(self.vol_scale, True, True, 0)
        self.mute_btn = Gtk.Button(label=L.tr("静音"))
        self.mute_btn.get_style_context().add_class("tile")
        self.mute_btn.connect("clicked", lambda _w: self._vol_click())
        vrow.pack_start(self.mute_btn, False, False, 0)
        outer.pack_start(vrow, False, False, 0)

        # 三、任务中心
        t_lab = Gtk.Label(label=L.tr("任务中心"))
        t_lab.get_style_context().add_class("sub")
        t_lab.set_halign(Gtk.Align.START)
        outer.pack_start(t_lab, False, False, 0)
        self.task_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        outer.pack_start(self.task_box, False, False, 0)

        # 四、消息侧边栏（可折叠）
        mrow = Gtk.Box(spacing=6)
        self.msg_toggle = Gtk.Button(label=L.tr("消息 ▾"))
        self.msg_toggle.get_style_context().add_class("tile")
        self.msg_toggle.connect("clicked", self._toggle_msgs)
        mrow.pack_start(self.msg_toggle, False, False, 0)
        self.msg_count = Gtk.Label(label="")
        self.msg_count.get_style_context().add_class("sub")
        mrow.pack_start(self.msg_count, False, False, 0)
        outer.pack_start(mrow, False, False, 0)

        self.msg_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        self.msg_box.set_no_show_all(True)
        outer.pack_start(self.msg_box, False, False, 0)

        # 五、动作行：截屏 / 录屏 / 设置
        arow = Gtk.Box(spacing=8)
        for txt, cb in (("截屏", self._shot), ("录屏", self._rec), ("系统设置", self._settings)):
            b = Gtk.Button(label=L.tr(txt))
            b.get_style_context().add_class("tile")
            b.connect("clicked", cb)
            arow.pack_start(b, True, True, 0)
            if txt == "录屏":
                self.rec_btn = b
        if rec_pids():
            self.rec_btn.set_label(L.tr("停止录屏"))
        outer.pack_start(arow, False, False, 0)

        foot = Gtk.Label(label=L.tr("Ctrl+Alt+Q 或点胶囊上的总菜单按钮收起"))
        foot.get_style_context().add_class("sub")
        foot.set_halign(Gtk.Align.START)
        outer.pack_start(foot, False, False, 0)

        self.add(outer)
        self.connect("destroy", Gtk.main_quit)
        self.connect("key-press-event", self._key)

        self._fill_tasks()
        self._fill_msgs()
        GLib.timeout_add_seconds(4, self._tick)

    # ---- 小工具 ----
    def _widget(self, title, value, cb):
        box = Gtk.EventBox()
        box.get_style_context().add_class("tile")
        v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        v.set_border_width(8)
        t = Gtk.Label(label=L.tr(title))
        t.get_style_context().add_class("lbl")
        t.set_halign(Gtk.Align.START)
        val = Gtk.Label(label=value)
        val.get_style_context().add_class("val")
        val.set_halign(Gtk.Align.START)
        v.pack_start(t, False, False, 0)
        v.pack_start(val, False, False, 0)
        box.add(v)
        box.val = val
        if cb:
            box.connect("button-press-event", lambda _w, e: (cb() if e.button == 1 else None))
        return box

    def _ime_text(self):
        s = ime_state()
        if s is None:
            return L.tr("未装 fcitx5")
        return L.tr("中文") if s == "2" else "English"

    def _vol_text(self):
        v = volume()
        if not v:
            return "—"
        return (L.tr("静音") if v[1] else "%d%%" % v[0])

    def _toggle_ime(self):
        ime_toggle()
        GLib.timeout_add(200, lambda: (self.ime_btn.val.set_text(self._ime_text()), False)[1])

    def _vol_click(self):
        set_volume(mute_toggle=True)
        GLib.timeout_add(200, lambda: (self.vol_btn.val.set_text(self._vol_text()), False)[1])

    def _vol_step(self, d):
        set_volume(delta=d if d else None, mute_toggle=(d == 0))
        self.vol_btn.val.set_text(self._vol_text())

    def _slide_start(self, *_a):
        self.sliding = True
        return False

    def _slide_end(self, *_a):
        self.sliding = False
        return False

    def _vol_slide(self, scale):
        if not self.sliding:
            return
        set_volume_abs(scale.get_value())
        self.vol_btn.val.set_text(self._vol_text())

    # ---- 任务中心 ----
    def _fill_tasks(self):
        for c in self.task_box.get_children():
            c.destroy()
        ws = windows_list()
        if not ws:
            l = Gtk.Label(label=L.tr("没有打开的窗口"))
            l.get_style_context().add_class("sub")
            l.set_halign(Gtk.Align.START)
            self.task_box.pack_start(l, False, False, 0)
        else:
            for wid, title in ws[:6]:
                b = Gtk.Button(label=title[:38])
                b.get_style_context().add_class("tile")
                b.get_child().set_ellipsize(Pango.EllipsizeMode.END)
                b.connect("clicked", lambda _w, w=wid: activate_window(w))
                self.task_box.pack_start(b, False, False, 0)
        self.task_box.show_all()

    # ---- 消息 ----
    def _fill_msgs(self):
        for c in self.msg_box.get_children():
            c.destroy()
        items = notifications()
        self.msg_count.set_text((L.tr("最近 %d 条") % len(items)) if items else L.tr("暂无消息记录"))
        for t, body, ts in items[-8:]:
            l = Gtk.Label(label=("• " + t)[:60])
            l.get_style_context().add_class("msg")
            l.set_halign(Gtk.Align.START)
            l.set_ellipsize(Pango.EllipsizeMode.END)
            self.msg_box.pack_start(l, False, False, 0)
        self.msg_box.show_all()
        self.msg_box.set_no_show_all(True)
        self.msg_box.hide()

    def _toggle_msgs(self, *_a):
        vis = self.msg_box.get_visible()
        if vis:
            self.msg_box.hide()
            self.msg_box.set_no_show_all(True)
            self.msg_toggle.set_label(L.tr("消息 ▾"))
        else:
            self._fill_msgs()
            # no_show_all 会把 show_all 一起挡掉：展开前必须先放开，否则消息栏永远弹不出来（v111 修）
            self.msg_box.set_no_show_all(False)
            self.msg_box.show_all()
            self.msg_toggle.set_label(L.tr("消息 ▴"))

    # ---- 动作 ----
    def _shot(self):
        """截图必须确认文件真的落盘再说"已截图"；工具缺失/失败要如实说。"""
        outdir = os.path.join(HOME, "图片")
        try:
            os.makedirs(outdir, exist_ok=True)
        except Exception as e:
            self._notify(L.tr("截图失败"), L.tr("无法创建图片目录：%s") % e)
            return
        stamp = time.strftime("%Y%m%d-%H%M%S")
        dst = os.path.join(outdir, "截图-%s.png" % stamp)
        if has("import"):
            argv = ["import", "-window", "root", dst]
        elif has("scrot"):
            argv = ["scrot", dst]
        elif has("maim"):
            argv = ["maim", dst]
        elif has("xfce4-screenshooter"):
            argv = ["xfce4-screenshooter", "-f", "-s", outdir]
        else:
            self._notify(L.tr("截图失败"), L.tr("系统里没有可用的截图工具（import / scrot / maim / xfce4-screenshooter）"))
            return
        before = set()
        try:
            before = set(os.listdir(outdir))
        except Exception:
            pass
        try:
            p = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
        except Exception as e:
            self._notify(L.tr("截图失败"), str(e)[:120])
            return

        def check(tries=1):
            try:
                if p.poll() is not None and p.returncode not in (0, None):
                    self._notify(L.tr("截图失败"), L.tr("截图工具返回 %s") % p.returncode)
                    return False
                now = set(os.listdir(outdir))
            except Exception:
                now = set()
            # xfce4-screenshooter 自己生成文件名（英文 Screenshot…），按"目录里多出新图片"判定
            new = [f for f in (now - before) if f.lower().endswith((".png", ".jpg", ".jpeg"))]
            if os.path.exists(dst) or new:
                self._notify(L.tr("已截图"), L.tr("保存到 ~/图片"))
                return False
            if tries >= 15:
                self._notify(L.tr("截图失败"), L.tr("15 秒内没有生成截图文件"))
                return False
            GLib.timeout_add_seconds(1, check, tries + 1)
            return False
        GLib.timeout_add_seconds(1, check)

    def _rec(self):
        on = toggle_record()
        if on is None:
            self.rec_btn.set_label(L.tr("录屏"))
            self._notify(L.tr("录屏没起来"), L.tr("请查看同目录的 .log；常见原因是 ffmpeg/x11grab 不可用"))
            return
        if getattr(self, "rec_btn", None) is not None:
            self.rec_btn.set_label(L.tr("停止录屏") if on else L.tr("录屏"))
        self._notify(L.tr("录屏已开始") if on else L.tr("录屏已结束"),
                     L.tr("文件在 ~/视频") if on else L.tr("视频已保存到 ~/视频"))

    def _notify(self, title, body):
        if has("notify-send"):
            subprocess.Popen(["notify-send", title, body],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)

    def _settings(self):
        subprocess.Popen(["avery-settings"], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)

    def _tick(self):
        self.ime_btn.val.set_text(self._ime_text())
        self.vol_btn.val.set_text(self._vol_text())
        if not self.sliding:
            v = volume()
            if v and abs(self.vol_scale.get_value() - v[0]) >= 1:
                self.vol_scale.set_value(float(v[0]))
        if self.bat_btn is not None:
            b = battery()
            if b:
                self.bat_btn.val.set_text("%d%%" % b[0] + ("" if not b[1] else " ⚡"))
        return True

    def _key(self, _w, ev):
        if ev.keyval in (Gdk.KEY_Escape, Gdk.KEY_q):
            Gtk.main_quit()
            return True
        return False


if __name__ == "__main__":
    w = QuickMenu()
    w.show_all()
    if w.msg_box:
        w.msg_box.hide()
    Gtk.main()
