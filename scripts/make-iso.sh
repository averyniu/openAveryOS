#!/bin/bash
# Copyright (c) 2026 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
# 生成 openAveryOS 安装/体验用 ISO（casper live 方式：直接从 squashfs 起桌面）
set -e
cd /home/user/avery
B=build
sudo -n mkdir -p /home/user/mntiso
sudo -n umount /home/user/mntiso 2>/dev/null || true
sudo -n chmod 755 /home/user/mntiso 2>/dev/null || true
sudo -n fuse2fs -o ro "$B/part30.img" /home/user/mntiso
sudo -n ls /home/user/mntiso | head -5

rm -rf /tmp/user/isodir
mkdir -p /tmp/user/isodir/casper /tmp/user/isodir/boot/grub
sudo -n cp /home/user/mntiso/boot/vmlinuz-6.8.0-155-generic /tmp/user/isodir/casper/vmlinuz
sudo -n cp /home/user/mntiso/boot/initrd.img-6.8.0-155-generic /tmp/user/isodir/casper/initrd.img
if [ ! -s "$B/filesystem.squashfs" ]; then
  sudo -n rm -f "$B/filesystem.squashfs"
sudo -n mksquashfs /home/user/mntiso "$B/filesystem.squashfs" -comp zstd -noappend \
     -e "$B" -no-progress -processors 2
fi
sudo -n chmod 644 "$B/filesystem.squashfs"
cp "$B/filesystem.squashfs" /tmp/user/isodir/casper/filesystem.squashfs
cat > /tmp/user/isodir/boot/grub/grub.cfg <<'EOF'
set default=0
set timeout=6
menuentry "openAveryOS 24.04 体验/安装（live）" {
    linux /casper/vmlinuz boot=casper locale=zh_CN.UTF-8 quiet splash ---
    initrd /casper/initrd.img
}
menuentry "openAveryOS 24.04（安全模式：不加载显卡驱动）" {
    linux /casper/vmlinuz boot=casper locale=zh_CN.UTF-8 nomodeset ---
    initrd /casper/initrd.img
}
EOF
chown -R "$(id -u):$(id -g)" /tmp/user/isodir 2>/dev/null || sudo -n chown -R "$(id -u):$(id -g)" /tmp/user/isodir
rm -f "$B/openAveryOS-24.04-live.iso"
grub-mkrescue -o "$B/openAveryOS-24.04-live.iso" /tmp/user/isodir \
    -- -volid AVERYOS_LIVE 2>&1 | tail -3
ls -l "$B/openAveryOS-24.04-live.iso"
sha256sum "$B/openAveryOS-24.04-live.iso" > "$B/iso.sha256"
sudo -n umount /home/user/mntiso 2>/dev/null || true
rm -rf /tmp/user/isodir
echo ISO_OK
