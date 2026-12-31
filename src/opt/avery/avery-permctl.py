#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
"""avery-permctl —— openAveryOS 7 应用权限中心

已接入的组件（Avery AI、应用工坊等）通过这里登记摄像头 / 麦克风 / 位置 /
文件 / 网络 / 录屏权限；这是授权记录与自愿调用接口，不是强制沙箱。
普通第三方 Linux 程序若不主动调用 permctl，仍受传统 Unix 权限约束。
  ask  → 第一次弹窗问用户，选择结果落盘；已授权则直接放行，已拒绝直接拒绝
  list → 给"设置 → 隐私和安全 → 应用权限"用
  gui  → 独立权限管理器窗口
选择与拒绝都会写进 ~/.local/share/avery/audit.log。
"""
import contextlib, fcntl, json, os, sys, time, subprocess

CFG = os.path.expanduser("~/.config/avery/permissions.json")
AUDIT = os.path.expanduser("~/.local/share/avery/audit.log")
PERMS = [
    ("camera", "摄像头", "拍摄照片、视频通话"),
    ("microphone", "麦克风", "录音、语音通话"),
    ("location", "位置", "获取当前地理位置"),
    ("files", "文件", "读写你的个人文件"),
    ("network", "网络", "访问互联网"),
    ("screen", "屏幕录制", "录屏或截取窗口内容"),
    ("usb", "外接设备", "访问 U 盘、摄像头等外设"),
    ("notify", "通知", "向桌面推送通知"),
]
PNAME = {k: n for k, n, _ in PERMS}


@contextlib.contextmanager
def locked():
    """多进程同时 ask 时用文件锁串行化，避免"后写覆盖前写"把授权记录吃掉。"""
    os.makedirs(os.path.dirname(CFG), exist_ok=True)
    with open(CFG + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        yield


def load():
    try:
        with open(CFG, encoding="utf-8") as f:
            d = json.load(f)
        d.setdefault("apps", {})
        return d
    except Exception:
        return {"apps": {}}


def save(d):
    os.makedirs(os.path.dirname(CFG), exist_ok=True)
    tmp = CFG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CFG)


