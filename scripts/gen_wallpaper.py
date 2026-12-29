#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
"""Avery OS 默认壁纸生成器（纯原创绘制，不使用任何第三方素材）。

深蓝→紫的径向渐变上，中央是一枚玻璃棱镜质感的 A 字标：
两条腿 + 横杠构成 A 形，内部切成多层三角切面，棱线自带发光，
右后方再叠一层半透明的 A 作为折射残影；右上角一束光从棱线交点射出。

用法：python3 gen_wallpaper.py 输出.png [宽] [高]
"""
import math
import random
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SEED = 20261229


def gradient(w, h):
    yy, xx = np.mgrid[0:h, 0:w]
    xn, yn = xx / w, yy / h

    c_deep = np.array([6, 10, 40], float)
    c_mid = np.array([58, 30, 150], float)
    c_hi = np.array([126, 86, 210], float)
    t = np.clip(xn * 0.55 + (1 - yn) * 0.55, 0, 1)[..., None]
    base = (c_deep * (1 - t) + c_mid * t) * 0.82
    # 右上更强的紫白
    t2 = np.clip((xn * 0.95 + (1 - yn) * 0.95) - 0.72, 0, 1)[..., None] / 0.28
    base = base * (1 - t2) + c_hi * t2 * 0.92

    # 右上一团柔光
    d = np.sqrt((xx - w * 0.86) ** 2 + (yy - h * 0.10) ** 2) / (max(w, h) * 0.58)
    base += np.clip(1 - d, 0, 1)[..., None] ** 2.6 * np.array([92, 74, 148])

    # 左下压暗
    d3 = np.sqrt((xx - w * 0.10) ** 2 + (yy - h * 1.02) ** 2) / (max(w, h) * 0.80)
    base -= np.clip(1 - d3, 0, 1)[..., None] ** 2.0 * np.array([10, 12, 30])

    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB")


def geometry(w, h):
    """返回 A 的两条腿与横杠的四边形顶点，以及关键点。"""
    cx = w * 0.46
    top = h * 0.13
    base = h * 0.87
    half = h * 0.355
    sw = h * 0.098            # 笔画宽度
    bar_y = h * 0.615
    bar_h = sw * 0.95

    def leg(sign):
        # 中心线：顶点 → 脚点；按水平方向给宽度
        apex_in = cx + sign * sw * 0.62
        foot_out = cx + sign * (half + sw * 0.5)
        foot_in = cx + sign * (half - sw * 0.5)
        apex_out = cx
        return [(apex_out, top), (foot_out, base),
                (foot_in, base), (apex_in, top + sw * 1.5)]

    def y_to_x(y, outer=True):
        k = (y - top) / (base - top)
        edge = half * k
        return edge

    lw = leg(-1)
    rw = leg(1)
    # 横杠：梯形，左右边分别贴两腿内沿
    y0, y1 = bar_y, bar_y + bar_h
    k0 = (y0 - top) / (base - top)
    k1 = (y1 - top) / (base - top)
    xl0 = cx - (half * k0 - sw * 0.5)
    xr0 = cx + (half * k0 - sw * 0.5)
    xl1 = cx - (half * k1 - sw * 0.5)
    xr1 = cx + (half * k1 - sw * 0.5)
    bar = [(xl0, y0), (xr0, y0), (xr1, y1), (xl1, y1)]
    return [lw, rw, bar], (cx, top, base, half, sw, bar_y, bar_h)


def draw_a(size, quads, glow, alpha_scale=1.0, offset=(0, 0)):
    """画一层 A：切面 + 棱线。"""
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    ox, oy = offset
    for q in quads:
        q = [(x + ox, y + oy) for x, y in q]
        a, b, c, e = q
        # 四边形一刀切成两个三角面，透明度不同 → 玻璃切面
        d.polygon([a, b, c], fill=(150, 196, 255, int(58 * alpha_scale)))
        d.polygon([a, c, e], fill=(96, 150, 240, int(74 * alpha_scale)))
        # 再切一刀，加强棱面感
        m1 = ((a[0] + c[0]) / 2, (a[1] + c[1]) / 2)
        m2 = ((b[0] + e[0]) / 2, (b[1] + e[1]) / 2)
        d.polygon([b, m1, m2], fill=(206, 228, 255, int(46 * alpha_scale)))
        d.polygon([e, m1, m2], fill=(60, 108, 210, int(52 * alpha_scale)))
        d.line([m1, m2], fill=(180, 215, 255, int(60 * alpha_scale)), width=2)
    if glow:
        halo = layer.filter(ImageFilter.GaussianBlur(10))
        layer = Image.alpha_composite(halo, layer)
    return layer


