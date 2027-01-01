#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
"""openAveryOS 云端冒烟（容器内）。

在一个已经跑起 avery-desktop-start 会话的 Xvfb 显示上：
  1. 核对桌面会话（xfwm4 / 自研桌面层 / 胶囊任务栏 / 剪贴板守护）都在跑；
  2. 截屏整个桌面；
  3. 真开白板并落笔、再开设置/控制中心/兼容层/工具箱/启动器/快捷菜单，逐窗截图；
  4. 跑 avery-arch / avery-android 等 CLI 拿系统信息；
  5. 写 /out/cloud-report.json 与 /out/shot-*.png，全部失败步骤给出原因。

退出码：0（全部核心步骤通过）/ 1（有核心步骤失败）。
"""
import json
import os
import subprocess
import sys
import time

OUT = sys.argv[1] if len(sys.argv) > 1 else "/out"
os.makedirs(OUT, exist_ok=True)
T0 = time.time()
STEPS = []
SHOTS = []
PROCS = []

try:  # 先声明 Gdk 版本，避免 PyGIWarning
    import gi
    gi.require_version("Gdk", "3.0")
except Exception:  # noqa: BLE001
    pass


def log(*a):
    print("[smoke %6.1fs]" % (time.time() - T0), *a, flush=True)


def sh(cmd, timeout=25):
    """跑一条命令，返回 (rc, 合并输出)。"""
    if isinstance(cmd, str):
        cmd = ["bash", "-lc", cmd]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, ((p.stdout or "") + (p.stderr or "")).strip()
    except Exception as e:  # noqa: BLE001
        return 127, "ERR %s" % e


def step(name, ok, detail="", core=True, warn=False):
    kind = "warn" if warn else ("core" if core else "info")
    STEPS.append({"name": name, "ok": bool(ok), "detail": detail, "kind": kind})
    if ok:
        tag = "OK  "
    elif warn:
        tag = "WARN"
    elif core:
        tag = "FAIL"
    else:
        tag = "INFO"
    log(tag, name, ("| " + detail) if detail else "")
    return bool(ok)


def wait_for(fn, timeout=45, iv=0.4):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(iv)
    return None


# ---------- 截图（Gdk 抓根窗口，容器里不需要额外工具） ----------

def _root():
    import gi
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk
    r = Gdk.get_default_root_window()
    if r is None:
        d = Gdk.Display.get_default()
        if d is not None:
            scr = d.get_default_screen()
            r = scr.get_root_window() if scr else None
    return r


def shot(name):
    """保存整屏 PNG，返回 (path, 变化色数)；失败返回 (None, 0)。"""
    path = os.path.join(OUT, name)
    try:
        from gi.repository import Gdk
        root = _root()
        if root is None:
            return None, 0
        w, h = root.get_width(), root.get_height()
        pb = Gdk.pixbuf_get_from_window(root, 0, 0, w, h)
        if pb is None:
            return None, 0
        pb.savev(path, "png", [], [])
        n = 0
        try:
            from PIL import Image
            im = Image.open(path).convert("RGB").resize((180, 112))
            cs = im.getcolors(maxcolors=100000)
            n = len(cs) if cs else 100000
        except Exception:  # noqa: BLE001
            pass
        SHOTS.append({"file": name, "bytes": os.path.getsize(path), "colors": n})
        return path, n
    except Exception as e:  # noqa: BLE001
        log("截图失败", name, e)
        return None, 0


def png_diff(p1, p2):
    """两张同尺寸 PNG 差异像素数（用缩略图，够用且快）。"""
    try:
        from PIL import Image, ImageChops
        a = Image.open(p1).convert("RGB").resize((360, 225))
        b = Image.open(p2).convert("RGB").resize((360, 225))
        d = ImageChops.difference(a, b).convert("L")
        return sum(1 for v in d.getdata() if v > 24)
    except Exception:  # noqa: BLE001
        return -1


# ---------- 窗口枚举 ----------

def windows():
    """返回当前可见窗口列表 [{id,name,x,y,w,h}]。"""
    rc, out = sh(["xdotool", "search", "--onlyvisible", "--name", "."])
    if rc not in (0,):
        return []
    items = []
    for wid in out.split():
        _, nm = sh(["xdotool", "getwindowname", wid], timeout=5)
        _, geo = sh(["xdotool", "getwindowgeometry", "--shell", wid], timeout=5)
        d = {"id": wid, "name": (nm or "").strip(), "x": 0, "y": 0, "w": 0, "h": 0}
        for line in geo.splitlines():
            if "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip().upper()
            try:
                iv = int(v.strip())
            except ValueError:
                continue
            if k == "X":
                d["x"] = iv
            elif k == "Y":
                d["y"] = iv
            elif k == "WIDTH":
                d["w"] = iv
            elif k == "HEIGHT":
                d["h"] = iv
        items.append(d)
    return items


def find_win(part):
    for w in windows():
        if part in w["name"]:
            return w
    return None


def proc_alive(pattern):
    return sh(["pgrep", "-f", pattern])[0] == 0


# ---------- 应用启停 ----------

