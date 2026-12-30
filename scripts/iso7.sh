#!/bin/bash
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
# openAveryOS 7 Live ISO 构建（依赖已挂载的 /home/user/mnt3：fuse2fs -o ro,allow_other）
set -e
cd /home/user/avery
SRC=/home/user/mnt3
ISO=/home/user/avery/isodir
B=/home/user/avery/build
rm -rf "$ISO"; mkdir -p "$ISO/casper" "$ISO/boot/grub"
sudo -n cp "$SRC/boot/vmlinuz-6.8.0-155-generic" "$ISO/casper/vmlinuz"
sudo -n cp "$SRC/boot/initrd.img-6.8.0-155-generic" "$ISO/casper/initrd.img"
sudo -n rm -f "$ISO/casper/filesystem.squashfs"
sudo -n mksquashfs "$SRC" "$ISO/casper/filesystem.squashfs" -comp zstd -noappend -no-progress -processors 2
sudo -n tee "$ISO/boot/grub/grub.cfg" <<'EOF'
set default=0
set timeout=6
menuentry "openAveryOS 7（体验 / 安装 live）" {
    linux /casper/vmlinuz boot=casper locale=zh_CN.UTF-8 quiet splash ---
    initrd /casper/initrd.img
}
menuentry "openAveryOS 7（安全模式：不加载显卡驱动）" {
    linux /casper/vmlinuz boot=casper locale=zh_CN.UTF-8 nomodeset ---
    initrd /casper/initrd.img
}
EOF
rm -f "$B/openAveryOS-7-live.iso"
sudo -n grub-mkrescue -o "$B/openAveryOS-7-live.iso" "$ISO" -- -volid AVERYOS_LIVE 2>&1 | tail -3
ls -lh "$B/openAveryOS-7-live.iso"
sha256sum "$B/openAveryOS-7-live.iso" > "$B/iso7.sha256"
echo ISO_OK
