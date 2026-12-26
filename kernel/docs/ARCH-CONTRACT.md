# openAveryOS 内核架构契约（Architecture Contract）

Copyright (c) 2026 牛宗瀚Avery
SPDX-License-Identifier: GPL-3.0-or-later

本文件是 `arch/` 目录下所有架构实现的**冻结接口清单**。任何架构（x86_64 / arm64 / 后续）
都必须实现下列符号，签名不得变更；通用层（`kernel/core/`）只允许调用这些符号，
禁止直接出现架构相关的汇编、端口操作或寄存器名。

## 1. 启动与早期初始化（`arch_init` 阶段）

| 符号 | 签名 | 语义 |
|---|---|---|
| `arch_early_init` | `void arch_early_init(uint64_t boot_info_phys)` | 建立最小可运行环境：串口/早期控制台、页表、异常向量表基址。返回时通用层可使用栈与 `kprintf` |
| `arch_halt` | `void arch_halt(void) __attribute__((noreturn))` | 永久停机（关中断 + 死循环） |
| `arch_reboot` | `void arch_reboot(void) __attribute__((noreturn))` | 重启机器 |

## 2. 控制台与调试

| 符号 | 签名 | 语义 |
|---|---|---|
| `arch_console_putc` | `void arch_console_putc(char c)` | 输出一个字节到早期控制台（x86_64: COM1 + VGA 文本；arm64: PL011） |
| `arch_console_init` | `void arch_console_init(void)` | 初始化控制台硬件 |

## 3. 中断与定时

| 符号 | 签名 | 语义 |
|---|---|---|
| `arch_irq_init` | `void arch_irq_init(void)` | 建立中断控制器（x86_64: 8259A/PIC 重映射或 APIC；arm64: GIC） |
| `arch_irq_enable` | `void arch_irq_enable(void)` | 开中断 |
| `arch_irq_disable` | `void arch_irq_disable(void)` | 关中断 |
| `arch_timer_init` | `void arch_timer_init(uint32_t hz)` | 以 `hz` 频率产生调度时钟中断 |
| `arch_timer_ticks` | `uint64_t arch_timer_ticks(void)` | 单调递增 tick 计数 |

## 4. 内存管理

| 符号 | 签名 | 语义 |
|---|---|---|
| `arch_mmu_init` | `void arch_mmu_init(void)` | 建立内核页表（恒等映射低 1GiB，后续可替换） |
| `arch_mmu_map` | `int arch_mmu_map(uint64_t virt, uint64_t phys, uint64_t size, uint32_t flags)` | 映射一段虚拟地址，失败返回负值 |
| `arch_mmu_unmap` | `int arch_mmu_unmap(uint64_t virt, uint64_t size)` | 取消映射 |
| `arch_page_alloc` | `void *arch_page_alloc(void)` | 分配一页（4KiB）物理页并返回内核虚拟地址 |

## 5. 上下文与调度

| 符号 | 签名 | 语义 |
|---|---|---|
| `arch_context_init` | `void arch_context_init(struct arch_context *ctx, void (*entry)(void *), void *arg, void *stack_top)` | 构造首次运行的上下文 |
| `arch_context_switch` | `void arch_context_switch(struct arch_context *from, struct arch_context *to)` | 保存 `from`、恢复 `to`；只保存 callee-saved 寄存器 |
| `arch_cpu_id` | `uint32_t arch_cpu_id(void)` | 当前 CPU 逻辑编号 |

## 6. 平台抽象（第二阶段）

| 符号 | 签名 | 语义 |
|---|---|---|
| `arch_platform_init` | `void arch_platform_init(void)` | x86_64: ACPI 表解析（RSDP/MADT）；arm64: 设备树解析 |
| `arch_display_init` | `int arch_display_init(struct fb_info *out)` | DRM/KMS 或 UEFI GOP 取帧缓冲；`fb_info` 定义见 `include/avery/fb.h` |
| `arch_input_init` | `void arch_input_init(void)` | 键鼠输入（x86_64: PS/2 或 USB HID；arm64: virtio-input） |

## 7. 契约约束

1. 通用层不得包含 `#include <asm/...>`，只能包含 `avery/arch.h`。
2. 所有架构实现必须通过 `make ARCH=<arch> check-contract` 校验符号齐全。
3. 新增符号必须先修改本文件并升版本（当前 `CONTRACT_VERSION = 1`）。
