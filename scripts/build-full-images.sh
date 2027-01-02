#!/bin/bash
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
# build-full-images.sh —— 一键构建 openAveryOS 整机镜像（qcow2 + Live ISO）
#
# 全程免挂载可写操作：debootstrap 基座 → chroot 装包 → 注入自研层 →
# mkfs.ext4 -d 离线填充分区镜像 → 组装 qcow2 → mksquashfs + casper → grub-mkrescue。
# 无需 KVM/loop 设备；构建完成可用 qemu-system-x86_64（TCG）实机开机验证。
#
# 用法：
#   sudo bash scripts/build-full-images.sh            # 完整流程（约 30-60 分钟）
#   sudo bash scripts/build-full-images.sh --rootfs-only   # 只构建 rootfs（调试用）
#
# 产物（<版本号> 默认 7.3.5）：
#   build/openAveryOS-<ver>-x86_64.qcow2   安装盘（20 GiB 虚拟盘，首次开机走 OOBE）
#   build/openAveryOS-<ver>-x86_64.iso     体验/安装 Live ISO（BIOS+UEFI，casper）
set -euo pipefail

VER="${AVERYOS_VERSION:-7.3.5}"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
WORK="${AVERYOS_BUILD_DIR:-$REPO/build}"
ROOTFS="$WORK/rootfs"
MIRROR="${AVERYOS_MIRROR:-http://mirrors.cloud.tencent.com/ubuntu/}"
mkdir -p "$WORK"; cd "$WORK"

echo "== 0) 构建机依赖 =="
if ! command -v debootstrap >/dev/null || ! command -v grub-mkrescue >/dev/null; then
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq debootstrap rsync qemu-utils \
      mtools squashfs-tools xorriso grub-pc-bin grub-efi-amd64-bin grub-common syslinux-common isolinux
fi

if [ ! -d "$ROOTFS/etc" ]; then
  echo "== 1) debootstrap Ubuntu 24.04 基座 =="
  debootstrap --arch=amd64 --variant=minbase noble "$ROOTFS" "$MIRROR"
fi

echo "== 2) chroot 基础配置与依赖 =="
cp /etc/resolv.conf "$ROOTFS/etc/resolv.conf"
cat > "$ROOTFS/etc/apt/sources.list" <<EOF
deb $MIRROR noble main restricted universe multiverse
deb $MIRROR noble-updates main restricted universe multiverse
EOF
# casper live 用户名对齐系统假设（avery）
cat > "$ROOTFS/etc/casper.conf" <<'EOF'
export USERNAME="avery"
export USERFULLNAME="Avery live session"
export HOST="avery"
export BUILD_SYSTEM="Ubuntu"
export FLAVOUR="openAveryOS"
EOF
chmod +x "$ROOTFS/etc/casper.conf"
mount -t proc none "$ROOTFS/proc"
mount -t sysfs none "$ROOTFS/sys"
mount --bind /dev "$ROOTFS/dev"
mount --bind /run "$ROOTFS/run"
cleanup() { umount -l "$ROOTFS/proc" "$ROOTFS/sys" "$ROOTFS/dev" "$ROOTFS/run" 2>/dev/null || true; }
trap cleanup EXIT

chroot "$ROOTFS" env DEBIAN_FRONTEND=noninteractive dpkg --configure -a
chroot "$ROOTFS" env DEBIAN_FRONTEND=noninteractive apt-get -o Dpkg::Options::="--force-confold" \
    install -y --no-install-recommends \
    linux-image-generic casper initramfs-tools \
    lightdm lightdm-gtk-greeter xserver-xorg-core xserver-xorg-input-libinput \
    x11-xserver-utils xauth dbus dbus-x11 locales tzdata policykit-1 \
    xfwm4 xfce4-settings xfconf thunar xfce4-screenshooter xfce4-terminal xfce4-notifyd \
    greybird-gtk-theme \
    python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-gdkpixbuf-2.0 gir1.2-pango-1.0 \
    python3-cairo python3-pil \
    fonts-noto-cjk fontconfig librsvg2-common adwaita-icon-theme hicolor-icon-theme \
    libgl1 libegl1 libglx-mesa0 \
    xdotool wmctrl maim network-manager ufw \
    fcitx5 fcitx5-chinese-addons fcitx5-frontend-gtk3 \
    pulseaudio xfce4-power-manager \
    curl ca-certificates sudo procps psmisc iproute2 net-tools pciutils usbutils bc \
    xdg-user-dirs gvfs
