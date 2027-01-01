# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
"""openAveryOS 兼容层：Windows 程序（Wine）与安卓应用（Waydroid）。

设计取舍（如实说明）：
- Wine 与 Waydroid 都是可选组件，不在镜像内预装（体积与内核依赖），本窗口一键安装。
- Wine 装完后由 avery-wine 负责：初始化前缀、写入中文字体映射、注册 .exe 文件关联。
  装好后在文件管理器里双击 .exe / .msi 即可运行，也可以用本窗口「运行 .exe…」。
- 安装过程在终端里可见（apt 需要真实输出），失败会保留错误信息。
- Waydroid 需要额外 Android 镜像（约 1GB）与内核 binder 支持。
"""
import glob
import os
import platform
import shlex
import subprocess
import shutil

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib  # noqa: E402

HOME = os.path.expanduser("~")
TERM = next((t for t in ("xfce4-terminal", "x-terminal-emulator", "xterm")
             if shutil.which(t)), None)
# 运行时架构判断：Wine 目前只有 x86_64 一键安装，Waydroid 支持 x86_64 / arm64
ARCH = (platform.machine() or "").lower()
WINE_ARCH_OK = ARCH in ("x86_64", "amd64")
WAYDROID_ARCH_OK = ARCH in ("x86_64", "amd64", "aarch64", "arm64")


def has(cmd):
    return shutil.which(cmd) is not None


def wine_version():
    """返回 'wine-9.0 (Ubuntu ...)' 之类；没装或失败返回空串。"""
    if not has("wine"):
        return ""
    try:
        r = subprocess.run(["wine", "--version"], capture_output=True, text=True, timeout=5)
        return (r.stdout or "").strip()
    except Exception:
        return ""


def prefix_dir():
    return os.environ.get("WINEPREFIX") or os.path.join(HOME, ".wine")


def prefix_ready():
    p = prefix_dir()
    return os.path.isdir(os.path.join(p, "drive_c", "windows"))


def wine_status():
    """三态描述：未安装 / 已装但前缀未初始化 / 已就绪。"""
    if not has("wine"):
        if not WINE_ARCH_OK:
            return "未安装 · 当前架构（%s）暂不支持 Wine 兼容层，需要 x86_64" % ARCH
        return "未安装"
    ver = wine_version() or "wine"
    if not prefix_ready():
        return "已安装（%s）· 前缀未初始化，点「初始化」或首次启动 .exe 时自动完成" % ver
    return "已就绪（%s）· 双击 .exe 即可运行" % ver


def binder_ready():
    return bool(glob.glob("/dev/binder*") + glob.glob("/dev/binderfs/binder*") +
                [p for p in ("/dev/anbox-binder",) if os.path.exists(p)])


def android_status():
    if not has("waydroid"):
        if not WAYDROID_ARCH_OK:
            return "未安装 · 当前架构（%s）不支持 Waydroid" % ARCH
        return "未安装"
    ver = ""
    try:
        r = subprocess.run(["waydroid", "--version"], capture_output=True, text=True, timeout=4)
        ver = (r.stdout or "").strip().splitlines()[-1] if (r.stdout or "").strip() else ""
    except Exception:
        ver = ""
    base = "已安装" + ("（%s）" % ver if ver else "")
    if not binder_ready():
        return base + " · 内核 binder 未就绪，虚拟机/容器里起不了安卓会话"
    return base + " · binder 已就绪，可启动安卓应用"


def run_in_term(title, script):
    """在终端窗口里执行脚本，让用户看到真实安装/自检输出。"""
    if not TERM:
        return False
    inner = "bash -c '%s; echo; echo 按回车关闭; read _'" % script.replace("'", "'\\''")
    subprocess.Popen([TERM, "-T", title, "-e", "bash", "-c", inner],
                     start_new_session=True)
    return True


