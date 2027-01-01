#!/usr/bin/env python3
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
# 生成 openAveryOS 自研图标集（128x128 PNG，与品牌 avery.png 同一视觉语言：
# 深蓝圆角底 + 彩色几何图形）。同时修复历史上被误加文本版权头、损坏的 4 张 PNG。
#
# 用法：python3 scripts/gen-icons.py
# 输出：src/usr/share/icons/avery/*.png
#       src/usr/share/icons/hicolor/{48x48,64x64,128x128}/apps/*.png
#       src/art/avery-icon.png
import os
import sys
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AVERY_DIR = os.path.join(ROOT, "src/usr/share/icons/avery")
HICOLOR = os.path.join(ROOT, "src/usr/share/icons/hicolor")
ART = os.path.join(ROOT, "src/art")

S = 128
BG = (20, 29, 58, 255)
BORDER = (62, 78, 126, 255)
WHITE = (240, 244, 255, 255)
RED = (239, 83, 80, 255)
ORANGE = (255, 167, 38, 255)
AMBER = (255, 202, 40, 255)
GREEN = (76, 209, 132, 255)
TEAL = (64, 205, 205, 255)
CYAN = (86, 188, 255, 255)
BLUE = (96, 140, 255, 255)
PURPLE = (179, 136, 255, 255)
PINK = (244, 114, 182, 255)
LIME = (163, 230, 53, 255)

FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
FALLBACK_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def font(size):
    for p in (FONT, FALLBACK_FONT):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def base(accent):
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((4, 4, S - 4, S - 4), radius=26, fill=BG, outline=BORDER, width=3)
    # 顶部细高光，增强层次
    d.rounded_rectangle((10, 10, S - 10, 34), radius=12, fill=(255, 255, 255, 12))
    d.ellipse((14, S - 30, 34, S - 10), fill=accent)
    return im, d


