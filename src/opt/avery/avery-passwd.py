#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
"""Avery 登录与锁屏设置。

规则：
  · 未设密码 —— 开机自动登录，进桌面后先显示锁屏页，回车或点击即可进入（无人值守也方便）
  · 已设密码 —— 关闭自动登录，开机必须输入密码；锁屏同样需要密码
"""
import os, subprocess, gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

CONF = "/etc/lightdm/lightdm.conf.d/60-avery-autologin.conf"
USER = "avery"


def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)


def has_password():
    out = sh("sudo -n passwd -S %s 2>/dev/null" % USER).stdout.split()
    return len(out) >= 2 and out[1] == "P"


def set_autologin(on):
    base = ("[Seat:*]\n"
            "greeter-session=lightdm-gtk-greeter\n"
            "user-session=avery\n"
            "autologin-session=avery\n")
    if on:
        body = base + "autologin-user=%s\nautologin-user-timeout=0\n" % USER
    else:
        body = base + ("# 已设置密码：关闭自动登录，开机由 lightdm 要求输入密码；\n"
                       "# 桌面内锁屏仍会再次校验密码\n")
    tmp = "/tmp/avery-autologin.conf"
    with open(tmp, "w") as f:
        f.write(body)
    sh("sudo -n mkdir -p /etc/lightdm/lightdm.conf.d && sudo -n cp %s %s" % (tmp, CONF))


class Win(Gtk.Window):
    def __init__(self):
        super().__init__(title="登录与锁屏")
        self.set_default_size(520, 300)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for m in ("top", "bottom", "start", "end"):
            getattr(box, "set_margin_" + m)(16)
        self.add(box)

        self.state = Gtk.Label()
        self.state.set_xalign(0)
        self.state.set_line_wrap(True)
        box.pack_start(self.state, False, False, 0)

        b1 = Gtk.Button(label="设置或修改密码")
        b1.connect("clicked", self.change)
        box.pack_start(b1, False, False, 0)

        b2 = Gtk.Button(label="清除密码（恢复开机直接进入）")
        b2.connect("clicked", self.clear)
        box.pack_start(b2, False, False, 0)

        b3 = Gtk.Button(label="立即锁屏")
        b3.connect("clicked", lambda *_: sh("avery-lockscreen &"))
        box.pack_start(b3, False, False, 0)

        self.msg = Gtk.Label(label="")
        self.msg.set_xalign(0)
        box.pack_start(self.msg, False, False, 0)
        self.refresh()
        self.show_all()

    def refresh(self):
        if has_password():
            self.state.set_text("当前状态：已设置密码。\n开机进入登录页，必须输入密码；锁屏后同样需要密码。")
        else:
            self.state.set_text("当前状态：没有密码。\n开机自动登录，进桌面后先出现锁屏页，按回车或点击即可进入。")

    def change(self, *_a):
        d = Gtk.Dialog(title="设置密码", transient_for=self, flags=0)
        d.add_buttons("取消", Gtk.ResponseType.CANCEL, "确定", Gtk.ResponseType.OK)
        d.set_default_size(360, -1)
        e1 = Gtk.Entry(visibility=False, placeholder_text="新密码")
        e2 = Gtk.Entry(visibility=False, placeholder_text="再输一次")
        for e in (e1, e2):
            d.get_content_area().add(e)
        d.show_all()
        if d.run() == Gtk.ResponseType.OK:
            p1, p2 = e1.get_text(), e2.get_text()
            if len(p1) < 4:
                self.msg.set_text("密码太短，至少 4 位。")
            elif p1 != p2:
                self.msg.set_text("两次输入不一致。")
            else:
                r = sh("echo '%s:%s' | sudo -n chpasswd" % (USER, p1))
                if r.returncode == 0:
                    set_autologin(False)
                    self.msg.set_text("已设置密码，并关闭了自动登录。下次开机需要输入密码。")
                else:
                    self.msg.set_text("设置失败：" + (r.stderr or "")[:160])
        d.destroy()
        self.refresh()

    def clear(self, *_a):
        r = sh("sudo -n passwd -d %s" % USER)
        if r.returncode == 0:
            set_autologin(True)
            self.msg.set_text("已清除密码，恢复开机直接进入。")
        else:
            self.msg.set_text("清除失败：" + (r.stderr or "")[:160])
        self.refresh()


if __name__ == "__main__":
    w = Win()
    w.connect("destroy", Gtk.main_quit)
    Gtk.main()
