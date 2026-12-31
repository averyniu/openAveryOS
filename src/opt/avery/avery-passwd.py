#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
"""Avery 登录与锁屏设置。

规则：
  · 未设密码 —— 开机自动登录，直接进桌面（无人值守也方便）
  · 已设密码 —— 关闭自动登录，开机必须先过 LightDM/PAM；会话内锁屏走 light-locker
  · 本程序不再维护"自绘锁屏页"：那种页面挡不住 X 客户端操作，只能算壁纸
"""
import os
import subprocess
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

CONF = "/etc/lightdm/lightdm.conf.d/60-avery-autologin.conf"
USER = "avery"

def chpasswd(user, pw):
    """把 user:pw 从标准输入交给 chpasswd。

    绝不把密码拼进 shell 字符串：密码里的单引号、$( )、反引号、分号都会被
    当成命令执行（命令注入），所以统一走 stdin + argv 列表。
    """
    if not pw or len(pw) > 128:
        class R:
            returncode = 2
            stdout = ""
            stderr = "密码为空或过长"
        return R()
    if "\n" in pw or ":" in pw:
        class R2:
            returncode = 2
            stdout = ""
            stderr = "密码不能包含换行或冒号"
        return R2()
    try:
        return subprocess.run(["sudo", "-n", "chpasswd"],
                              input=("%s:%s\n" % (user, pw)).encode(),
                              capture_output=True, timeout=20)
    except Exception as e:
        class R3:
            returncode = 1
            stdout = ""
            stderr = str(e)
        return R3()



def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)


def has_password():
    out = sh("sudo -n passwd -S %s 2>/dev/null" % USER).stdout.split()
    return len(out) >= 2 and out[1] == "P"


def set_autologin(on):
    """返回真实成功状态；配置只由 avery-root 的一个入口维护。"""
    try:
        r = subprocess.run(["sudo", "-n", "/usr/local/bin/avery-root", "set-autologin",
                            USER if on else "off"], capture_output=True, timeout=20)
        return r.returncode == 0
    except Exception:
        return False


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

        b3 = Gtk.Button(label="立即锁屏（light-locker）")
        b3.connect("clicked", self.do_lock)
        box.pack_start(b3, False, False, 0)

        self.msg = Gtk.Label(label="")
        self.msg.set_xalign(0)
        box.pack_start(self.msg, False, False, 0)
        self.refresh()
        self.show_all()

    def refresh(self):
        if has_password():
            self.state.set_text("当前状态：已设置密码。\n"
                                "开机进入登录页，必须输入密码；Super+L 或「立即锁屏」由 "
                                "light-locker 接管，同样需要密码。")
        else:
            self.state.set_text("当前状态：没有密码。\n"
                                "开机自动登录并直接进入桌面。未设密码时锁屏没有意义，"
                                "锁屏按钮会提示先设置密码。")

    def do_lock(self, *_a):
        """锁屏必须回真实结果：没设密码、没有 locker 时不能显示"已锁定"。"""
        if not has_password():
            self.msg.set_text("还没有设置密码，锁屏没有意义；请先设置密码。")
            return
        try:
            r = subprocess.run(["avery-lockscreen"], capture_output=True, text=True, timeout=15)
        except Exception as e:
            self.msg.set_text("锁屏失败：%s" % e)
            return
        if r.returncode == 0:
            self.msg.set_text("已锁定；输入密码后返回桌面。")
        elif r.returncode == 1:
            self.msg.set_text("系统里没有可用的锁屏服务（light-locker / xflock4），未锁定。")
        else:
            self.msg.set_text("已请求锁屏，但未检测到锁屏窗口；请检查 light-locker。")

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
                r = chpasswd(USER, p1)
                if r.returncode == 0:
                    sh("sudo -n /usr/local/bin/avery-root pass-set on")
                    if set_autologin(False):
                        self.msg.set_text("已设置密码，并关闭了自动登录。下次开机需要输入密码。")
                    else:
                        self.msg.set_text("密码已设置，但自动登录配置写入失败；请检查 sudo 权限。")
                else:
                    self.msg.set_text("设置失败：" + (r.stderr or "")[:160])
        d.destroy()
        self.refresh()

    def clear(self, *_a):
        # 清除密码=空密码+开机自动登录，任何摸到这台机器的人都能直接进，
        # 必须先二次确认（v106 修）
        d = Gtk.MessageDialog(None, Gtk.DialogFlags.MODAL, Gtk.MessageType.WARNING,
                              Gtk.ButtonsType.NONE,
                              "清除密码后：开机直接进入，本机不再有任何密码保护")
        d.format_secondary_text("只要有物理接触，谁都能使用这台电脑。确定要清除吗？")
        d.add_button("取消", Gtk.ResponseType.CANCEL)
        d.add_button("确认清除", Gtk.ResponseType.OK)
        resp = d.run()
        d.destroy()
        if resp != Gtk.ResponseType.OK:
            self.msg.set_text("已取消，密码没有改动。")
            return
        r = sh("sudo -n passwd -d %s" % USER)
        if r.returncode == 0:
            sh("sudo -n /usr/local/bin/avery-root pass-set off")
            if set_autologin(True):
                self.msg.set_text("已清除密码，恢复开机直接进入。")
            else:
                self.msg.set_text("密码已清除，但自动登录配置写入失败；请检查 sudo 权限。")
        else:
            self.msg.set_text("清除失败：" + (r.stderr or "")[:160])
        self.refresh()


if __name__ == "__main__":
    w = Win()
    w.connect("destroy", Gtk.main_quit)
    Gtk.main()
