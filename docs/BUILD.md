# 构建 openAveryOS

## 0. 环境
Ubuntu 24.04，需要：`qemu-utils e2fsprogs debugfs mtools squashfs-tools xorriso grub-pc-bin isolinux syslinux-utils python3-gi`。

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
