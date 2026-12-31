# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
"""openAveryOS 兼容层安装器：Windows 程序（Wine）与安卓应用（Waydroid）。

设计取舍（如实说明）：
- 镜像**已带 wine64/wine32 运行库**（apt 里能看到 wine 相关包），但 Wine 前缀未初始化、
  Windows 字体未装，直接 `wine notepad` 会在虚拟机里报 rpcss 0x80004002 并弹方块字；
  首次使用请走「Wine 兼容层」或 `avery-wine` 初始化。Waydroid 不预装
  （需要额外 Android 镜像 ~1GB 与内核 binder）。
- 本安装器在**联网**时一键完成安装与初始化；装完后应用菜单会出现对应入口。
- 安装过程在终端里可见（apt / waydroid init 需要交互输出），失败会保留错误信息。
"""
import os
import subprocess
import shutil

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib, Pango  # noqa: E402

HOME = os.path.expanduser("~")
TERM = next((t for t in ("xfce4-terminal", "x-terminal-emulator", "xterm")
             if shutil.which(t)), None)


def has(cmd):
    return shutil.which(cmd) is not None


def wine_status():
    """三态描述。旧版只判断命令是否存在，于是"装了但用不了"也显示"已安装"（v106 修）"""
    if not (has("avery-wine") or has("wine")):
        return "未安装"
    try:
        import json as _json
        caps = _json.load(open(os.path.expanduser("~/.config/avery/capabilities.json"),
                               encoding="utf-8"))
        st = (caps.get("features", {}).get("wine_exe", {}) or {}).get("state")
    except Exception:
        st = None
    if st == "limited":
        return "已安装 · 当前为虚拟机环境，Wine 能力受限，建议真机使用"
    if os.path.isdir(os.path.expanduser("~/.wine")):
        return "已安装 · 前缀已初始化"
    return "已安装 · 前缀未初始化，首次使用请先跑 avery-wine"


def run_in_term(title, script):
    """在终端窗口里执行脚本，让用户看到真实安装输出。"""
    if not TERM:
        return False
    inner = "bash -c '%s; echo; echo 按回车关闭; read _'" % script.replace("'", "'\\''")
    subprocess.Popen([TERM, "-T", title, "-e", "bash", "-c", inner],
                     start_new_session=True)
    return True


STEPS = {
    "wine": {
        "name": "Wine（运行 Windows .exe）",
        "desc": "安装 wine64 + wine32（启用 i386 架构），装完可直接双击 .exe。约 300MB。",
        "check": lambda: has("avery-wine") or has("wine"),
        "status": lambda: wine_status(),
        "cmd": ("sudo -n dpkg --add-architecture i386; sudo -n apt-get update; "
                "sudo -n apt-get install -y --install-recommends wine64 wine32:i386 "
                "winetricks; wine --version"),
        "after": "已装好：应用菜单 →「Wine 兼容层」，或直接双击 .exe（中文程序建议用 avery-wine 启动）",
    },
    "waydroid": {
        "name": "Waydroid（运行安卓 APK）",
        "desc": "添加 Waydroid 官方源并安装，随后下载 Android 镜像（约 1GB）。需要网络与 root。",
        "check": lambda: has("waydroid"),
        "cmd": ("sudo -n apt-get install -y curl ca-certificates; "
                "curl -s https://repo.waydro.id | sudo -n bash; "
                "sudo -n apt-get install -y waydroid; "
                "sudo -n waydroid init -s GAPPS || sudo -n waydroid init"),
        "after": "已装好：应用菜单 →「Waydroid」，首次启动会自动初始化安卓环境",
    },
}


class App(Gtk.Window):
    def __init__(self):
        super().__init__(title="openAveryOS 兼容层")
        self.set_border_width(18)
        self.set_default_size(660, 420)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.add(box)

        t = Gtk.Label()
        t.set_markup("<span size='x-large' weight='bold'>兼容层安装器</span>")
        t.set_halign(Gtk.Align.START)
        box.pack_start(t, False, False, 0)

        hint = Gtk.Label()
        hint.set_markup("<span size='small' foreground='#8a90a0'>"
                        "镜像默认不预装 Wine / Waydroid（体积与内核依赖），这里一键安装。</span>")
        hint.set_halign(Gtk.Align.START)
        box.pack_start(hint, False, False, 0)

        self.rows = {}
        for key, info in STEPS.items():
            frame = Gtk.Frame()
            inner = Gtk.Box(spacing=10)
            inner.set_border_width(10)
            left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            n = Gtk.Label()
            n.set_markup("<b>%s</b>" % info["name"])
            n.set_halign(Gtk.Align.START)
            d = Gtk.Label(label=info["desc"])
            d.set_line_wrap(True)
            d.set_max_width_chars(64)
            d.get_style_context().add_class("dim-label")
            d.set_halign(Gtk.Align.START)
            st = Gtk.Label(label="")
            st.set_halign(Gtk.Align.START)
            left.pack_start(n, False, False, 0)
            left.pack_start(d, False, False, 0)
            left.pack_start(st, False, False, 0)
            btn = Gtk.Button(label="安装")
            btn.connect("clicked", lambda _w, k=key: self.install(k))
            inner.pack_start(left, True, True, 0)
            inner.pack_end(btn, False, False, 0)
            frame.add(inner)
            box.pack_start(frame, False, False, 0)
            self.rows[key] = (btn, st)

        foot = Gtk.Label(label="安装需要联网；Waydroid 还需内核支持 binder，若启动失败请查看终端输出。")
        foot.get_style_context().add_class("dim-label")
        foot.set_line_wrap(True)
        foot.set_halign(Gtk.Align.START)
        box.pack_end(foot, False, False, 0)

        self.refresh()

    def refresh(self):
        for key, info in STEPS.items():
            btn, st = self.rows[key]
            try:
                ok = info["check"]()
            except Exception:
                ok = False
            detail = ""
            if "status" in info:
                try:
                    detail = info["status"]()
                except Exception:
                    detail = ""
            st.set_text("状态：" + (detail or ("已安装" if ok else "未安装")))
            btn.set_label("已安装" if ok else "安装")
            btn.set_sensitive(not ok)

    def install(self, key):
        info = STEPS[key]
        if not run_in_term("安装 %s" % info["name"], info["cmd"]):
            self.info("没有可用的终端，无法显示安装过程")
            return
        GLib.timeout_add_seconds(8, self._recheck)

    def _recheck(self):
        self.refresh()
        return False

    def info(self, msg):
        dlg = Gtk.MessageDialog(transient_for=self, flags=0,
                                message_type=Gtk.MessageType.INFO,
                                buttons=Gtk.ButtonsType.OK, text=msg)
        dlg.run()
        dlg.destroy()


def main():
    app = App()
    app.connect("destroy", Gtk.main_quit)
    app.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()
