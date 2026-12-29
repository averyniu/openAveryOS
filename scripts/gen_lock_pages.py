#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
"""用新壁纸生成六张锁屏整页图（压暗壁纸 + 品牌/时钟/日期/提示）。

用法：python3 gen_lock_pages.py 壁纸.png 输出目录
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FB = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
FR = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"

PAGES = {
    # 文件名: (提示文案, 提示颜色)
    "nopw":   ("没有密码 · 按回车进入", (232, 236, 246)),
    "pw":     ("请输入密码 · 回车确认", (232, 236, 246)),
    "dots":   ("● ● ● ", (232, 236, 246)),
    "wrong":  ("密码不对 · 再试一次", (255, 138, 128)),
    "cool":   ("尝试次数过多 · 请稍等 30 秒", (255, 184, 120)),
    "authed": ("欢迎回来", (232, 236, 246)),
}


def build(wall, w=1920, h=1080):
    bg = Image.open(wall).convert("RGB").resize((w, h), Image.LANCZOS)
    # 压暗 + 轻微降低饱和，让白字更清楚
    dark = Image.new("RGB", (w, h), (6, 8, 20))
    bg = Image.blend(bg, dark, 0.62)
    bg = bg.filter(ImageFilter.GaussianBlur(w * 0.0012))
    return bg


def draw_page(bg, hint, color):
    w, h = bg.size
    img = bg.copy()
    d = ImageDraw.Draw(img)
    f_brand = ImageFont.truetype(FB, int(h * 0.030))
    f_clock = ImageFont.truetype(FB, int(h * 0.245))
    f_date = ImageFont.truetype(FR, int(h * 0.042))
    f_hint = ImageFont.truetype(FR, int(h * 0.038))

    def center(txt, font, y, fill):
        box = d.textbbox((0, 0), txt, font=font)
        d.text(((w - (box[2] - box[0])) / 2 - box[0], y), txt, font=font, fill=fill)

    center("openAveryOS 7  ·  Aurora", f_brand, int(h * 0.09), (150, 162, 190))
    center("07:06", f_clock, int(h * 0.26), (255, 255, 255))
    center("2026 年 12 月 29 日  星期二", f_date, int(h * 0.56), (206, 214, 232))
    center(hint, f_hint, int(h * 0.66), color)
    # 底部一行小字
    center("openAveryOS 7 · 自研桌面 · 长期支持", ImageFont.truetype(FR, int(h * 0.022)),
           int(h * 0.925), (120, 132, 158))
    return img


def main():
    wall = sys.argv[1]
    out = sys.argv[2]
    os.makedirs(out, exist_ok=True)
    bg = build(wall)
    for name, (hint, color) in PAGES.items():
        draw_page(bg, hint, color).save(os.path.join(out, "avery-lock-%s.jpg" % name),
                                       quality=92)
    print("lock pages:", len(PAGES), "->", out)


if __name__ == "__main__":
    main()
