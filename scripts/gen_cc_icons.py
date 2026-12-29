#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
"""生成控制中心自绘图标（原创几何图形，4x 超采样抗锯齿）。

用法：python3 gen_cc_icons.py <输出目录>
"""
import math
import os
import sys

from PIL import Image, ImageDraw

S = 4          # 超采样倍数
SIZE = 96      # 最终尺寸
C = SIZE * S

BG = (23, 32, 56, 255)       # 深蓝圆底
FG = (238, 244, 255, 255)    # 主前景
ACC = (255, 122, 69, 255)    # 橙色强调


def canvas():
    img = Image.new("RGBA", (C, C), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse([0, 0, C - 1, C - 1], fill=BG)
    return img, d


def w(px):
    """线条宽度（按 256 基准换算）"""
    return max(2, int(px * C / 256))


def save(img, out, name):
    img.resize((SIZE, SIZE), Image.LANCZOS).save(os.path.join(out, name + ".png"))


def moon():
    img, d = canvas()
    d.ellipse([w(56), w(46), C - w(56), C - w(46)], fill=FG)
    d.ellipse([w(96), w(30), C - w(20), C - w(64)], fill=BG)
    return img


def pin():
    img, d = canvas()
    cx, r = C // 2, w(74)
    d.ellipse([cx - r, w(36), cx + r, w(36) + 2 * r], fill=FG)
    d.polygon([(cx - w(52), w(150)), (cx + w(52), w(150)), (cx, w(206))], fill=FG)
    d.ellipse([cx - w(26), w(84), cx + w(26), w(136)], fill=BG)
    return img


def plane():
    img, d = canvas()
    d.polygon([(w(128), w(44)), (w(150), w(120)), (w(204), w(152)), (w(204), w(176)),
               (w(150), w(166)), (w(144), w(202)), (w(168), w(220)), (w(168), w(238)),
               (w(128), w(228)), (w(88), w(238)), (w(88), w(220)), (w(112), w(202)),
               (w(106), w(166)), (w(52), w(176)), (w(52), w(152)), (w(106), w(120))], fill=FG)
    return img


def cast():
    img, d = canvas()
    d.rounded_rectangle([w(40), w(64), w(150), w(146)], radius=w(14), outline=FG, width=w(12))
    d.rounded_rectangle([w(106), w(112), w(216), w(194)], radius=w(14), outline=ACC, width=w(12))
    return img


def battery():
    img, d = canvas()
    d.rounded_rectangle([w(36), w(78), w(196), w(178)], radius=w(18), outline=FG, width=w(12))
    d.rectangle([w(202), w(106), w(216), w(150)], fill=FG)
    d.rectangle([w(58), w(100), w(128), w(156)], fill=ACC)
    return img


def eye():
    img, d = canvas()
    d.arc([w(28), w(58), C - w(28), w(198)], 180, 360, fill=FG, width=w(12))
    d.arc([w(28), w(58), C - w(28), w(198)], 0, 180, fill=FG, width=w(12))
    d.ellipse([w(106), w(96), w(150), w(140)], fill=ACC)
    return img


def dark():
    img, d = canvas()
    d.ellipse([w(52), w(60), w(180), w(188)], outline=FG, width=w(12))
    d.ellipse([w(112), w(60), w(216), w(188)], fill=BG)
    d.ellipse([w(112), w(60), w(216), w(188)], outline=ACC, width=w(12))
    return img


def sound():
    img, d = canvas()
    heights = [26, 52, 84, 118, 84, 52, 26]
    n = len(heights)
    step = (C - 2 * w(66)) / (n - 1)
    for i, h in enumerate(heights):
        x = w(66) + i * step
        d.line([(x, C // 2 - h / 2), (x, C // 2 + h / 2)], fill=FG, width=w(12))
    return img


def stopwatch():
    img, d = canvas()
    cx = cy = C // 2
    r = w(84)
    d.ellipse([cx - r, cy - r + w(12), cx + r, cy + r + w(12)], outline=FG, width=w(12))
    d.line([(cx, cy - w(40)), (cx, cy)], fill=ACC, width=w(12))
    d.line([(cx, w(36)), (cx, w(58))], fill=FG, width=w(14))
    return img


def calc():
    img, d = canvas()
    d.rounded_rectangle([w(62), w(38), w(194), w(218)], radius=w(16), outline=FG, width=w(11))
    d.rectangle([w(80), w(56), w(176), w(92)], fill=FG)
    for r in range(3):
        for c in range(3):
            x = w(84) + c * w(38)
            y = w(112) + r * w(34)
            d.ellipse([x, y, x + w(18), y + w(18)], fill=ACC if r == 2 and c == 2 else FG)
    return img


def note():
    img, d = canvas()
    d.rounded_rectangle([w(48), w(38), w(180), w(200)], radius=w(14), outline=FG, width=w(11))
    for i, y in enumerate((w(78), w(112), w(146))):
        d.line([(w(72), y), (w(156), y)], fill=FG, width=w(9))
    d.line([(w(150), w(170)), (w(206), w(114))], fill=ACC, width=w(14))
    return img


def rec():
    img, d = canvas()
    d.rounded_rectangle([w(40), w(76), w(168), w(176)], radius=w(18), outline=FG, width=w(12))
    d.polygon([(w(172), w(104)), (w(216), w(76)), (w(216), w(176)), (w(172), w(148))], fill=FG)
    d.ellipse([w(62), w(98), w(88), w(124)], fill=ACC)
    return img


def share():
    img, d = canvas()
    d.rounded_rectangle([w(34), w(96), w(122), w(170)], radius=w(10), outline=FG, width=w(11))
    d.rounded_rectangle([w(134), w(60), w(222), w(134)], radius=w(10), outline=ACC, width=w(11))
    d.line([(w(96), w(150)), (w(160), w(104))], fill=ACC, width=w(9))
    return img


def shot():
    img, d = canvas()
    for pts in ([(40, 80), (40, 40), (80, 40)], [(216, 80), (216, 40), (176, 40)],
                [(40, 176), (40, 216), (80, 216)], [(216, 176), (216, 216), (176, 216)]):
        d.line(pts, fill=FG, width=w(14))
    d.ellipse([w(100), w(100), w(156), w(156)], outline=ACC, width=w(12))
    return img


def sip():
    img, d = canvas()
    d.rounded_rectangle([w(44), w(62), w(212), w(194)], radius=w(12), fill=None, outline=FG,
                        width=w(10))
    for x in range(w(58), w(204), w(24)):
        d.line([(x, w(72)), (x, w(78))], fill=FG, width=w(6))
        d.line([(x, w(178)), (x, w(184))], fill=FG, width=w(6))
    for y in range(w(72), w(186), w(24)):
        d.line([(w(50), y), (w(56), y)], fill=FG, width=w(6))
        d.line([(w(200), y), (w(206), y)], fill=FG, width=w(6))
    d.ellipse([w(104), w(110), w(152), w(158)], fill=ACC)
    return img


def wifi():
    img, d = canvas()
    cx, cy = C // 2, w(176)
    for r in (w(120), w(84), w(48)):
        d.arc([cx - r, cy - r, cx + r, cy + r], 200, 340, fill=FG, width=w(12))
    d.ellipse([cx - w(16), cy - w(16), cx + w(16), cy + w(16)], fill=ACC)
    return img


def timer_clock():
    img, d = canvas()
    cx = cy = C // 2
    r = w(76)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=FG, width=w(12))
    d.line([(cx, cy), (cx, cy - w(46))], fill=ACC, width=w(12))
    d.line([(cx, cy), (cx + w(34), cy + w(22))], fill=ACC, width=w(12))
    return img


def grid_icon():
    img, d = canvas()
    for (x, y) in ((w(46), w(46)), (w(140), w(46)), (w(46), w(140)), (w(140), w(140))):
        d.rounded_rectangle([x, y, x + w(70), y + w(70)], radius=w(14), fill=FG)
    d.rounded_rectangle([w(140), w(140), w(210), w(210)], radius=w(14), fill=ACC)
    return img


def menu_icon():
    img, d = canvas()
    for i, y in enumerate((w(76), w(128), w(180))):
        d.rounded_rectangle([w(56), y - w(11), w(200), y + w(11)],
                            radius=w(11), fill=ACC if i == 1 else FG)
    return img


ICONS = {
    "dnd": moon, "location": pin, "airplane": plane, "cast": cast, "battery": battery,
    "eye": eye, "dark": dark, "recorder": sound, "stopwatch": stopwatch, "calc": calc,
    "note": note, "screenrec": rec, "keyshare": share, "screenshot": shot,
    "area": sip, "hotspot": wifi, "clock": timer_clock, "cc": grid_icon, "menu": menu_icon,
}


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    os.makedirs(out, exist_ok=True)
    for name, fn in ICONS.items():
        save(fn(), out, name)
    print("icons:", len(ICONS), "->", out)


if __name__ == "__main__":
    main()
