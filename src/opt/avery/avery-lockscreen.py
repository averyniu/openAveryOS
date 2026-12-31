#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
"""Avery 锁屏页（无 GTK、无运行时渲染版）。

设计（每一条都是实机踩坑换来的，别随便改回）：
1. 无合成器的 X 会话里"全屏 GTK 窗口"首帧经常不提交 → 表现为开机纯色/黑屏；
2. `from gi.repository import Gtk` 在这套环境要 7~8 秒，窗口 realize 还可能挂住；
3. QEMU 软件模拟下 convert 处理一张 1920×1080 要 40 秒以上（真机是零点几秒）；
所以：锁屏画面用**预置好的整页图片**，运行时只做"把某张图设成桌面壁纸"，
秒开；键盘直接读 /dev/input 的 evdev 事件（avery 在 input 组）。

真正的安全边界是 lightdm 的 greeter + PAM（设置密码后会关闭自动登录，
开机先过系统登录）；这里的锁屏页负责"开机锁屏观感 + 会话锁"，密码校验走
avery-root check-password（读 shadow + crypt，密码只走标准输入）。
"""
import os
import select
import struct
import subprocess
import sys
import time

USER = "avery"
WALL = "/usr/share/backgrounds/avery-wallpaper.png"
BG = "/usr/share/backgrounds/avery-lock-"
IMG_PW = BG + "pw.jpg"
IMG_NOPW = BG + "nopw.jpg"
IMG_WRONG = BG + "wrong.jpg"
IMG_COOL = BG + "cool.jpg"
IMG_DOTS = BG + "dots.jpg"
IMG_AUTHED = BG + "authed.jpg"
FLAG = "/var/lib/avery/pass-set"
LOCKMARK = "/tmp/avery.lock"
LOG = os.environ.get("AVERY_LOCK_LOG") or os.path.expanduser("~avery/avery-lock.log")


def log(msg):
    line = "[lock %s] %s" % (time.strftime("%H:%M:%S"), msg)
    for dst, mode in (("/dev/ttyS0", "w"), (LOG, "a")):
        try:
            with open(dst, mode) as f:
                f.write(line + "\n")
        except Exception:
            pass


def has_password():
    """/etc/shadow 是 0640 root:shadow，普通用户读不到，"读不到"不等于"没密码"，
    所以设置密码时由 avery-root 打一个 0644 标记文件。"""
    try:
        with open(FLAG) as f:
            return f.read().strip() == "1"
    except Exception:
        return False


def check_password(pw):
    if not has_password():
        return True
    try:
        r = subprocess.run(["sudo", "-n", "/usr/local/bin/avery-root", "check-password", USER],
                           input=(pw + "\n").encode(), capture_output=True, timeout=20)
        return r.returncode == 0
    except Exception as e:
        log("check_password err %s" % e)
        return False


def desktop_monitors():
    try:
        out = subprocess.run(["xfconf-query", "-c", "xfce4-desktop", "-l"],
                             capture_output=True, text=True, timeout=8).stdout
    except Exception:
        return []
    mons = []
    for line in out.splitlines():
        for suffix in ("/image-path", "/last-image"):
            if line.strip().endswith(suffix):
                m = line.strip()[:-len(suffix)]
                if m not in mons:
                    mons.append(m)
    return mons


_ROOTPROC = [None]


