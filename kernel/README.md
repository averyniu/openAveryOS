# openAveryOS 内核（自带内核路线）

Copyright (c) 2026 牛宗瀚Avery
SPDX-License-Identifier: GPL-3.0-or-later

这是 openAveryOS 的**自研内核**，目标是逐步替换 Ubuntu 内核基座，最终成为完整自有系统。
当前进度：里程碑 2（x86_64 最小可运行）已通过实机串口验证。

## 里程碑状态

| 阶段 | 内容 | 状态 |
|---|---|---|
| 1 | 骨架冻结：`arch/` 接口清单 + 架构契约 | ✅ 完成（`docs/ARCH-CONTRACT.md`，contract v1，`make check-contract` 校验通过） |
| 2 | x86_64 最小可运行：Multiboot2 → 长模式 → 串口 → 分页 → 中断 → 调度器 → init | ✅ 完成（QEMU 实机串口日志见 `docs/serial-boot.log`） |
| 3 | 图形栈：DRM/KMS → 帧缓冲 → 最小窗口系统 → 键鼠输入 | ⏳ 未开始（验收标准：显示窗口并响应点击） |
| 4 | 通用层：VFS + 文件系统、进程内存管理、网络栈、ACPI 设备抽象 | ⏳ 未开始 |
| 5 | 桌面接入：原创桌面 / 胶囊任务栏 / Avery AI 操控界面（API + MCP）、40+ 工具适配 | ⏳ 未开始 |
| 6 | arm64：交叉编译 + GIC、页表、U-Boot/UEFI、设备树 | ⏳ 未开始 |
| 7 | 工程化：增量补丁、双架构 CI、授权边界文档 | ⏳ 部分（补丁机制与双许可文档已在主仓库完成） |

## 构建与运行

```bash
cd kernel
make -s            # 生成 build/kernel.elf
make -s check-contract   # 校验架构契约符号齐全
./scripts/mkiso.sh # 生成可引导 ISO: build/openAveryOS-kernel.iso
qemu-system-x86_64 -m 256 -cdrom build/openAveryOS-kernel.iso -serial stdio -display none
```

## 已验证输出（QEMU 实机）

```
openAveryOS kernel 0.1  (arch contract v1)
CPU vendor : AuthenticAMD
Paging     : CR0.PG=1 CR4.PAE=1 EFER.LME=1 CR3=106000
Timer      : PIT 100 Hz, IRQ0 remapped to 0x20
[tim] 1/3 ... （调度器按 1 tick 时间片轮转两个任务，共 6 次切换）
KERNEL OK: serial + paging + irq + sched verified
```

## 目录

```
kernel/
├── include/avery/{types,io,arch,kprintf}.h   通用层只允许包含这些头
├── arch/x86_64/    boot.S 长模式引导、console.c 串口+VGA、mm.c 分页、
│                   irq.c PIC/PIT、ctx_switch.S 上下文切换、context.c
├── kernel/core/main.c   kmain、调度器、init
├── docs/ARCH-CONTRACT.md  架构契约（冻结接口）
└── scripts/mkiso.sh       GRUB2 ISO 打包
```
