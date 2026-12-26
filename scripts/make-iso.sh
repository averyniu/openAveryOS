#!/bin/bash
# Copyright (c) 2026 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
# make-iso.sh —— 由根文件系统目录生成可引导 ISO（BIOS + UEFI）
# 用法：sudo ./make-iso.sh <rootfs目录> <输出iso> [卷标]
set -e
ROOT="${1:?}"; OUT="${2:?}"; LABEL="${3:-openAveryOS}"
WORK=$(mktemp -d)
mkdir -p "$WORK"/{casper,boot/grub,isolinux,.disk}

echo "[1/4] squashfs 压缩根文件系统…"
mksquashfs "$ROOT" "$WORK/casper/filesystem.squashfs" -comp xz -b 1M -noappend
( cd "$ROOT" && find . -type f -printf '%P\n' | sort ) > "$WORK/casper/filesystem.manifest"
du -sx --block-size=1 "$ROOT" | cut -f1 > "$WORK/casper/filesystem.size"

echo "[2/4] 拷贝内核与 initrd…"
cp "$ROOT"/boot/vmlinuz-* "$WORK/casper/vmlinuz"
cp "$ROOT"/boot/initrd.img-* "$WORK/casper/initrd"

echo "[3/4] 写引导配置…"
cat > "$WORK/boot/grub/grub.cfg" <<G
set default=0
set timeout=5
menuentry "启动 $LABEL（Live）" {
  linux /casper/vmlinuz boot=casper quiet splash ---
  initrd /casper/initrd
}
menuentry "启动 $LABEL（安全图形模式）" {
  linux /casper/vmlinuz boot=casper nomodeset quiet splash ---
  initrd /casper/initrd
}
G
echo "$LABEL" > "$WORK/.disk/info"

echo "[4/4] grub-mkrescue 生成混合 ISO…"
grub-mkrescue -o "$OUT" "$WORK" -- -volid "$LABEL" 2>/dev/null || \
  grub-mkrescue -o "$OUT" "$WORK"
rm -rf "$WORK"
echo "ISO 完成：$OUT"