def glyph(d, kind, c):
    """在 128x128 画布上画一个几何图形。"""
    if kind == "grid":                       # 启动器 / 工作区
        for x, y in ((32, 32), (72, 32), (32, 72), (72, 72)):
            d.rounded_rectangle((x, y, x + 24, y + 24), radius=6, fill=c)
    elif kind == "search":                   # 搜索
        d.ellipse((28, 24, 84, 80), outline=c, width=9)
        d.line((78, 74, 102, 100), fill=c, width=11)
    elif kind == "ai":                       # AI 火花
        d.polygon([(64, 18), (74, 52), (108, 64), (74, 76), (64, 110),
                   (54, 76), (20, 64), (54, 52)], fill=c)
        d.ellipse((58, 58, 70, 70), fill=WHITE)
    elif kind == "settings":                 # 设置滑杆
        for y, x in ((40, 44), (64, 84), (88, 56)):
            d.line((28, y, 100, y), fill=(120, 140, 190, 255), width=6)
            d.ellipse((x - 11, y - 11, x + 11, y + 11), fill=c)
    elif kind == "toolbox":                  # 工具箱
        d.rounded_rectangle((22, 48, 106, 100), radius=10, fill=c)
        d.rounded_rectangle((48, 32, 80, 54), radius=6, outline=c, width=8)
        d.line((22, 70, 106, 70), fill=BG, width=5)
        d.rounded_rectangle((56, 62, 72, 80), radius=4, fill=BG)
    elif kind == "whiteboard":               # 画板 + 笔
        d.rounded_rectangle((22, 24, 86, 92), radius=8, outline=c, width=7)
        d.line((38, 72, 52, 50, 64, 66, 76, 40), fill=c, width=6, joint="curve")
        d.line((78, 86, 104, 44), fill=ORANGE, width=10)
        d.polygon([(72, 96), (82, 78), (94, 90)], fill=WHITE)
    elif kind == "control":                  # 控制中心
        for i, y in enumerate((36, 64, 92)):
            d.rounded_rectangle((24, y - 7, 104, y + 7), radius=7,
                                fill=(60, 76, 120, 255))
            d.rounded_rectangle((24, y - 7, 60 + i * 16, y + 7), radius=7, fill=c)
            d.ellipse((60 + i * 16 - 9, y - 9, 60 + i * 16 + 9, y + 9), fill=WHITE)
    elif kind == "compat":                   # 兼容层：叠层
        for dy, col in ((0, PURPLE), (16, CYAN), (32, GREEN)):
            d.rounded_rectangle((26, 24 + dy, 102, 62 + dy), radius=8,
                                fill=col, outline=BG, width=3)
    elif kind == "wine":                     # 酒杯
        d.polygon([(40, 24), (88, 24), (82, 64), (64, 76), (46, 64)], fill=c)
        d.line((64, 76, 64, 100), fill=c, width=8)
        d.line((44, 102, 84, 102), fill=c, width=8)
    elif kind == "lock":                     # 锁屏
        d.arc((42, 22, 86, 68), 180, 360, fill=c, width=9)
        d.rounded_rectangle((32, 54, 96, 104), radius=12, fill=c)
        d.ellipse((58, 68, 70, 80), fill=BG)
        d.rectangle((61, 76, 67, 92), fill=BG)
    elif kind == "taskmgr":                  # 任务管理
        for x, h in ((30, 34), (56, 62), (82, 46)):
            d.rounded_rectangle((x, 100 - h, x + 18, 100), radius=4, fill=c)
    elif kind == "wallpaper":                # 壁纸
        d.rounded_rectangle((22, 30, 106, 96), radius=8, outline=c, width=7)
        d.polygon([(28, 92), (52, 56), (70, 78), (86, 62), (100, 92)], fill=c)
        d.ellipse((76, 42, 90, 56), fill=AMBER)
    elif kind == "patch":                    # 补丁
        d.rounded_rectangle((28, 28, 80, 80), radius=10, fill=c)
        d.ellipse((74, 44, 100, 70), fill=BG)
        d.rectangle((64, 55, 100, 61), fill=BG)
        d.ellipse((92, 90, 108, 106), fill=AMBER)
    elif kind == "clean":                    # 清理
        d.line((38, 96, 74, 36), fill=(180, 150, 110, 255), width=9)
        d.polygon([(68, 24), (102, 34), (86, 68), (62, 56)], fill=c)
    elif kind == "boost":                    # 加速
        d.polygon([(72, 16), (36, 70), (62, 70), (52, 112),
                   (96, 54), (68, 54)], fill=c)
    elif kind == "hw":                       # 硬件信息
        d.rounded_rectangle((34, 34, 94, 94), radius=8, fill=c)
        d.rounded_rectangle((48, 48, 80, 80), radius=4, fill=BG)
        for x in (46, 62, 78):
            d.line((x, 20, x, 34), fill=c, width=6)
            d.line((x, 94, x, 108), fill=c, width=6)
            d.line((20, x, 34, x), fill=c, width=6)
            d.line((94, x, 108, x), fill=c, width=6)
    elif kind == "folder":                   # 整理
        d.rounded_rectangle((22, 42, 106, 98), radius=10, fill=c)
        d.polygon([(22, 46), (22, 32), (56, 32), (66, 42)], fill=c)
    elif kind == "menu":                     # 快捷菜单
        for y in (36, 64, 92):
            d.ellipse((28, y - 8, 44, y + 8), fill=c)
            d.rounded_rectangle((54, y - 6, 102, y + 6), radius=6, fill=c)
    elif kind == "shield":                   # 权限
        d.polygon([(64, 18), (104, 36), (98, 78), (64, 108),
                   (30, 78), (24, 36)], fill=c)
        d.line((46, 64, 60, 78, 84, 48), fill=BG, width=8, joint="curve")
    elif kind == "trash":                    # 卸载
        d.line((42, 36, 86, 36), fill=c, width=8)
        d.polygon([(36, 42), (92, 42), (86, 104), (42, 104)], fill=c)
        d.line((52, 56, 52, 90), fill=BG, width=5)
        d.line((76, 56, 76, 90), fill=BG, width=5)
    elif kind == "terminal":                 # AI 终端
        d.rounded_rectangle((20, 28, 108, 100), radius=10, outline=c, width=7)
        d.line((36, 52, 50, 64, 36, 76), fill=c, width=7, joint="curve")
        d.line((58, 76, 88, 76), fill=c, width=7)
    elif kind == "text":                     # 文字 / 索引
        d.rounded_rectangle((32, 20, 96, 108), radius=8, outline=c, width=7)
        for y in (44, 62, 80):
            d.line((44, y, 84, y), fill=c, width=6)
    elif kind == "monitor":                  # 计算机
        d.rounded_rectangle((20, 28, 108, 88), radius=8, outline=c, width=7)
        d.line((64, 88, 64, 104), fill=c, width=7)
        d.line((42, 104, 86, 104), fill=c, width=7)
    elif kind == "hammer":                   # 锻造
        d.line((36, 100, 84, 44), fill=(196, 156, 108, 255), width=11)
        d.polygon([(66, 22), (104, 34), (96, 56), (58, 44)], fill=c)
    elif kind == "stop":                     # 结束进程
        d.ellipse((24, 24, 104, 104), outline=c, width=9)
        d.line((48, 48, 80, 80), fill=c, width=10)
        d.line((80, 48, 48, 80), fill=c, width=10)
    elif kind == "keyboard":                 # 快捷键
        d.rounded_rectangle((18, 40, 110, 92), radius=8, fill=c)
        for x in (32, 50, 68, 86):
            d.rounded_rectangle((x, 52, x + 12, 62), radius=2, fill=BG)
        d.rounded_rectangle((42, 72, 86, 82), radius=2, fill=BG)
    elif kind == "ime":                      # 输入法
        d.text((64, 62), "中", font=font(66), fill=c, anchor="mm")
    else:
        d.text((64, 64), kind[:2].upper(), font=font(50), fill=c, anchor="mm")


