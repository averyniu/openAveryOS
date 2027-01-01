# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
import os, subprocess
IMG = "/home/user/avery/build/part30.img"
SRC = "/home/user/avery/v6"
FIX = ["usr/local/bin/", "opt/avery/", "etc/xdg/autostart/", "usr/share/applications/",
       "usr/share/avery/", "etc/systemd/system/", "usr/share/doc/avery/",
       "etc/lightdm/lightdm.conf.d/", "etc/lightdm/", "etc/xdg/xfce4/desktop/",
       "etc/sysctl.d/", "etc/X11/xorg.conf.d/", "etc/xdg/", "etc/fonts/conf.d/", "etc/os-release", "usr/lib/os-release",
       "usr/share/backgrounds/", "usr/share/xsessions/", "usr/share/plymouth/themes/"]
def ensure_dir(path):
    """逐级建目录（已存在时忽略报错）——否则 write 到不存在的父目录会静默失败。"""
    cur = ""
    for part in [x for x in path.strip("/").split("/") if x]:
        cur += "/" + part
        subprocess.run(["sudo", "-n", "debugfs", "-w", "-R", "mkdir %s" % cur, IMG],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def dbg(cmd):
    subprocess.run(["sudo","-n","debugfs","-w","-R",cmd,IMG], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
n = 0
for base in FIX:
    d = os.path.join(SRC, base)
    if os.path.isfile(d):
        dst = "/" + base.rstrip("/")
        ensure_dir(os.path.dirname(dst))
        dbg("rm %s" % dst)
        dbg("write %s %s" % (d, dst))
        dbg("set_inode_field %s mode 0100644" % dst)
        n += 1
        continue
    if not os.path.isdir(d):
        continue
    for root, _dirs, files in os.walk(d):
        for f in files:
            if f.endswith(".pyc"):
                continue
            src = os.path.join(root, f)
            dst = "/" + os.path.relpath(src, SRC)
            ensure_dir(os.path.dirname(dst))
            dbg("rm %s" % dst)
            dbg("write %s %s" % (src, dst))
            mode = "0100755" if (f.startswith("avery-") or f.endswith(".sh")) else "0100644"
            if f.endswith((".desktop", ".service", ".txt", ".md", ".conf", ".xml")):
                mode = "0100644"
            dbg("set_inode_field %s mode %s" % (dst, mode))
            n += 1
print("注入", n)

# 额外：把首次开机服务挂到 multi-user.target.wants（debugfs 建软链）
LINK = ("/etc/systemd/system/multi-user.target.wants/avery-firstboot.service",
        "/etc/systemd/system/avery-firstboot.service")
try:
    dbg("rm %s" % LINK[1])
except Exception:
    pass
subprocess.run(["sudo","-n","debugfs","-w","-R",
                "symlink %s %s" % LINK, IMG],
               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
print("linked")
