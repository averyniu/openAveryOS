#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
"""Avery 输入法设置 —— 候选词数量、简繁、云拼音、模糊音、词库导入（本地词库）"""
import os, subprocess, shutil, sys, time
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


KI = ("PageSize", "CloudPinyinEnabled", "FuzzyEnabled")


def write_conf(d):
    """只改这三项，其它段落和用户自己的设置原样保留。

    旧版用 "w" 整文件重写 pinyin.conf，会把双拼方案、按键、云拼音源等一并抹掉。
    返回 True/False，界面据此显示真实结果。
    """
    os.makedirs(CONF_DIR, exist_ok=True)
    lines = []
    if os.path.exists(PINYIN):
        try:
            with open(PINYIN, encoding="utf-8", errors="ignore") as f:
                lines = f.read().splitlines()
        except Exception:
            lines = []
    want = {"PageSize": str(d.get("PageSize", "7")),
            "CloudPinyinEnabled": str(d.get("CloudPinyinEnabled", "False")),
            "FuzzyEnabled": str(d.get("FuzzyEnabled", "True"))}
    out, section, seen = [], "", set()
    for line in lines:
        st = line.strip()
        if st.startswith("[") and st.endswith("]"):
            section = st
            out.append(line)
            continue
        key = st.split("=", 1)[0].strip() if "=" in st else ""
        if section == "[Behavior]" and key in want:
            out.append("%s=%s" % (key, want[key]))
            seen.add(key)
        else:
            out.append(line)
    missing = [k for k in KI if k not in seen]
    if missing:
        # 没有 [Behavior] 段就补一个，缺的键追加进去
        if "[Behavior]" not in [l.strip() for l in out]:
            out.append("[Behavior]")
        out += ["%s=%s" % (k, want[k]) for k in missing]
    try:
        tmp = PINYIN + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write("\n".join(out).rstrip("\n") + "\n")
        os.replace(tmp, PINYIN)
    except Exception as e:
        return False, "写入 %s 失败：%s" % (PINYIN, e)
    if not shutil.which("fcitx5"):
        return False, "配置已写入，但系统里没有 fcitx5，输入法未重载"
    r = sh("fcitx5-remote -r >/dev/null 2>&1")
    if r.returncode != 0:
        # 重载失败时给一次重启机会，仍失败则如实返回
        sh("(pkill -x fcitx5; sleep 1; nohup fcitx5 -d >/dev/null 2>&1 &) 2>/dev/null")
        r2 = sh("fcitx5-remote -r >/dev/null 2>&1")
        if r2.returncode != 0:
            return False, "配置已写入，但 fcitx5 未接受重载（可能需要重新登录）"
    return True, ""


def dict_lines():
    if not os.path.exists(USER_DICT):
        return 0
    try:
        return sum(1 for _ in open(USER_DICT, encoding="utf-8", errors="ignore"))
    except Exception:
        return 0


def append_dict(path):
    """导入并去重；供 GUI 与 OOBE 的 --import-industry 共同使用。"""
    os.makedirs(DICT_DIR, exist_ok=True)
    existing = set()
    if os.path.exists(USER_DICT):
        for line in open(USER_DICT, encoding="utf-8", errors="ignore"):
            parts = line.rstrip("\n").split("\t")
            if parts:
                existing.add(parts[-1].strip())
    rows = []
    seen = set(existing)
    for line in open(path, encoding="utf-8", errors="ignore"):
        w = line.strip()
        if w and not w.startswith("#") and w not in seen:
            rows.append("0\t0\t%s\n" % w)
            seen.add(w)
    if rows:
        with open(USER_DICT, "a", encoding="utf-8") as out:
            out.writelines(rows)
    # fcitx5 可能仍在启动（首启向导与输入法拉起是并行的，TCG 慢机更明显）：先重试几次。
    # 仍失败也不判失败：词已落盘，fcitx5 下次启动会读 user.dict；自定义会话未必有
    # DBUS_SESSION_BUS_ADDRESS，fcitx5-remote 连不上总线属环境限制（7.3.5 QEMU 实测）。
    r = None
    for _ in range(5):
        r = sh("fcitx5-remote -r >/dev/null 2>&1")
        if r.returncode == 0:
            break
        time.sleep(1.5)
    if r is None or r.returncode != 0:
        print("提示：词已写入，fcitx5 即时重载未成功（下次启动自动生效）", file=sys.stderr)
    return len(rows)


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
        ok, msg = write_conf(self.c)
        if ok:
            self.say("✓ 已保存：候选 %s 个／云拼音 %s／模糊音 %s" % (
                self.c["PageSize"], "开" if self.cloud.get_active() else "关",
                "开" if self.fuzzy.get_active() else "关"))
        else:
            self.say("✗ 未保存成功：%s" % msg)

    def _append(self, path):
        try:
            n = append_dict(path)
            self.say("✓ 已导入 %d 条新词（重复词已跳过；文件：%s）" % (n, path))
        except Exception as e:
            self.say("✗ 导入失败：%s" % e)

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
    if "--import-industry" in sys.argv:
        # OOBE 无界面入口；旧版会误开设置窗口并把首启线程卡住。
        try:
            n = append_dict(BUILTIN)
            print("行业词库导入完成：%d 条新词" % n)
            sys.exit(0)
        except Exception as e:
            print("行业词库导入失败：%s" % e, file=sys.stderr)
            sys.exit(1)
    w = Win(); w.show_all(); Gtk.main()