STEPS = {
    "wine": {
        "name": "Wine（运行 Windows .exe）",
        "desc": "安装 wine64 + wine32（启用 i386 架构）与 winetricks，随后自动初始化前缀、"
                "写入中文字体映射并自检。约 300MB。",
        "check": lambda: has("wine"),
        "status": lambda: wine_status(),
        "cmd": ("sudo -n dpkg --add-architecture i386; sudo -n apt-get update; "
                "sudo -n apt-get install -y --install-recommends wine64 wine32:i386 "
                "winetricks fonts-wine; "
                "sudo -n update-desktop-database -q /usr/share/applications 2>/dev/null; "
                "xdg-mime default avery-wine.desktop application/x-msdownload "
                "application/vnd.microsoft.portable-executable application/x-msdos-program "
                "application/x-msi 2>/dev/null; "
                "avery-wine --init && avery-wine --test; wine --version"),
        "after": "已装好：双击 .exe 即可运行，或打开「兼容层」点「运行 .exe…」",
    },
    "waydroid": {
        "name": "Waydroid（运行安卓 APK）",
        "desc": "添加 Waydroid 官方源并安装，随后下载 Android 镜像（约 1GB）。需要网络与 root。",
        "check": lambda: has("waydroid"),
        "status": lambda: android_status(),
        "cmd": ("sudo -n apt-get install -y curl ca-certificates; "
                "curl -s https://repo.waydro.id | sudo -n bash; "
                "sudo -n apt-get install -y waydroid; "
                "sudo -n waydroid init -s GAPPS || sudo -n waydroid init; "
                "avery-android --status"),
        "after": "已装好：应用菜单 →「Waydroid」，首次启动会自动初始化安卓环境",
    },
}