def launch(cmd, tag):
    """后台拉起一个应用，输出写到 /out/log-<tag>.txt。"""
    logf = open(os.path.join(OUT, "log-%s.txt" % tag), "wb")
    p = subprocess.Popen(cmd, stdout=logf, stderr=logf, stdin=subprocess.DEVNULL,
                         start_new_session=True)
    PROCS.append({"p": p, "log": logf, "cmd": cmd, "tag": tag})
    log("启动", tag, "pid=%d" % p.pid, " ".join(cmd))
    return p


def close_proc(rec):
    p = rec["p"]
    try:
        if p.poll() is None:
            os.killpg(os.getpgid(p.pid), 15)
            try:
                p.wait(timeout=3)
            except Exception:  # noqa: BLE001
                os.killpg(os.getpgid(p.pid), 9)
    except Exception:  # noqa: BLE001
        pass
    try:
        rec["log"].close()
    except Exception:  # noqa: BLE001
        pass


def close_win(w):
    """像用户点关闭一样：先 wmctrl -c，不行再 xdotool windowclose。"""
    if not w:
        return
    sh(["wmctrl", "-i", "-c", w["id"]], timeout=5)
    time.sleep(0.4)
    if find_win(w["name"]):
        sh(["xdotool", "windowclose", w["id"]], timeout=5)


def show_app(name, title, cmd, tag, settle=1.6):
    """拉起应用 → 等窗口出现 → 截图 → 关掉。返回 (win, shot, colors)。"""
    p = launch(cmd, tag)
    w = wait_for(lambda: find_win(title), timeout=25)
    if not w:
        close_proc(PROCS[-1])
        return None, None, 0
    sh(["xdotool", "windowactivate", "--sync", w["id"]], timeout=8)
    time.sleep(settle)
    w = find_win(title) or w
    path, n = shot("shot-%s.png" % tag)
    # Xvfb 根窗口偶发抓到全黑帧：重激活 + 重试，最多 3 次，仍黑才判失败
    for _ in range(3):
        if n > 8:
            break
        sh(["xdotool", "windowactivate", "--sync", w["id"]], timeout=8)
        time.sleep(0.8)
        path, n = shot("shot-%s.png" % tag)
    close_win(w)
    time.sleep(0.3)
    if p.poll() is None:
        close_proc(PROCS[-1])
    return w, path, n


# ---------- 白板落笔（xdotool 真实鼠标事件） ----------