chroot "$ROOTFS" env DEBIAN_FRONTEND=noninteractive dpkg --configure -a
chroot "$ROOTFS" sh -c "sed -i 's/^# *\(zh_CN.UTF-8 UTF-8\)/\1/;s/^# *\(en_US.UTF-8 UTF-8\)/\1/' /etc/locale.gen && locale-gen"
chroot "$ROOTFS" fc-cache -f >/dev/null 2>&1 || true

echo "== 3) 注入自研层 =="
rsync -a "$REPO/src/" "$ROOTFS/"
chmod 755 "$ROOTFS"/usr/local/bin/* 2>/dev/null || true
chmod 755 "$ROOTFS"/opt/avery/*.py 2>/dev/null || true
chroot "$ROOTFS" useradd -m -s /bin/bash -c "Avery" avery || true
chroot "$ROOTFS" sh -c 'mkdir -p /home/avery/Desktop /home/avery/.config/avery \
    /home/avery/.local/share/avery && chown -R avery:avery /home/avery'
mkdir -p "$ROOTFS/etc/lightdm/lightdm.conf.d"
cat > "$ROOTFS/etc/lightdm/lightdm.conf.d/50-avery-autologin.conf" <<'EOF'
[Seat:*]
autologin-user=avery
autologin-session=avery
autologin-user-timeout=0
EOF
mkdir -p "$ROOTFS/etc/systemd/system/multi-user.target.wants"
for s in avery-firstboot avery-memguard avery-zram; do
  ln -sf "/etc/systemd/system/$s.service" \
      "$ROOTFS/etc/systemd/system/multi-user.target.wants/$s.service"
done
chroot "$ROOTFS" systemctl enable lightdm 2>/dev/null || \
  ln -sf /lib/systemd/system/lightdm.service "$ROOTFS/etc/systemd/system/display-manager.service"
echo avery > "$ROOTFS/etc/hostname"
grep -q "127.0.1.1" "$ROOTFS/etc/hosts" || printf '127.0.1.1\tavery\n' >> "$ROOTFS/etc/hosts"
: > "$ROOTFS/etc/machine-id"; rm -f "$ROOTFS/var/lib/dbus/machine-id"
# 内核符号链接（grub.cfg 用固定路径）
ln -sf "$(ls "$ROOTFS"/boot/vmlinuz-* 2>/dev/null | head -1 | xargs -n1 basename 2>/dev/null)" \
    "$ROOTFS/boot/vmlinuz" 2>/dev/null || true
ln -sf "$(ls "$ROOTFS"/boot/initrd.img-* 2>/dev/null | head -1 | xargs -n1 basename 2>/dev/null)" \
    "$ROOTFS/boot/initrd.img" 2>/dev/null || true
# grub BIOS 模块目录（core.img 前缀指向这里做双保险）
mkdir -p "$ROOTFS/boot/grub/i386-pc"
cp /usr/lib/grub/i386-pc/*.mod /usr/lib/grub/i386-pc/*.lst "$ROOTFS/boot/grub/i386-pc/" 2>/dev/null || true
cat > "$ROOTFS/boot/grub/grub.cfg" <<'EOF'
set default=0
set timeout=3
menuentry "openAveryOS" {
    linux /boot/vmlinuz root=LABEL=AveryOS rw quiet splash
    initrd /boot/initrd.img
}
EOF

echo "== 4) 瘦身 =="
rm -rf "$ROOTFS/var/cache/apt/archives" "$ROOTFS/var/lib/apt/lists" \
       "$ROOTFS/usr/share/doc"/* "$ROOTFS/usr/share/man"/* \
       "$ROOTFS/var/tmp"/* "$ROOTFS/var/log"/* "$ROOTFS/root/".cache* "$ROOTFS/tmp"/*
mkdir -p "$ROOTFS/var/cache/apt/archives/partial" "$ROOTFS/var/lib/apt/lists/partial" \
         "$ROOTFS/var/log" "$ROOTFS/var/tmp" "$ROOTFS/tmp"
chmod 1777 "$ROOTFS/tmp" "$ROOTFS/var/tmp"

cleanup; trap - EXIT

if [ "${1:-}" = "--rootfs-only" ]; then echo "rootfs 就绪：$ROOTFS"; exit 0; fi

echo "== 5) ext4 分区镜像（免挂载填充） =="
rm -f part30.img
truncate -s 20G part30.img
mkfs.ext4 -F -L AveryOS -d "$ROOTFS" part30.img -q
echo "分区镜像 OK"

echo "== 6) 组装 qcow2 =="
G=/usr/lib/grub/i386-pc
# 关键：core.img 必须内嵌 normal/linux/configfile 等模块，否则进 grub rescue
grub-mkimage -O i386-pc -o /tmp/core.img -p '(hd0,msdos1)/boot/grub' \
    biosdisk part_msdos ext2 normal configfile linux echo \
    search search_label search_fs_file search_fs_uuid test gzio boot
dd if="$G/boot.img" of=/tmp/mbr440.bin bs=1 count=440 status=none
rm -f AveryOS.img "openAveryOS-$VER-x86_64.qcow2"
bash "$REPO/scripts/assemble.sh" part30.img AveryOS.img
qemu-img convert -c -O qcow2 AveryOS.img "openAveryOS-$VER-x86_64.qcow2"
rm -f AveryOS.img part30.img
echo "qcow2 OK: $(stat -c %s "openAveryOS-$VER-x86_64.qcow2") bytes"

echo "== 7) Live ISO =="
rm -rf /tmp/isodir && mkdir -p /tmp/isodir/casper /tmp/isodir/boot/grub
cp "$ROOTFS/boot/vmlinuz" /tmp/isodir/casper/vmlinuz
cp "$ROOTFS/boot/initrd.img" /tmp/isodir/casper/initrd.img
# 注意：不要用 mksquashfs -e 排除 proc/sys/dev/run —— live 根必须保留这些挂载点目录
mksquashfs "$ROOTFS" /tmp/isodir/casper/filesystem.squashfs -comp zstd -noappend \
    -no-progress -processors "$(nproc)"
cat > /tmp/isodir/boot/grub/grub.cfg <<'EOF'
set default=0
set timeout=6
menuentry "openAveryOS 体验/安装（live）" {
    linux /casper/vmlinuz boot=casper locale=zh_CN.UTF-8 quiet splash ---
    initrd /casper/initrd.img
}
menuentry "openAveryOS（安全模式：不加载显卡驱动）" {
    linux /casper/vmlinuz boot=casper locale=zh_CN.UTF-8 nomodeset ---
    initrd /casper/initrd.img
}
EOF
grub-mkrescue -o "openAveryOS-$VER-x86_64.iso" /tmp/isodir -- -volid AVERYOS_LIVE 2>&1 | tail -2
echo "ISO OK: $(stat -c %s "openAveryOS-$VER-x86_64.iso") bytes"

echo "== 8) 实机开机验证（BUILD.md 第 5 步，TCG 无需 KVM） =="
qemu-system-x86_64 -machine pc -m 3072 -smp 2 \
  -drive file="openAveryOS-$VER-x86_64.qcow2",if=virtio,format=qcow2 \
  -monitor unix:/tmp/avery-verify.sock,server,nowait -display none &
QPID=$!
sleep 240
printf 'screendump /tmp/avery-verify.ppm\n' | timeout 10 socat - UNIX-CONNECT:/tmp/avery-verify.sock >/dev/null || true
kill $QPID 2>/dev/null || true
if [ -f /tmp/avery-verify.ppm ]; then
  python3 - <<'PY'
from PIL import Image
im = Image.open('/tmp/avery-verify.ppm').convert('RGB')
print('验证截图:', im.size, '颜色数', len(im.getcolors(maxcolors=10**6)),
      '—— 颜色数 >1000 说明图形会话已起来')
PY
else
  echo "警告：未取到验证截图，请手动按 docs/BUILD.md 第 5 步验证"
fi

sha256sum "openAveryOS-$VER-x86_64.qcow2" "openAveryOS-$VER-x86_64.iso"
echo BUILD_DONE