class App(Gtk.Window):
    def __init__(self):
        super().__init__(title="openAveryOS 兼容层")
        self.set_border_width(18)
        self.set_default_size(720, 480)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.add(box)

        t = Gtk.Label()
        t.set_markup("<span size='x-large' weight='bold'>兼容层</span>")
        t.set_halign(Gtk.Align.START)
        box.pack_start(t, False, False, 0)

        hint = Gtk.Label()
        hint.set_markup("<span size='small' foreground='#8a90a0'>"
                        "Wine 与 Waydroid 不在镜像内预装（体积与内核依赖），这里一键安装；"
                        "Wine 装好后可直接双击 .exe / .msi 运行。</span>")
        hint.set_halign(Gtk.Align.START)
        hint.set_line_wrap(True)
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
            d.set_max_width_chars(52)
            d.get_style_context().add_class("dim-label")
            d.set_halign(Gtk.Align.START)
            st = Gtk.Label(label="")
            st.set_halign(Gtk.Align.START)
            st.set_line_wrap(True)
            left.pack_start(n, False, False, 0)
            left.pack_start(d, False, False, 0)
            left.pack_start(st, False, False, 0)

            right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            btn = Gtk.Button(label="安装")
            btn.set_size_request(112, -1)
            btn.connect("clicked", lambda _w, k=key: self.install(k))
            right.pack_start(btn, False, False, 0)
            extra = {}
            if key == "wine":
                for lid, label, cb in (
                        ("test", "测试运行", self.test_wine),
                        ("run", "运行 .exe…", self.choose_exe),
                        ("c", "打开 C 盘", self.open_cdrive)):
                    b = Gtk.Button(label=label)
                    b.connect("clicked", lambda _w, f=cb: f())
                    right.pack_start(b, False, False, 0)
                    extra[lid] = b
            elif key == "waydroid":
                for lid, label, cb in (
                        ("launch", "启动安卓", self.launch_android),
                        ("apk", "安装 APK…", self.choose_apk)):
                    b = Gtk.Button(label=label)
                    b.connect("clicked", lambda _w, f=cb: f())
                    right.pack_start(b, False, False, 0)
                    extra[lid] = b

            inner.pack_start(left, True, True, 0)
            inner.pack_start(right, False, False, 0)
            frame.add(inner)
            box.pack_start(frame, False, False, 0)
            self.rows[key] = (btn, st, extra)

        foot = Gtk.Label(label="安装需要联网；Waydroid 还需内核支持 binder，若启动失败请查看终端输出。")
        foot.get_style_context().add_class("dim-label")
        foot.set_line_wrap(True)
        foot.set_halign(Gtk.Align.START)
        box.pack_end(foot, False, False, 0)

        self.refresh()

    def refresh(self):
        for key, info in STEPS.items():
            btn, st, extra = self.rows[key]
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
            if key in ("wine", "waydroid"):
                for b in extra.values():
                    b.set_sensitive(bool(ok))
            if key == "wine":
                if not ok and not WINE_ARCH_OK:
                    btn.set_label("不支持当前架构")
                    btn.set_sensitive(False)
                    for b in extra.values():
                        b.set_sensitive(False)
                elif ok and not prefix_ready():
                    btn.set_label("初始化")
                    btn.set_sensitive(True)
                else:
                    btn.set_label("已安装" if ok else "安装")
                    btn.set_sensitive(not ok)
            else:
                btn.set_label("已安装" if ok else "安装")
                btn.set_sensitive(not ok)

    def install(self, key):
        info = STEPS[key]
        if key == "wine" and has("wine"):
            # 已经装过 Wine：只做前缀初始化与自检，不重复 apt
            self.run_in_term("初始化 Wine 兼容层", "avery-wine --init && avery-wine --test")
            GLib.timeout_add_seconds(8, self._recheck)
            return
        if not run_in_term("安装 %s" % info["name"], info["cmd"]):
            self.info("没有可用的终端，无法显示安装过程")
            return
        GLib.timeout_add_seconds(8, self._recheck)

    def test_wine(self):
        if not has("wine"):
            self.info("Wine 还没安装，请先点「安装」。")
            return
        self.run_in_term("Wine 自检", "avery-wine --init && avery-wine --test")
        GLib.timeout_add_seconds(6, self._recheck)

    def choose_exe(self):
        if not has("wine"):
            self.info("Wine 还没安装，请先点「安装」再运行 .exe。")
            return
        dlg = Gtk.FileChooserDialog(title="选择 Windows 程序", transient_for=self,
                                    action=Gtk.FileChooserAction.OPEN)
        dlg.add_buttons("取消", Gtk.ResponseType.CANCEL, "运行", Gtk.ResponseType.OK)
        f = Gtk.FileFilter()
        f.set_name("Windows 程序 (*.exe, *.msi)")
        for pat in ("*.exe", "*.EXE", "*.msi", "*.MSI"):
            f.add_pattern(pat)
        dlg.add_filter(f)
        path = None
        if dlg.run() == Gtk.ResponseType.OK:
            path = dlg.get_filename()
        dlg.destroy()
        if path:
            self.spawn_wine(path)

    def spawn_wine(self, path):
        try:
            logdir = os.path.join(HOME, ".cache", "avery")
            os.makedirs(logdir, exist_ok=True)
            with open(os.path.join(logdir, "wine-last.log"), "wb") as log:
                subprocess.Popen(["avery-wine", path], start_new_session=True,
                                 stdout=log, stderr=log)
        except Exception as e:
            self.info("启动失败：%s" % e)

    def launch_android(self):
        if not has("waydroid"):
            self.info("Waydroid 还没安装，请先点「安装」。")
            return
        self.run_in_term("安卓兼容层", "avery-android --launch")

    def choose_apk(self):
        if not has("waydroid"):
            self.info("Waydroid 还没安装，请先点「安装」。")
            return
        dlg = Gtk.FileChooserDialog(title="选择安卓安装包", transient_for=self,
                                    action=Gtk.FileChooserAction.OPEN)
        dlg.add_buttons("取消", Gtk.ResponseType.CANCEL, "安装", Gtk.ResponseType.OK)
        f = Gtk.FileFilter()
        f.set_name("安卓安装包 (*.apk)")
        for pat in ("*.apk", "*.APK"):
            f.add_pattern(pat)
        dlg.add_filter(f)
        path = None
        if dlg.run() == Gtk.ResponseType.OK:
            path = dlg.get_filename()
        dlg.destroy()
        if path:
            self.run_in_term("安装 APK", "avery-android --install %s" % shlex.quote(path))

    def open_cdrive(self):
        p = os.path.join(prefix_dir(), "drive_c")
        if not os.path.isdir(p):
            self.info("Wine 前缀还没初始化。先点「测试运行」完成初始化。")
            return
        opener = shutil.which("thunar") or shutil.which("xdg-open")
        if not opener:
            self.info("C 盘目录：%s" % p)
            return
        subprocess.Popen([opener, p], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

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
