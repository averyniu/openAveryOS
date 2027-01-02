#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
"""avery-installer —— 把 openAveryOS 装到硬盘（带真实进度条）

做法：Live 环境里选择目标磁盘 → 把系统镜像流式写入（gunzip | dd），
进度按已写字节 / 总字节实时推进；写完 sync 后提示重启。
只做一件危险但直白的事：整盘覆盖。写之前必须输入 yes 二次确认。
"""
import os, re, subprocess, sys, threading, shlex

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import averylib as L  # noqa: E402

IMG_CANDIDATES = [
    "/run/live/medium/openaveryos.img.gz",
    "/cdrom/openaveryos.img.gz",
    "/media/openaveryos.img.gz",
]


def find_image():
    for p in IMG_CANDIDATES:
        if os.path.exists(p):
            return p
    return None


def _busy_disks():
    """正在被使用的磁盘（有分区挂着 / 是当前系统或安装介质所在盘）。
    这些盘绝不能被列为可写目标，否则输入 yes 就把系统/启动 U 盘直接覆盖了（v106 修）"""
    busy = set()
    # -P 输出 KEY="VALUE"，字段为空时不会串位；按空格切会在空列上错位（v106 修）
    out = subprocess.run(["lsblk", "-Pno", "NAME,PKNAME,MOUNTPOINT"],
                         capture_output=True, text=True).stdout
    for ln in out.splitlines():
        d = dict(re.findall(r'(\w+)="([^"]*)"', ln))
        name, parent, mnt = d.get("NAME") or "", d.get("PKNAME") or "", d.get("MOUNTPOINT") or ""
        if mnt:
            busy.add(parent or name)
    # 根分区所在的盘（findmnt/lsblk 缺失时不能让整个安装器崩掉）
    try:
        root = subprocess.run(["findmnt", "-no", "SOURCE", "/"],
                              capture_output=True, text=True).stdout.strip()
        if root:
            pk = subprocess.run(["lsblk", "-no", "PKNAME", root],
                                capture_output=True, text=True).stdout.strip()
            busy.add(pk or os.path.basename(root))
    except Exception:
        pass
    return {b for b in busy if b}


def disks():
    """列出可写整盘。MODEL 里常带空格（"QEMU HARDDISK"），
    旧版用 split(None,3) 拿最后一段当 TYPE，结果一块盘都列不出来（v107 修）。"""
    out = subprocess.run(["lsblk", "-dno", "NAME,SIZE,MODEL,TYPE"],
                         capture_output=True, text=True).stdout
    busy = _busy_disks()
    res = []
    for ln in out.splitlines():
        ln = ln.strip()
        if not ln:
            continue
        head, _, typ = ln.rpartition(" ")
        if typ != "disk":
            continue
        parts = head.split(None, 2)
        if len(parts) < 2:
            continue
        name, size = parts[0], parts[1]
        model = parts[2] if len(parts) > 2 else ""
        if name.startswith(("loop", "sr", "zram")) or name in busy:
            continue
        res.append((name, ("%s %s" % (size, model)).strip()))
    return res


