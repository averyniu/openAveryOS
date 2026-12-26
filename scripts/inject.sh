#!/bin/bash
# Copyright (c) 2026 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
# inject.sh —— 把 src/ 里的自研层写进一个 ext4 分区镜像（不需要挂载，用 debugfs）
# 用法：sudo ./inject.sh build/part30.img src
set -e
IMG="${1:?用法: inject.sh <ext4镜像> <src目录>}"
SRC="${2:?}"
[ -f "$IMG" ] || { echo "找不到镜像 $IMG"; exit 1; }

dbg() { debugfs -w -R "$1" "$IMG" >/dev/null 2>&1 || true; }

n=0
for base in usr/local/bin opt/avery etc/xdg/autostart usr/share/applications \
            usr/share/avery etc/systemd/system usr/share/doc/avery; do
  [ -d "$SRC/$base" ] || continue
  while IFS= read -r -d '' f; do
    rel="${f#$SRC/}"
    dst="/$rel"
    dbg "rm $dst"
    dbg "write $f $dst"
    case "$rel" in
      *.py|*.desktop|*.service|*.txt|*.md|*.conf|*.xml) dbg "set_inode_field $dst mode 0100644" ;;
      *) dbg "set_inode_field $dst mode 0100755" ;;
    esac
    n=$((n+1))
  done < <(find "$SRC/$base" -type f ! -name '*.pyc' -print0)
done
echo "已注入 $n 个文件 → $IMG"
