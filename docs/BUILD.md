# 构建 openAveryOS

## 0. 环境
Ubuntu 24.04，需要：`qemu-utils e2fsprogs debugfs mtools squashfs-tools xorriso grub-pc-bin isolinux syslinux-utils python3-gi`。

## 0.1 一键整机构建（推荐）
v7.3.2 起提供全自动脚本（debootstrap 基座 → 装包 → 注入 → qcow2 → Live ISO → 开机验证），
不需要 KVM / loop 设备 / 预置 Ubuntu 基座：

```bash
sudo bash scripts/build-full-images.sh
```

产物：`build/openAveryOS-7.3.2-x86_64.qcow2`（安装盘）与 `build/openAveryOS-7.3.2-x86_64.iso`（Live ISO）。
v113/7.3.2 的官方 Release 资产即由该脚本在本仓库 CI 沙箱（无 KVM，TCG 验证）构建。

### 构建机踩坑备忘（2027-01-01 实战记录）
1. `mksquashfs` **不要**用 `-e proc -e sys -e dev -e run` 排除挂载点：live 根里没有这些
   目录时 casper 会 `mount: mounting /dev on /root/dev failed` 直接进 emergency shell。
   正确做法是打 squashfs 前先卸载 chroot 内挂载，让空目录原样进 squashfs。
2. qcow2 的 GRUB BIOS 引导：`grub-mkimage` 生成的 core.img 必须内嵌
   `normal configfile linux echo search* test gzio boot` 等模块，只嵌 `biosdisk part_msdos ext2`
   会卡在 `Entering rescue mode`（磁盘镜像里没有 `/boot/grub/i386-pc` 模块目录时）。
3. chroot 内 dpkg/apt 中断后，先 `dpkg --configure -a`；预写 `casper.conf` 会触发 conffile
   交互询问，装包统一加 `-o Dpkg::Options::="--force-confold"`。
4. 装完内核 `update-initramfs` 在无 zstd 的 chroot 里会退回 gzip，属正常（casper 仍可用）。
5. `qemu-img convert` 前**不要**让 QEMU 写过输出文件：guest systemd 开机会写日志，
   导致 qcow2 体积/哈希变化——上传前必须重新 convert 得到纯净镜像。

## 1. 准备分区镜像
```bash
truncate -s 20G build/part30.img
mkfs.ext4 -F -L AveryOS build/part30.img
```

## 2. 注入自研层
```bash
sudo bash scripts/inject.sh build/part30.img src
```
脚本用 `debugfs` 直接写入（不需要 root 挂载），逐个文件 `rm` + `write` + `set_inode_field` 设权限。

## 3. 组装磁盘
```bash
bash scripts/assemble.sh build/part30.img build/AveryOS.img
```
步骤：MBR 440 字节引导码 + 分区表（start=2048, size=41943040, type=0x83）+
`cat` 分区镜像到 offset 1MiB → `qemu-img convert -c -O qcow2`。

## 4. 出 ISO（Live + 安装）
见 `scripts/make-iso.sh`：把根文件系统打成 squashfs → 加 casper 引导 →
`grub-mkrescue` 生成混合 ISO（BIOS + UEFI 都能起）。

## 5. 验证（不可跳过）
```bash
qemu-system-x86_64 -m 3072 -smp 2 -drive file=build/AveryOS.qcow2,if=virtio \
  -vnc 127.0.0.1:14 -monitor unix:/tmp/mon.sock,server,nowait
```
用 QEMU monitor `screendump` 截图取证；`systemd-analyze` 看启动耗时。

## 6. 出补丁
改动只涉及几个文件时不要重发整镜像：
```bash
avery-patch build mypatch.avgpatch   # 打包
avery-patch apply mypatch.avgpatch   # 用户侧安装（自动备份，可 rollback）
```
