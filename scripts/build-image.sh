#!/bin/bash
# Copyright (c) 2026 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
# 一键重建镜像：注入源码 → 校验分区 → 组装 raw → 转 qcow2（失败可重复执行）
set -e
ROOT=${ROOT:-/home/user/avery}
cd "$ROOT"
sudo -n python3 work/inject.py
sudo -n e2fsck -fy build/part30.img || true
OUT=${1:-build/AveryOS-$(date +%m%d).img}
truncate -s 10748592896 "$OUT"
dd if=build/part30.img of="$OUT" bs=8M oflag=seek_bytes seek=1048576 conv=notrunc status=none
dd if=work/mbr440.bin of="$OUT" bs=1 count=440 conv=notrunc status=none
dd if=build/core15.img of="$OUT" bs=512 seek=1 conv=notrunc status=none
python3 - "$OUT" <<'PY'
import struct, sys
p=sys.argv[1]; f=open(p,'r+b'); f.seek(446)
f.write(struct.pack("<BBBBBBBBII",0x80,0xFE,0xFF,0xFF,0x83,0xFE,0xFF,0xFF,2048,20971520))
f.seek(510); f.write(b"\x55\xAA"); f.close(); print("raw ok", p)
PY
echo "raw 组装完成：$OUT（qcow2 转换请用 qemu-img convert -c）"