def draw_on_whiteboard(w):
    x0 = w["x"] + int(w["w"] * 0.25)
    y0 = w["y"] + int(w["h"] * 0.40)
    sh(["xdotool", "mousemove", str(x0), str(y0)])
    sh(["xdotool", "mousedown", "1"])
    import math
    for i in range(0, 96):
        x = x0 + i * 2
        y = y0 + int(26 * math.sin(i / 7.0))
        subprocess.run(["xdotool", "mousemove", str(x), str(y)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.008)
    sh(["xdotool", "mouseup", "1"])
    time.sleep(0.5)


def main():
    rep = {
        "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "arch": os.uname().machine,
        "kernel": os.uname().release,
        "hostname": os.uname().nodename,
        "display": os.environ.get("DISPLAY", ""),
    }
    try:
        rep["os_release"] = open("/etc/os-release", encoding="utf-8").read()
    except Exception:  # noqa: BLE001
        rep["os_release"] = ""

    # 1) 系统标识
    osr = rep["os_release"]
    step("系统标识 openAveryOS", ("openAveryOS" in osr) or ("Avery" in osr),
         osr.splitlines()[0] if osr else "读不到 /etc/os-release")

    # 2) 会话进程
    for label, pat in [
        ("窗口管理器 xfwm4", "xfwm4"),
        ("自研桌面层 avery-desktop-icons", "avery-desktop-icons.py"),
        ("胶囊任务栏 avery-dock", "avery-dock.py"),
        ("胶囊守护 avery-dock-run", "avery-dock-run"),
    ]:
        got = wait_for(lambda p=pat: proc_alive(p), timeout=40)
        step("会话进程：" + label, bool(got), "pgrep -f " + pat)

    # 3) 胶囊窗口 + 桌面截图
    dock = wait_for(lambda: find_win("Avery Dock"), timeout=45)
    step("胶囊窗口出现（Avery Dock）", bool(dock),
         ("%s @ %d,%d %dx%d" % (dock["id"], dock["x"], dock["y"], dock["w"], dock["h"])) if dock else "45 秒内没等到")
    time.sleep(1.5)
    desk, n = shot("shot-01-desktop.png")
    step("截屏：桌面（壁纸+图标+胶囊）", bool(desk) and n > 8, "色数 %d" % n)
    rep["windows_initial"] = windows()

    # 4) 白板：开窗 → 截图 → 真实鼠标落笔 → 再截图 → 比对
    wb_cmd = ["python3", "/opt/avery/avery-whiteboard.py"]
    launch(wb_cmd, "whiteboard")
    wb = wait_for(lambda: find_win("Avery 白板"), timeout=25)
    if wb:
        time.sleep(1.2)
        wb = find_win("Avery 白板") or wb
        p1, n1 = shot("shot-02-whiteboard.png")
        draw_on_whiteboard(wb)
        p2, n2 = shot("shot-03-whiteboard-drawn.png")
        d = png_diff(p1, p2) if (p1 and p2) else -1
        step("白板：开窗 + 真实鼠标落笔（两次截图有差异）", bool(p1 and p2) and d > 15,
             "变化像素 %s（缩略图）" % d)
        close_win(find_win("Avery 白板") or wb)
        time.sleep(0.3)
        close_proc(PROCS[-1])
    else:
        step("白板：开窗 + 真实鼠标落笔（两次截图有差异）", False, "没等到「Avery 白板」窗口")
        close_proc(PROCS[-1])

    # 5) 逐个应用开窗截图
    apps = [
        ("设置", "Avery 设置", ["avery-settings"], "settings", True),
        ("控制中心", "Avery 控制中心", ["avery-control-center"], "control-center", True),
        ("兼容层", "openAveryOS 兼容层", ["avery-compat"], "compat", True),
        ("工具箱", "本地工具箱", ["avery-toolbox"], "toolbox", True),
        ("启动器", "Avery 启动器", ["avery-launcher"], "launcher", False),
    ]
    for label, title, cmd, tag, core in apps:
        w, path, colors = show_app(label, title, cmd, tag)
        step("应用：%s（%s）" % (label, title), bool(w) and bool(path) and colors > 8,
             ("窗口 %dx%d，%s，色数 %d" % (w["w"], w["h"], os.path.basename(path or "-"), colors)) if w else "没等到窗口",
             core=core)

    # 6) 快捷菜单（无标题窗口，用截图差异判断）
    before = shot("tmp-before-qm.png")
    qm = launch(["avery-quickmenu"], "quickmenu")
    time.sleep(2.2)
    after, nqm = shot("shot-09-quickmenu.png")
    d = png_diff(before[0], after) if (before[0] and after) else -1
    step("快捷菜单 avery-quickmenu 弹出", bool(after) and d > 15, "变化像素 %s" % d, core=False)
    close_proc(PROCS[-1])

    # 7) 胶囊交互：点一下胶囊最左侧的「启动器」按钮，应弹出 Avery 启动器
    if dock:
        try:
            cx = dock["x"] + 18
            cy = dock["y"] + max(10, dock["h"] // 2)
            sh(["xdotool", "mousemove", str(cx), str(cy)])
            time.sleep(0.2)
            sh(["xdotool", "click", "1"])
            lw = wait_for(lambda: find_win("Avery 启动器"), timeout=8)
            if lw:
                time.sleep(0.8)
                shot("shot-10-dock-click-launcher.png")
                step("胶囊点击：左键点「启动器」按钮弹出启动器", True,
                     "点击 (%d,%d)，窗口 %dx%d" % (cx, cy, lw["w"], lw["h"]), warn=True)
                close_win(lw)
            else:
                step("胶囊点击：左键点「启动器」按钮弹出启动器", False,
                     "点击 (%d,%d) 后未等到启动器窗口" % (cx, cy), warn=True)
        except Exception as e:  # noqa: BLE001
            step("胶囊点击：左键点「启动器」按钮弹出启动器", False, str(e), warn=True)

    # 8) CLI 自检
    rc, out = sh(["avery-arch", "--json"], timeout=10)
    ok = rc == 0 and '"arch"' in out
    step("CLI：avery-arch --json", ok, out.replace("\n", " ")[:160])
    try:
        rep["arch_json"] = json.loads(out)
    except Exception:  # noqa: BLE001
        rep["arch_json"] = {}

    # 无 binder 的容器里 avery-android 以 1/3 退出属正常（打印“未安装/缺 binder”而不是崩）
    rc, out = sh(["avery-android", "--status"], timeout=15)
    step("CLI：avery-android --status（容器无 binder，只会报缺 binder）", rc in (0, 1, 3) and bool(out),
         "rc=%d %s" % (rc, out.replace("\n", " ")[:140]), core=False)

    rc, out = sh(["avery-patch", "list"], timeout=10)
    step("CLI：avery-patch list", rc == 0, out.replace("\n", " ")[:120], core=False)

    # 9) 收尾
    for rec in PROCS:
        close_proc(rec)

    rep["steps"] = STEPS
    rep["shots"] = SHOTS
    rep["dur_sec"] = round(time.time() - T0, 1)
    core_fail = [s for s in STEPS if s["kind"] == "core" and not s["ok"]]
    warn_fail = [s for s in STEPS if s["kind"] == "warn" and not s["ok"]]
    rep["result"] = "pass" if not core_fail else "fail"
    rep["core_failed"] = [s["name"] for s in core_fail]
    rep["warn_failed"] = [s["name"] for s in warn_fail]

    with open(os.path.join(OUT, "cloud-report.json"), "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=2)

    log("—— 结果：%s（核心失败 %d，提示失败 %d，用时 %.1fs）" %
        (rep["result"], len(core_fail), len(warn_fail), rep["dur_sec"]))
    return 0 if not core_fail else 1


if __name__ == "__main__":
    sys.exit(main())
