#!/bin/bash
# 组装 raw 镜像（注入后使用）：bash work/mkraw.sh <版本号>
set -e
cd /home/user/avery
V="${1:-78}"
OUT="build/AveryOS-${V}.img"
rm -f "$OUT"
truncate -s 10748592896 "$OUT"
dd if=build/part30.img of="$OUT" bs=8M oflag=seek_bytes seek=1048576 conv=notrunc status=none
dd if=work/mbr440.bin of="$OUT" bs=1 count=440 conv=notrunc status=none
dd if=build/core15.img of="$OUT" bs=512 seek=1 conv=notrunc status=none
python3 - "$OUT" <<'PY'
import struct, sys
p = sys.argv[1]
f = open(p, "r+b")
f.seek(446)
f.write(struct.pack("<BBBBBBBBII", 0x80, 0xFE, 0xFF, 0xFF, 0x83, 0xFE, 0xFF, 0xFF, 2048, 20971520))
f.seek(510)
f.write(b"\x55\xAA")
f.close()
print("raw", p, "ok")
PY