# 图标名 -> (颜色, 图形)
ICONS = {
    "avery-dock": (RED, "grid"),
    "avery-search": (CYAN, "search"),
    "avery-ai": (PURPLE, "ai"),
    "avery-settings": (BLUE, "settings"),
    "avery-toolbox": (GREEN, "toolbox"),
    "avery-whiteboard": (TEAL, "whiteboard"),
    "avery-control-center": (AMBER, "control"),
    "avery-compat": (PURPLE, "compat"),
    "avery-wine": (PINK, "wine"),
    "avery-lockscreen": (BLUE, "lock"),
    "avery-taskmgr": (RED, "taskmgr"),
    "avery-wallpaper": (PINK, "wallpaper"),
    "avery-ws": (CYAN, "grid"),
    "avery-patch": (LIME, "patch"),
    "avery-clean-gui": (TEAL, "clean"),
    "avery-boost-gui": (AMBER, "boost"),
    "avery-hwinfo": (GREEN, "hw"),
    "avery-organize": (TEAL, "folder"),
    "avery-quickmenu": (PURPLE, "menu"),
    "avery-shortcuts": (BLUE, "keyboard"),
    "avery-uninstall": (RED, "trash"),
    "avery-permctl": (GREEN, "shield"),
    "avery-forge": (ORANGE, "hammer"),
    "avery-kill": (RED, "stop"),
    "avery-computer": (BLUE, "monitor"),
    "avery-index": (CYAN, "text"),
    "avery-ime": (ORANGE, "ime"),
    "avery-wine-gui": (PINK, "wine"),
}


def save_png(im, path, size):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if size != S:
        im = im.resize((size, size), Image.LANCZOS)
    im.save(path, "PNG", optimize=True)


def main():
    # 1) 品牌图标：以有效的 hicolor/128x128/apps/avery.png 为准，修复 art/avery-icon.png
    brand = os.path.join(HICOLOR, "128x128/apps/avery.png")
    if os.path.isfile(brand):
        try:
            b = Image.open(brand).convert("RGBA")
            save_png(b, os.path.join(ART, "avery-icon.png"), 128)
            print("修复 art/avery-icon.png")
        except Exception as e:
            print("警告：品牌图标读取失败：%s" % e, file=sys.stderr)

    # 2) 生成整套自研图标
    for name, (color, kind) in ICONS.items():
        im, d = base(color)
        glyph(d, kind, color)
        save_png(im, os.path.join(AVERY_DIR, name + ".png"), 128)
        for sz in (48, 64, 128):
            save_png(im, os.path.join(HICOLOR, "%dx%d/apps" % (sz, sz), name + ".png"), sz)
    print("生成 %d 个自研图标（/usr/share/icons/avery + hicolor 48/64/128）" % len(ICONS))


if __name__ == "__main__":
    main()