def edges_layer(size, quads, alpha=210, width=3, offset=(0, 0)):
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for q in quads:
        q = [(x + offset[0], y + offset[1]) for x, y in q]
        d.line(q + [q[0]], fill=(232, 242, 255, alpha), width=width,
               joint="curve")
    return layer


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "wall.png"
    w = int(sys.argv[2]) if len(sys.argv) > 2 else 1920
    h = int(sys.argv[3]) if len(sys.argv) > 3 else 1080
    random.seed(SEED)

    img = gradient(w, h).convert("RGBA")

    # ---- 背景几何细线 + 小三角（右侧，极淡）----
    net = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    nd = ImageDraw.Draw(net)
    for _ in range(30):
        x0 = random.uniform(w * 0.45, w * 1.03)
        y0 = random.uniform(h * 0.10, h * 0.98)
        nd.line([(x0, y0), (x0 + random.uniform(-w * 0.2, w * 0.2),
                           y0 + random.uniform(-h * 0.2, h * 0.2))],
                fill=(160, 195, 255, random.randint(8, 30)), width=1)
    for _ in range(22):
        cx0 = random.uniform(w * 0.55, w * 1.02)
        cy0 = random.uniform(h * 0.15, h * 0.98)
        s = random.uniform(w * 0.004, w * 0.016)
        nd.polygon([(cx0, cy0 - s), (cx0 + s * 0.9, cy0 + s * 0.75),
                    (cx0 - s * 0.9, cy0 + s * 0.75)],
                   outline=(175, 210, 255, random.randint(10, 34)))
    img = Image.alpha_composite(img, net)

    quads, (cx, top, base, half, sw, bar_y, bar_h) = geometry(w, h)

    # ---- 折射残影：右后偏移的半透明 A ----
    ghost = draw_a((w, h), quads, glow=False, alpha_scale=0.45,
                   offset=(int(h * 0.055), int(-h * 0.012)))
    ghost = ghost.filter(ImageFilter.GaussianBlur(1.2))
    img = Image.alpha_composite(img, ghost)

    # ---- 主体的发光棱线光晕 ----
    halo = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    he = edges_layer((w, h), quads, alpha=170, width=int(h * 0.009))
    halo = Image.alpha_composite(halo, he).filter(ImageFilter.GaussianBlur(h * 0.011))
    img = Image.alpha_composite(img, halo)

    # ---- 玻璃主体 ----
    body = draw_a((w, h), quads, glow=True)
    img = Image.alpha_composite(img, body)

    # ---- 棱线本体 ----
    img = Image.alpha_composite(img, edges_layer((w, h), quads, alpha=225,
                                                width=max(2, int(h * 0.0026))))

    # ---- 棱线交点处的星芒 + 向右上的光束 ----
    sx, sy = cx + sw * 0.15, bar_y - h * 0.005
    beam = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    bd = ImageDraw.Draw(beam)
    for i in range(11):
        ang = math.radians(-34 + i * 1.9)
        ln = w * random.uniform(0.34, 0.58)
        bd.line([(sx, sy), (sx + math.cos(ang) * ln, sy + math.sin(ang) * ln)],
                fill=(255, 249, 235, random.randint(26, 56)),
                width=max(2, int(h * 0.002)))
    # 四向短星芒
    for ang in (0, 90, 180, 270, 45, 135, 225, 315):
        a = math.radians(ang)
        ln = h * (0.09 if ang % 90 == 0 else 0.05)
        bd.line([(sx, sy), (sx + math.cos(a) * ln, sy + math.sin(a) * ln)],
                fill=(255, 252, 245, 210), width=max(2, int(h * 0.0022)))
    beam = beam.filter(ImageFilter.GaussianBlur(h * 0.005))
    img = Image.alpha_composite(img, beam)

    star = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(star)
    for k in range(7):
        rr = h * 0.030 * (1 - k / 9)
        sd.ellipse([sx - rr, sy - rr, sx + rr, sy + rr],
                   fill=(255, 250, 240, 12 + k * 6))
    star = star.filter(ImageFilter.GaussianBlur(h * 0.004))
    img = Image.alpha_composite(img, star)

    # ---- 底部暗角（任务栏与桌面图标更好读）----
    vig = Image.new("L", (w, h), 0)
    ImageDraw.Draw(vig).rectangle([0, int(h * 0.88), w, h], fill=60)
    vig = vig.filter(ImageFilter.GaussianBlur(h * 0.045))
    dark = Image.new("RGBA", (w, h), (3, 6, 20, 255))
    dark.putalpha(vig)
    img = Image.alpha_composite(img, dark)

    img.convert("RGB").save(out, quality=95)
    print("wallpaper:", out, img.size)


if __name__ == "__main__":
    main()