def gui():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, GLib

    win = Gtk.Window(title=L.tr("安装 openAveryOS"))
    win.set_default_size(720, 520)
    win.set_position(Gtk.WindowPosition.CENTER)
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    for m in ("start", "end", "top", "bottom"):
        getattr(outer, "set_margin_" + m)(22)
    win.add(outer)

    t = Gtk.Label()
    t.set_markup("<span size='x-large' weight='bold'>%s</span>" % GLib.markup_escape_text(L.tr("安装到本机硬盘")))
    t.set_xalign(0)
    outer.pack_start(t, False, False, 0)

    img = find_image()
    msg = L.tr("将把系统镜像写入你选择的磁盘。\n⚠️ 该磁盘上的**所有数据会被清空**，且不可恢复。\n如果是双系统机器，请确认选中的是空盘或你有备份的盘。")
    if not img:
        msg = L.tr("没有找到安装镜像包（openaveryos.img.gz）。\n请确认是从 openAveryOS 的 ISO 启动的。")
    lbl = Gtk.Label(label=msg); lbl.set_xalign(0); lbl.set_line_wrap(True)
    outer.pack_start(lbl, False, False, 0)

    combo = Gtk.ComboBoxText()
    for name, desc in disks():
        combo.append(name, "/dev/%s   %s" % (name, desc))
    # 不默认选中任何盘：默认选中 + 输入 yes 就等于一键抹盘（v106 修）
    outer.pack_start(combo, False, False, 0)

    entry = Gtk.Entry()
    entry.set_placeholder_text(L.tr("输入 yes 确认要清空该磁盘"))
    outer.pack_start(entry, False, False, 0)

    pbar = Gtk.ProgressBar()
    pbar.set_show_text(True)
    outer.pack_start(pbar, False, False, 0)

    status = Gtk.Label(label=""); status.set_xalign(0); status.set_line_wrap(True)
    outer.pack_start(status, False, False, 0)
    installing = False

    def pulse():
        if installing:
            pbar.pulse()          # 写盘期间必须有可见活动，不能一条静止的 0%
        return installing

    def worker(dev):
        # 压缩包大小 ≠ 解压后镜像大小（且 gzip ISIZE 对 >4GB 会回绕），不能拿来算百分比。
        # 用 pulse 表示正在工作，同时显示 dd 的真实已写字节数；完成后才置 100%。
        done = 0
        cmd = "set -o pipefail; gunzip -c %s | dd of=%s bs=8M conv=fsync status=progress 2>&1" % (
            shlex.quote(img), shlex.quote(dev))
        p = subprocess.Popen(["/bin/bash", "-c", cmd],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for line in p.stdout:
            if "bytes" in line and "copied" in line:
                try:
                    part = line.split("(")[1].split(")")[0].strip()
                    num = float(part.split()[0])
                    unit = part.split()[1]
                    mult = {"bytes": 1, "kB": 1000, "MB": 1e6, "GB": 1e9}.get(unit, 1)
                    done = num * mult
                    GLib.idle_add(pbar.set_text, L.tr("正在写入：%.2f GB（解压中，百分比无法预先精确计算）") % (done / 1e9))
                except Exception:
                    pass
        rc = p.wait()
        GLib.idle_add(finish_worker, rc)

    def finish_worker(rc):
        nonlocal installing
        installing = False
        b.set_sensitive(True)
        combo.set_sensitive(True)
        entry.set_sensitive(True)
        if rc == 0:
            subprocess.run(["sync"])
            status.set_text(L.tr("✓ 写入完成。请拔掉安装盘并重启，系统会从硬盘启动。"))
            pbar.set_fraction(1.0)
            pbar.set_text("100%")
        else:
            status.set_text(L.tr("✗ 写入失败（管道返回 %s）。gunzip 或 dd 任一环节失败都会到这里；目标盘可能已部分写入，请重试。") % rc)
            pbar.set_text(L.tr("写入失败"))

    def go(*_):
        nonlocal installing
        if installing:
            return
        if not img:
            status.set_text(L.tr("缺少镜像包，无法安装"))
            return
        if entry.get_text().strip().lower() != "yes":
            status.set_text(L.tr("请先输入 yes 确认"))
            return
        dev = "/dev/" + (combo.get_active_id() or "")
        if dev == "/dev/None" or not combo.get_active_id():
            status.set_text(L.tr("请选择目标磁盘"))
            return
        if (combo.get_active_id() or "") in _busy_disks():
            status.set_text(L.tr("这块盘正在使用中（有分区已挂载），不能作为安装目标"))
            return
        status.set_text(L.tr("正在写入 %s …（请勿断电；此操作会整盘覆盖）") % dev)
        installing = True
        b.set_sensitive(False)
        combo.set_sensitive(False)
        entry.set_sensitive(False)
        GLib.timeout_add(200, pulse)
        threading.Thread(target=worker, args=(dev,), daemon=True).start()

    def on_delete(*_):
        if installing:
            status.set_text(L.tr("正在写盘，不能关闭安装器；请等待完成，避免中途退出失去状态。"))
            return True
        return False

    bar = Gtk.Box(spacing=10)
    outer.pack_start(bar, False, False, 0)
    b = Gtk.Button(label=L.tr("开始安装"))
    b.get_style_context().add_class("destructive-action")
    b.connect("clicked", go)
    bar.pack_end(b, False, False, 0)
    b2 = Gtk.Button(label=L.tr("退出"))
    b2.connect("clicked", lambda *_: win.destroy())
    bar.pack_start(b2, False, False, 0)

    win.connect("delete-event", on_delete)
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()


if __name__ == "__main__":
    gui()
