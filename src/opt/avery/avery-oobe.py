#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
"""avery-oobe —— 首次启动向导（语言选择 + 真实进度条）

第一次进入桌面时运行一次：
  1. 先让用户选系统语言（中文 / English），选择写入 ui.json 并同步系统区域；
  2. 再把系统该准备好的东西一次做完：目录、权限库、壁纸通道、字体缓存、
     桌面索引、输入法词库、内存策略。
每一步都是真实动作，进度条按完成步骤推进，不会假装。
完成后写 ~/.config/avery/.oobe-done，下次不再打扰。
语言之后可在 设置 → 语言 里随时切换。
"""
import os, subprocess, sys, threading, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import averylib as L

MARK = os.path.expanduser("~/.config/avery/.oobe-done")
HOME = os.path.expanduser("~")


def checked_run(args, **kw):
    """OOBE 的每一步都以真实退出码判定，不把失败画成 ✓。"""
    kw.setdefault("stdout", subprocess.DEVNULL)
    kw.setdefault("stderr", subprocess.DEVNULL)
    return subprocess.run(args, check=True, **kw)


STEPS = [
    ("创建个人目录（应用 / 白板 / 截图）", lambda: [
        os.makedirs(os.path.join(HOME, d), exist_ok=True)
        for d in ("应用", "白板", "图片/截图", "文档/Avery")]),
    ("初始化应用权限库", lambda: checked_run(
        ["bash", "-c", "mkdir -p ~/.config/avery ~/.local/share/avery; "
                       "[ -f ~/.config/avery/permissions.json ] || echo '{\"apps\": {}}' > ~/.config/avery/permissions.json"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)),
    ("应用桌面壁纸与锁屏壁纸", lambda: checked_run(
        ["avery-wallpaper", "--apply-default"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)),
    ("建立字体缓存（首屏文字更快出）", lambda: checked_run(
        ["fc-cache", "-f"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)),
    ("建立桌面应用索引（搜索秒出）", lambda: checked_run(
        ["avery-index"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)),
    ("导入中文行业词库（输入法更准）", lambda: checked_run(
        ["avery-ime", "--import-industry"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)),
    # 走 avery-zram 自己的提权入口（sudo -n 只放行这一条命令），
    # 不再 generic 地 systemctl start 两个服务：后者通常没有免密规则，会让首启永远卡在失败。
    ("开启内存自动回收与压缩内存", lambda: (
        checked_run(["/usr/local/bin/avery-zram", "on", "2048"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL),
        checked_run(["sudo", "-n", "systemctl", "try-restart", "avery-memguard.service"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))),
    ("注册全局快捷键", lambda: checked_run(
        ["avery-shortcuts"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)),
]


def gui():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, Gdk, GLib

    win = Gtk.Window(title="欢迎使用 openAveryOS · Welcome to openAveryOS")
    win.set_default_size(760, 560)
    win.set_position(Gtk.WindowPosition.CENTER)
    win.set_decorated(True)

    css = b"""
    .hero { background: #101828; }
    .hero label { color: #ffffff; }
    .step { padding: 2px 0; }
    .langbtn { padding: 18px 22px; border-radius: 14px; }
    """
    prov = Gtk.CssProvider()
    prov.load_from_data(css)
    scr = Gdk.Screen.get_default()
    if scr:
        Gtk.StyleContext.add_provider_for_screen(scr, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    win.add(outer)

    def clear():
        for c in outer.get_children():
            outer.remove(c)

    def hero_box(title_markup, sub):
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        hero.get_style_context().add_class("hero")
        hero.set_margin_start(28); hero.set_margin_end(28)
        hero.set_margin_top(26); hero.set_margin_bottom(22)
        t = Gtk.Label()
        t.set_markup(title_markup)
        t.set_xalign(0); t.get_style_context().add_class("hero")
        hero.pack_start(t, False, False, 0)
        s = Gtk.Label(label=sub)
        s.set_xalign(0); s.set_line_wrap(True); s.get_style_context().add_class("hero")
        hero.pack_start(s, False, False, 0)
        return hero

    # ---------------- 第一阶段：语言选择（双语同屏，不预设用户懂哪种语言） ----------------
    def show_picker():
        clear()
        outer.pack_start(hero_box(
            "<span size='xx-large' weight='bold'>欢迎使用 openAveryOS</span>\n"
            "<span size='x-large' weight='bold'>Welcome to openAveryOS</span>",
            "请选择系统语言 · Choose your system language"), False, False, 0)

        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        body.set_margin_start(28); body.set_margin_end(28)
        body.set_margin_top(22); body.set_margin_bottom(12)
        outer.pack_start(body, True, True, 0)

        hint = Gtk.Label(label="之后可以在 设置 → 语言 中随时切换。\n"
                               "You can change this later in Settings → Language.")
        hint.set_xalign(0); hint.set_line_wrap(True)
        body.pack_start(hint, False, False, 0)

        row = Gtk.Box(spacing=14)
        body.pack_start(row, False, False, 6)

        def pick(code):
            L.set_ui_lang(code)
            L.apply_locale(code)
            show_wizard()

        for code, name, sub in (
                ("zh", "中文（简体）", "简体中文界面 · 系统区域 zh_CN.UTF-8"),
                ("en", "English", "English interface · locale en_US.UTF-8")):
            b = Gtk.Button()
            b.get_style_context().add_class("langbtn")
            vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            n = Gtk.Label(); n.set_markup("<span size='x-large' weight='bold'>%s</span>" % name)
            n.set_xalign(0)
            d = Gtk.Label(label=sub); d.set_xalign(0); d.set_line_wrap(True)
            vb.pack_start(n, False, False, 0)
            vb.pack_start(d, False, False, 0)
            b.add(vb)
            b.connect("clicked", lambda _w, c=code: pick(c))
            row.pack_start(b, True, True, 0)

        bar = Gtk.Box(spacing=10)
        bar.set_margin_start(28); bar.set_margin_end(28); bar.set_margin_bottom(22)
        outer.pack_start(bar, False, False, 0)
        skip = Gtk.Button(label="跳过 / Skip")
        skip.set_tooltip_text("默认使用简体中文 / Default to Simplified Chinese")

        def skip_now(*_a):
            if not L.lang_chosen():
                L.set_ui_lang("zh")
                L.apply_locale("zh")
            try:
                os.makedirs(os.path.dirname(MARK), exist_ok=True)
                with open(MARK, "w") as f:
                    f.write("skipped\n")
            except Exception:
                pass
            win.destroy()
        skip.connect("clicked", skip_now)
        bar.pack_start(skip, False, False, 0)
        win.show_all()

    # ---------------- 第二阶段：初始化向导（按所选语言显示） ----------------
    def show_wizard():
        clear()
        tr = L.tr
        outer.pack_start(hero_box(
            "<span size='xx-large' weight='bold'>%s</span>" % tr("欢迎使用 openAveryOS"),
            tr("第一次启动，先把系统该准备的准备好。大约 10–30 秒，之后每次开机都不再需要。")),
            False, False, 0)

        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        body.set_margin_start(28); body.set_margin_end(28)
        body.set_margin_top(18); body.set_margin_bottom(10)
        outer.pack_start(body, True, True, 0)

        rows = []
        for name, _fn in STEPS:
            r = Gtk.Box(spacing=8)
            mark = Gtk.Label(label="○")
            mark.set_size_request(20, -1)
            lb = Gtk.Label(label=tr(name)); lb.set_xalign(0)
            r.pack_start(mark, False, False, 0)
            r.pack_start(lb, True, True, 0)
            body.pack_start(r, False, False, 0)
            rows.append((mark, lb))

        self_state = {"done": False, "running": False}
        failures = []

        pbar = Gtk.ProgressBar()
        pbar.set_show_text(True)
        pbar.set_text(tr("准备中…"))
        body.pack_end(pbar, False, False, 6)

        def run():
            self_state["running"] = True
            failures[:] = []
            for i, (name, fn) in enumerate(STEPS):
                GLib.idle_add(lambda i=i, name=name: (rows[i][0].set_text("◔"), rows[i][1].set_markup(
                    "<b>%s</b>" % GLib.markup_escape_text(tr(name)))))
                try:
                    fn()
                    ok = True
                except Exception as e:
                    ok = False
                    failures.append("%s：%s" % (tr(name), e))
                GLib.idle_add(lambda i=i, ok=ok: (rows[i][0].set_text("✓" if ok else "✗"),
                                                  rows[i][1].set_text(tr(STEPS[i][0])),
                                                  pbar.set_fraction((i + 1) / float(len(STEPS))),
                                                  pbar.set_text("%d%%" % int((i + 1) * 100 / len(STEPS)))))
            # 有失败项就不能写 done；下次启动或点“重试”会继续补做。
            if not failures:
                os.makedirs(os.path.dirname(MARK), exist_ok=True)
                open(MARK, "w").write(time.strftime("%Y-%m-%d %H:%M:%S\n"))
            GLib.idle_add(finish, not failures)

        def finish(success=True):
            self_state["running"] = False
            if success:
                pbar.set_text(tr("完成，开始使用吧"))
                btn_start.set_label(tr("开始使用"))
                self_state["done"] = True
            else:
                pbar.set_text(tr("%d 项失败，点“重试”补做；下次启动也会继续尝试") % len(failures))
                btn_start.set_label(tr("重试"))
                self_state["done"] = False
            btn_start.set_sensitive(True)

        tip = Gtk.Label()
        tip.set_markup("<small>%s%s</small>" % (
            GLib.markup_escape_text(tr("提示：胶囊左端九宫格＝启动器　Super+A＝Avery AI　Super+W＝白板　")),
            GLib.markup_escape_text(tr("Super+B＝本地工具箱　Ctrl+Shift+Esc＝任务管理器　Super+L＝锁屏"))))
        tip.set_xalign(0)
        tip.set_line_wrap(True)
        tip.set_margin_start(28); tip.set_margin_end(28)
        body.pack_end(tip, False, False, 4)

        bar = Gtk.Box(spacing=10)
        bar.set_margin_start(28); bar.set_margin_end(28); bar.set_margin_bottom(22)
        outer.pack_start(bar, False, False, 0)
        skip = Gtk.Button(label=tr("跳过"))

        def skip_now(*_a):
            # 旧版直接 open(MARK,"w")，目录不存在时抛异常，窗口关不掉（v106 修）
            try:
                os.makedirs(os.path.dirname(MARK), exist_ok=True)
                with open(MARK, "w") as f:
                    f.write("skipped\n")
            except Exception:
                pass
            win.destroy()

        skip.connect("clicked", skip_now)
        bar.pack_start(skip, False, False, 0)
        btn_start = Gtk.Button(label=tr("开始"))
        btn_start.get_style_context().add_class("suggested-action")
        bar.pack_end(btn_start, False, False, 0)

        def on_start(*_):
            if self_state["running"]:
                return
            if self_state["done"]:
                win.destroy()
                return
            btn_start.set_sensitive(False)
            threading.Thread(target=run, daemon=True).start()
        btn_start.connect("clicked", on_start)
        win.show_all()

    win.connect("destroy", Gtk.main_quit)
    if L.lang_chosen():
        show_wizard()
    else:
        show_picker()
    Gtk.main()


def main():
    if "--done" in sys.argv:
        print("done" if os.path.exists(MARK) else "pending")
        return
    if os.path.exists(MARK) and "--force" not in sys.argv:
        return
    # 自定义会话与 XDG autostart 都可能触发；锁保证只出现一份向导。
    import fcntl
    lock_dir = "/run/user/%d" % os.getuid()
    if not os.path.isdir(lock_dir):
        lock_dir = "/tmp"
    lock = open(os.path.join(lock_dir, "avery-oobe.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return
    gui()


if __name__ == "__main__":
    main()