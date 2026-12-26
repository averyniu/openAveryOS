#!/bin/bash
# Copyright (c) 2026 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
# assemble.sh —— 把分区镜像 + 引导码组装成可启动磁盘
# 用法：./assemble.sh <分区镜像> <输出img> [基座镜像(用来取 MBR 引导码和 core.img)]
#   基座镜像可以是一个能启动的 Ubuntu 磁盘镜像；不传则用 /boot 下的 grub 文件自行合成
set -e
PART="${1:?}"; OUT="${2:?}"; BASE="${3:-}"
TOTAL=$(( 2048 * 512 + $(stat -c %s "$PART") ))
truncate -s "$TOTAL" "$OUT"
dd if="$PART" of="$OUT" bs=1M seek=1 conv=notrunc status=none

if [ -n "$BASE" ] && [ -f "$BASE" ]; then
  dd if="$BASE" of=/tmp/mbr440.bin bs=1 count=440 status=none
  dd if="$BASE" of=/tmp/core.img bs=512 skip=1 count=2048 status=none
else
  [ -f /tmp/mbr440.bin ] || { echo "缺少 MBR 引导码：请传基座镜像，或先准备好 /tmp/mbr440.bin 与 /tmp/core.img"; exit 1; }
fi
dd if=/tmp/mbr440.bin of="$OUT" bs=1 count=440 conv=notrunc status=none
dd if=/tmp/core.img of="$OUT" bs=512 seek=1 conv=notrunc status=none

python3 - "$OUT" <<'PY'
import struct, sys
p = sys.argv[1]
with open(p, "r+b") as f:
    f.seek(446)
    # 80=活动  FE FF FF=CHS 无效  83=Linux  2048=起始扇区  41943040=扇区数
    f.write(struct.pack("<BBBBBBBBII", 0x80, 0xFE, 0xFF, 0xFF, 0x83, 0xFE, 0xFF, 0xFF,
                        2048, 41943040))
    f.seek(510); f.write(b"\x55\xAA")
print("分区表已写入")
PY
echo "磁盘镜像完成：$OUT"