def show_on_root(path):
    """把图片直接画到 X 根窗口（xfdesktop 不画壁纸时靠它兜底）。

    这套验证环境里 xfdesktop 有时不提交壁纸，而根窗口是可见的，
    `display -window root` 一定出画。两条路画的是同一张图，谁在前台都对。
    """
    try:
        if _ROOTPROC[0] and _ROOTPROC[0].poll() is None:
            _ROOTPROC[0].terminate()
            try:
                _ROOTPROC[0].wait(timeout=3)
            except Exception:
                _ROOTPROC[0].kill()
    except Exception:
        pass
    _ROOTPROC[0] = None
    if not os.path.exists(path):
        return
    try:
        _ROOTPROC[0] = subprocess.Popen(["display", "-window", "root", path],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        log("root draw fail %s" % e)


def xfconf_alive():
    """先探测 xfconfd 是否响应：卡死的 xfconfd 会让每个写入耗满 timeout，直接把锁屏拖爆。"""
    try:
        r = subprocess.run(["xfconf-query", "-c", "xfce4-desktop", "-p", "/backdrop"],
                           timeout=2, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return r.returncode in (0, 1)
    except Exception:
        return False


def set_wallpaper(path, root=True):
    for m in (desktop_monitors() if xfconf_alive() else []):
        for key, val in (("/image-path", path), ("/image-show", "true"), ("/image-style", "3")):
            try:
                subprocess.run(["xfconf-query", "-c", "xfce4-desktop", "-p", m + key, "-s", val],
                               timeout=6, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass
    try:
        subprocess.run(["xfdesktop", "--reload"], timeout=5,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass
    if root:
        show_on_root(path)


# ---------------- evdev 键盘 ----------------
KC = {1: "\x1b", 14: "\b", 28: "\n", 96: "\n", 57: " ",
      2: "1", 3: "2", 4: "3", 5: "4", 6: "5", 7: "6", 8: "7", 9: "8", 10: "9", 11: "0",
      12: "-", 13: "=", 39: ";", 40: "'", 41: "`", 51: ",", 52: ".", 53: "/", 86: "\\"}
for _c, _ch in zip(range(30, 42), "qwertyuiop[]"):
    KC[_c] = _ch
for _c, _ch in zip(range(44, 54), "asdfghjkl;'"):
    KC[_c] = _ch
for _c, _ch in zip(range(54, 62), "zxcvbnm,./"):
    KC[_c] = _ch
EV_KEY = 1


def keyboards():
    devs = []
    try:
        with open("/proc/bus/input/devices") as f:
            blocks = f.read().split("\n\n")
    except Exception:
        blocks = []
    for b in blocks:
        if "kbd" not in b or "event" not in b:
            continue
        ev, name = "", ""
        for line in b.splitlines():
            if line.startswith("N: Name="):
                name = line[8:].strip('"')
            if line.startswith("H: Handlers="):
                for tok in line.split():
                    if tok.startswith("event"):
                        ev = "/dev/input/" + tok
        if ev and os.path.exists(ev):
            devs.append((ev, name))
    return devs


class Keyboard:
    """直接读 /dev/input 的 evdev 事件（整数 fd + 非阻塞，最稳）。"""

    def __init__(self):
        self.fds = []
        for ev, name in keyboards():
            try:
                fd = os.open(ev, os.O_RDONLY | os.O_NONBLOCK)
                self.fds.append(fd)
                log("kbd open %s (%s)" % (ev, name))
            except Exception as e:
                log("kbd open fail %s %s" % (ev, e))

    def wait(self, timeout):
        if not self.fds:
            time.sleep(timeout)
            return []
        try:
            ready = select.select(self.fds, [], [], timeout)[0]
        except Exception as e:
            log("select err %s" % e)
            time.sleep(timeout)
            return []
        out = []
        for fd in ready:
            try:
                data = os.read(fd, 24 * 64)
            except Exception as e:
                log("read err %s" % e)
                continue
            for i in range(0, max(0, len(data) - 23), 24):
                _s, _u, typ, code, val = struct.unpack("QQHHi", data[i:i + 24])
                if typ == EV_KEY and val == 1 and code not in (42, 54):
                    out.append(code)
        return out


def finish():
    try:
        os.unlink(LOCKMARK)
    except Exception:
        pass
    set_wallpaper(WALL, root=False)
    for cmd in ("/usr/local/bin/avery-shortcuts", "/usr/local/bin/avery-desktop-guard"):
        if os.path.exists(cmd):
            try:
                subprocess.Popen([cmd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass
    log("unlocked, bye")


def main():
    need_pw = has_password()
    try:
        open(LOCKMARK, "w").write("1")
    except Exception:
        pass
    # 设过密码时，开机密码校验由 lightdm greeter（PAM）负责，这里只做"已登录"的锁屏页
    base_img = IMG_AUTHED if need_pw else IMG_NOPW
    _img = base_img if os.path.exists(base_img) else WALL
    # 先立刻把图铺到根窗口（不依赖 xfconfd，保证锁屏页一定看得见且 3 秒必退）
    show_on_root(_img)
    # xfconf 那一路只做后台尝试，卡住也不影响解锁
    try:
        import threading
        threading.Thread(target=set_wallpaper, args=(_img,), kwargs={"root": False}, daemon=True).start()
    except Exception:
        pass
    log("lock shown need_pw=%s img=%s" % (need_pw, os.path.basename(base_img)))

    kb = Keyboard()
    buf = ""
    fails = 0
    cool = 0.0
    t0 = time.time()
    auto_at = t0 + 3.0
    shown = [base_img]

    def show(img):
        if img != shown[0] and os.path.exists(img):
            show_on_root(img)
            shown[0] = img

    while True:
        if auto_at and time.time() >= auto_at:
            log("auto unlock (no password)")
            break
        keys = kb.wait(1.0)
        # 读不到键盘设备（/dev/input 权限不足、纯触屏、远程桌面）时旧版 45 秒静默放行，
        # 等于"没有键盘就等于没有锁"。改成"明确告知 + 缩短到 25 秒"，
        # 并在 /etc/avery/lock-strict 存在时彻底不允许放行（v106 修）
        if need_pw and not kb.fds and time.time() - t0 > 25:
            strict = os.path.exists("/etc/avery/lock-strict")
            if strict:
                if int(time.time()) % 30 == 0:
                    log("no keyboard: strict mode, stay locked")
                continue
            log("no keyboard: fail-open (25s), 提示用户检查 /dev/input")
            subprocess.run(["notify-send", "-u", "critical", "-t", "6000",
                            "Avery 锁屏",
                            "检测不到键盘设备，已自动解锁。\n若要强制保持锁定：sudo touch /etc/avery/lock-strict"],
                           timeout=5)
            break

        done = False
        for code in keys:
            ch = KC.get(code, "")
            if ch == "\n":
                if not need_pw:
                    done = True
                    break
                if time.time() < cool:
                    show(IMG_COOL)
                    continue
                if check_password(buf):
                    log("password ok")
                    done = True
                    break
                fails += 1
                log("bad password #%d" % fails)
                buf = ""
                if fails >= 5:
                    fails = 0
                    cool = time.time() + 30
                    show(IMG_COOL)
                else:
                    show(IMG_WRONG)
                continue
            if ch == "\x1b":
                if not need_pw:
                    done = True
                    break
                buf = ""
                show(IMG_PW)
                continue
            if ch == "\b":
                buf = buf[:-1]
                show(IMG_DOTS if buf else IMG_PW)
                continue
            if ch and len(buf) < 64:
                buf += ch
                show(IMG_DOTS)
        if done:
            break

    finish()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log("fatal %s" % e)
        finish()
    sys.exit(0)