def audit(line):
    os.makedirs(os.path.dirname(AUDIT), exist_ok=True)
    with open(AUDIT, "a", encoding="utf-8") as f:
        f.write("%s  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), line))


def get(app, perm):
    return load().get("apps", {}).get(app, {}).get(perm)


def setp(app, perm, val):
    with locked():
        d = load()
        d["apps"].setdefault(app, {})[perm] = val
        save(d)
    audit("[权限] %s → %s = %s" % (app, PNAME.get(perm, perm), val))


def ask(app, perm, reason=""):
    if not app.strip() or perm not in PNAME:
        audit("[权限] 拒绝无效请求：app=%r perm=%r" % (app, perm))
        return False
    cur = get(app, perm)
    if cur in ("allow", "always"):
        return True
    if cur == "deny":
        audit("[权限] %s 请求 %s 被历史拒绝" % (app, PNAME.get(perm, perm)))
        return False
    title = "“%s” 请求%s权限" % (app, PNAME.get(perm, perm))
    body = (reason or "该程序需要此权限才能正常工作。") + "\n\n你可以在「设置 → 隐私和安全 → 应用权限」里随时修改。"
    has_zenity = subprocess.run(["which", "zenity"],
                                stdout=subprocess.DEVNULL).returncode == 0
    rc = 1
    if os.environ.get("AVERY_ASSUME_YES") == "1":
        # 无人值守安装/脚本才用；必须在审计里留痕，事后能看出来不是用户点的
        audit("[权限] %s 请求 %s 被 AVERY_ASSUME_YES 自动允许（非用户确认）"
              % (app, PNAME.get(perm, perm)))
        rc = 0
    elif has_zenity:
        # 去掉"仅本次允许"：zenity 的额外按钮和"取消"退出码分不开，留着是假承诺
        rc = subprocess.run(["zenity", "--question", "--width=420", "--title=" + title,
                             "--ok-label=允许", "--cancel-label=拒绝",
                             "--text=" + body]).returncode
    if rc == 0:
        setp(app, perm, "always")
        return True
    if not has_zenity:
        # 没有弹窗工具时旧版直接写死 deny，应用从此永久静默失败；
        # 现在只拒绝这一次，不落盘（v106 修）
        audit("[权限] %s 请求 %s：没有可用的确认弹窗，本次拒绝，未记住"
              % (app, PNAME.get(perm, perm)))
        return False
    setp(app, perm, "deny")
    return False


def gui():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, Gdk

    win = Gtk.Window(title="应用权限")
    win.set_default_size(760, 560)
    win.set_position(Gtk.WindowPosition.CENTER)
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    outer.set_margin_start(16); outer.set_margin_end(16)
    outer.set_margin_top(14); outer.set_margin_bottom(14)
    win.add(outer)

    t = Gtk.Label()
    t.set_markup("<span size='x-large' weight='bold'>应用权限</span>")
    t.set_xalign(0)
    outer.pack_start(t, False, False, 0)
    sub = Gtk.Label(label="这里管理已接入 Avery 权限接口的应用。普通第三方程序若不调用该接口，"
                          "不会被此页面强制拦截，仍受 Linux 用户/文件权限约束。")
    sub.set_xalign(0)
    outer.pack_start(sub, False, False, 0)

    sw = Gtk.ScrolledWindow()
    sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    outer.pack_start(sw, True, True, 0)
    lst = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    sw.add(lst)

    def rebuild():
        for c in lst.get_children():
            lst.remove(c)
        d = load().get("apps", {})
        if not d:
            lst.pack_start(Gtk.Label(label="还没有任何应用申请过权限。", xalign=0), False, False, 0)
        for app in sorted(d):
            frame = Gtk.Frame(label=app)
            bx = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            bx.set_margin_start(10); bx.set_margin_end(10)
            bx.set_margin_top(6); bx.set_margin_bottom(8)
            for perm in d[app]:
                h = Gtk.Box(spacing=8)
                h.pack_start(Gtk.Label(label=PNAME.get(perm, perm), xalign=0), False, False, 0)
                cb = Gtk.ComboBoxText()
                for v, lbl in (("always", "允许"), ("deny", "拒绝")):
                    cb.append(v, lbl)
                cb.set_active_id(d[app][perm] if d[app][perm] in ("always", "deny") else "deny")
                cb.connect("changed", lambda c, a=app, p=perm: setp(a, p, c.get_active_id()))
                h.pack_end(cb, False, False, 0)
                bx.pack_start(h, False, False, 0)
            frame.add(bx)
            lst.pack_start(frame, False, False, 0)
        lst.show_all()

    bar = Gtk.Box(spacing=8)
    outer.pack_start(bar, False, False, 0)
    b1 = Gtk.Button(label="刷新")
    b1.connect("clicked", lambda *_: rebuild())
    bar.pack_start(b1, False, False, 0)
    def view_audit():
        try:
            text = open(AUDIT, encoding="utf-8", errors="replace").read()[-200000:]
        except Exception as e:
            text = "读不到审计日志：%s" % e
        dlg = Gtk.Dialog(title="权限审计日志", transient_for=win, modal=True)
        dlg.add_buttons("关闭", Gtk.ResponseType.CLOSE)
        dlg.set_default_size(760, 500)
        sw2 = Gtk.ScrolledWindow(); sw2.set_vexpand(True)
        tv = Gtk.TextView(); tv.set_editable(False); tv.set_monospace(True)
        tv.get_buffer().set_text(text or "暂无记录")
        sw2.add(tv); dlg.get_content_area().pack_start(sw2, True, True, 0)
        dlg.show_all(); dlg.run(); dlg.destroy()

    b2 = Gtk.Button(label="查看审计日志")
    b2.connect("clicked", lambda *_: view_audit())
    bar.pack_start(b2, False, False, 0)
    def reset_all():
        dlg = Gtk.MessageDialog(transient_for=win, modal=True,
                                message_type=Gtk.MessageType.WARNING,
                                buttons=Gtk.ButtonsType.OK_CANCEL,
                                text="重置全部授权记录？")
        dlg.format_secondary_text("已接入的组件下次使用时都会重新询问你；历史审计日志保留。")
        ok = dlg.run() == Gtk.ResponseType.OK
        dlg.destroy()
        if not ok:
            return
        with locked():
            save({"apps": {}})
        audit("[权限] 全部授权记录已重置")
        rebuild()

    b3 = Gtk.Button(label="全部重置")
    b3.connect("clicked", lambda *_: reset_all())
    bar.pack_end(b3, False, False, 0)

    rebuild()
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()


def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print("用法：avery-permctl ask <应用> <权限> [理由] | list | revoke <应用> <权限> | gui")
        return
    if a[0] == "ask" and len(a) >= 3:
        print("allow" if ask(a[1], a[2], a[3] if len(a) > 3 else "") else "deny")
    elif a[0] == "list":
        d = load().get("apps", {})
        for app in sorted(d):
            print(app, json.dumps({PNAME.get(k, k): v for k, v in d[app].items()}, ensure_ascii=False))
        if not d:
            print("（暂无记录）")
    elif a[0] == "revoke" and len(a) >= 3:
        setp(a[1], a[2], "deny")
    elif a[0] == "gui":
        gui()
    else:
        print("参数不对，--help 看用法")


if __name__ == "__main__":
    main()
