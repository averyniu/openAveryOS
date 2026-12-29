#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
"""Avery 输入法设置 —— 候选词数量、简繁、云拼音、模糊音、词库导入（本地词库）"""
import os, subprocess, shutil
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

CONF_DIR = os.path.expanduser("~/.config/fcitx5/conf")
PINYIN = os.path.join(CONF_DIR, "pinyin.conf")
DICT_DIR = os.path.expanduser("~/.local/share/fcitx5/pinyin")
USER_DICT = os.path.join(DICT_DIR, "user.dict")
BUILTIN = "/usr/share/avery/dict/industry.txt"


def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)


def read_conf():
    d = {"PageSize": "7", "CloudPinyinEnabled": "False", "FuzzyEnabled": "True", "ShuangpinProfile": ""}
    if os.path.exists(PINYIN):
        for line in open(PINYIN, encoding="utf-8", errors="ignore"):
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                d[k.strip()] = v.strip()
    return d


def write_conf(d):
    os.makedirs(CONF_DIR, exist_ok=True)
    with open(PINYIN, "w", encoding="utf-8") as f:
        f.write("[Behavior]\n")
        f.write("PageSize=%s\n" % d.get("PageSize", "7"))
        f.write("CloudPinyinEnabled=%s\n" % d.get("CloudPinyinEnabled", "False"))
        f.write("FuzzyEnabled=%s\n" % d.get("FuzzyEnabled", "True"))
    sh("fcitx5-remote -r >/dev/null 2>&1; (pkill -x fcitx5; sleep 1; nohup fcitx5 -d >/dev/null 2>&1 &) 2>/dev/null")


def dict_lines():
    if not os.path.exists(USER_DICT):
        return 0
    try:
        return sum(1 for _ in open(USER_DICT, encoding="utf-8", errors="ignore"))
    except Exception:
        return 0


class Win(Gtk.Window):
    def __init__(self):
        super().__init__(title="输入法与词库 · openAveryOS 7")
        self.set_default_size(680, 560)
        self.c = read_conf()
        self.build()

    def build(self):
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        outer.set_margin_start(18)
        outer.set_margin_end(18)
        outer.set_margin_top(18)
        outer.set_margin_bottom(18)
        self.add(outer)

        t = Gtk.Label()
        t.set_markup("<big><b>输入法设置</b></big>\n<span size='small'>拼音输入 · 本地词库，打字不联网</span>")
        t.set_xalign(0)
        outer.pack_start(t, False, False, 0)

        grid = Gtk.Grid(column_spacing=14, row_spacing=12)
        outer.pack_start(grid, False, False, 0)

        r = 0
        grid.attach(Gtk.Label(label="每页候选词数量", xalign=0), 0, r, 1, 1)
        self.spin = Gtk.SpinButton.new_with_range(3, 9, 1)
        self.spin.set_value(int(self.c.get("PageSize", "7") or 7))
        grid.attach(self.spin, 1, r, 1, 1); r += 1

        grid.attach(Gtk.Label(label="云拼音（需联网，默认关闭）", xalign=0), 0, r, 1, 1)
        self.cloud = Gtk.Switch()
        self.cloud.set_active(self.c.get("CloudPinyinEnabled", "False") == "True")
        grid.attach(self.cloud, 1, r, 1, 1); r += 1

        grid.attach(Gtk.Label(label="模糊音（z=zh / c=ch / s=sh）", xalign=0), 0, r, 1, 1)
        self.fuzzy = Gtk.Switch()
        self.fuzzy.set_active(self.c.get("FuzzyEnabled", "True") == "True")
        grid.attach(self.fuzzy, 1, r, 1, 1); r += 1

        grid.attach(Gtk.Label(label="当前词库条目", xalign=0), 0, r, 1, 1)
        grid.attach(Gtk.Label(label="%d 条（用户词库）" % dict_lines(), xalign=0), 1, r, 1, 1); r += 1

        btns = Gtk.Box(spacing=8)
        outer.pack_start(btns, False, False, 0)
        b1 = Gtk.Button.new_with_label("保存设置")
        b1.connect("clicked", self.save)
        b2 = Gtk.Button.new_with_label("导入词库文件（.txt，每行一个词）")
        b2.connect("clicked", self.import_dict)
        b3 = Gtk.Button.new_with_label("导入行业常用词库")
        b3.connect("clicked", self.import_builtin)
        for b in (b1, b2, b3):
            btns.pack_start(b, False, False, 0)

        self.log = Gtk.TextView()
        self.log.set_editable(False)
        self.log.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        sw = Gtk.ScrolledWindow()
        sw.set_margin_start(2)
        sw.set_margin_end(2)
        sw.set_margin_top(2)
        sw.set_margin_bottom(2)
        sw.add(self.log)
        outer.pack_start(sw, True, True, 0)

        hint = Gtk.Label()
        hint.set_markup("<span size='small'>切换输入法：Ctrl+空格　·　中英切换：Shift　·　候选翻页：- / =</span>")
        hint.set_xalign(0)
        outer.pack_start(hint, False, False, 0)
        self.say("输入法守护：fcitx5。词库导入后立即生效，无需重启。")

    def say(self, s):
        buf = self.log.get_buffer()
        buf.insert(buf.get_end_iter(), s + "\n")

    def save(self, *_):
        self.c["PageSize"] = str(int(self.spin.get_value()))
        self.c["CloudPinyinEnabled"] = "True" if self.cloud.get_active() else "False"
        self.c["FuzzyEnabled"] = "True" if self.fuzzy.get_active() else "False"
        write_conf(self.c)
        self.say("✓ 已保存：候选 %s 个／云拼音 %s／模糊音 %s" % (
            self.c["PageSize"], "开" if self.cloud.get_active() else "关",
            "开" if self.fuzzy.get_active() else "关"))

    def _append(self, path):
        os.makedirs(DICT_DIR, exist_ok=True)
        n = 0
        with open(USER_DICT, "a", encoding="utf-8") as out:
            for line in open(path, encoding="utf-8", errors="ignore"):
                w = line.strip()
                if w and not w.startswith("#"):
                    out.write("0\t0\t%s\n" % w)
                    n += 1
        sh("fcitx5-remote -r >/dev/null 2>&1")
        self.say("✓ 已导入 %d 条词（文件：%s）" % (n, path))

    def import_dict(self, *_):
        d = Gtk.FileChooserDialog(title="选择词库", parent=self, action=Gtk.FileChooserAction.OPEN)
        d.add_buttons("取消", Gtk.ResponseType.CANCEL, "导入", Gtk.ResponseType.OK)
        if d.run() == Gtk.ResponseType.OK:
            self._append(d.get_filename())
        d.destroy()

    def import_builtin(self, *_):
        if os.path.exists(BUILTIN):
            self._append(BUILTIN)
        else:
            self.say("✗ 内置词库不存在：%s" % BUILTIN)


if __name__ == "__main__":
    w = Win(); w.show_all(); Gtk.main()
