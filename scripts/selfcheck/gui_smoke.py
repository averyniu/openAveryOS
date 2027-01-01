#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
"""GUI 冒烟：在 X 显示（无桌面时由 xvfb-run 提供）下真实实例化面板并验证交互。

由 scripts/selfcheck/gui-smoke.sh 调用；没有 Gtk 显示环境时脚本自身 SKIP。
"""
import importlib.util
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
AWDIR = os.path.join(ROOT, "src", "opt", "avery")
sys.path.insert(0, AWDIR)

import gi  # noqa: E402
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402


def load(name):
    path = os.path.join(AWDIR, name + ".py")
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def pump(seconds=0.35):
    t0 = time.time()
    while time.time() - t0 < seconds:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(0.01)


class Ev:
    def __init__(self, x, y, button=1):
        self.x = x
        self.y = y
        self.button = button
        self.state = 0
        self.keyval = 0


def test_whiteboard():
    wb = load("avery-whiteboard")
    app = wb.Whiteboard()
    app.show_all()
    pump(0.5)
    area = app.area
    app.mode = "pen"
    app.color = "#dc2626"
    app.width = 6
    app.on_press(area, Ev(40, 90))
    for i in range(80):
        app.on_motion(area, Ev(40 + i * 4, 90 + int(30 * __import__("math").sin(i / 5.0))))
    app.on_release(area, Ev(40 + 79 * 4, 90))
    pump(0.25)
    assert len(app.page().strokes) == 1, "落笔没有记入 strokes"
    out = os.path.join(tempfile.gettempdir(), "avery-wb-smoke.png")
    app.render_page(app.page(), out)
    assert os.path.getsize(out) > 4000, "白板导出 PNG 过小/失败"
    # 白板不应出现异常提示文字：检查导出的 PNG 里存在红色笔迹像素
    try:
        from PIL import Image
        im = Image.open(out).convert("RGB")
        red = sum(1 for r, g, b in im.getdata() if r > 150 and g < 120 and b < 120)
        assert red > 80, "导出的白板图上没有红色笔迹（绘制失效）"
    except ImportError:
        pass
    app.destroy()
    pump(0.1)
    print("   whiteboard: 落笔/平滑/导出 OK")
    return out


def test_quickmenu():
    qm = load("avery-quickmenu")
    w = qm.QuickMenu()
    w.show_all()
    pump(0.2)
    w._toggle_msgs()
    pump(0.1)
    assert w.msg_box.get_visible(), "消息栏点开后仍不可见（no_show_all 挡着）"
    w._toggle_msgs()
    pump(0.1)
    assert not w.msg_box.get_visible(), "消息栏再次点击没有收起"
    w.destroy()
    pump(0.1)
    print("   quickmenu: 消息栏展开/收起 OK")


def test_compat():
    cp = load("avery-compat")
    w = cp.App()
    w.show_all()
    pump(0.2)
    assert "wine" in w.rows and "waydroid" in w.rows, "兼容层缺少卡片"
    # 触发一次状态刷新不应抛异常
    w.refresh()
    pump(0.1)
    w.destroy()
    pump(0.1)
    print("   compat: 面板构建/状态刷新 OK")


def main():
    test_whiteboard()
    test_quickmenu()
    test_compat()
    print("   GUI 冒烟通过")


if __name__ == "__main__":
    main()
