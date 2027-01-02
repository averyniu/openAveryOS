# openAveryOS 7

**简体中文** | [English](README.en.md)

**一个为"能当主力机"而做的桌面系统：Ubuntu 24.04 LTS 内核与驱动基座 + 自研 Xfce 桌面层 + 深度集成的 Avery AI。**

作者：**牛宗瀚Avery**
许可：**GNU General Public License v3.0 or later（GPL-3.0-or-later）**
官方仓库：`https://github.com/averyniu/openAveryOS`　　商业授权联系：`2635075393@qq.com`

## 直接下载最新版

- **发布页（推荐）**：[Releases · averyniu/openAveryOS](https://github.com/averyniu/openAveryOS/releases/latest) —— 下载最新版源码包与增量补丁
- **最新源码 ZIP**：[main 分支源码](https://github.com/averyniu/openAveryOS/archive/refs/heads/main.zip)
- **已安装 7.x 的系统在线升级**：在发布页下载对应版本的 `.avgpatch` 补丁后执行
  `sudo avery-patch apply 补丁文件名.avgpatch`（当前最新示例：`openAveryOS-7.3.5-v116.avgpatch`；
  自动备份，可用 `sudo avery-patch rollback last` 回滚）
- **云端运行包**：[cloud/（Dockerfile + 一键脚本 + 自动化冒烟）](cloud/README.md)，
  `bash cloud/run-cloud.sh` 即可在任意装了 Docker 的云端/CI 机器上把整套系统跑起来并出截图报告
- **整机镜像（x86_64）**：[Release v7.3.5 资产区](https://github.com/averyniu/openAveryOS/releases/tag/v7.3.5) 提供
  `openAveryOS-7.3.5-x86_64.iso`（Live 体验/安装盘，BIOS+UEFI）与
  `openAveryOS-7.3.5-x86_64.qcow2`（20 GiB 安装盘，QEMU/云平台直用），
  已在 QEMU 实机开机验证（首次开机语言选择 → 自动登录进桌面）；自建见 `scripts/build-full-images.sh` 与 `docs/BUILD.md`

## 实机画面（v7.3.5 最终镜像，QEMU 实测非效果图）

![首次开机语言选择页](docs/img/oobe-language.png)

*首次开机先选语言：简体中文 / English 双语同屏，不需要先懂其中一种；选完整个桌面即时切换，系统区域随之更新。*

![中文桌面](docs/img/desktop-zh-qcow2.png)

*选择中文后的完整桌面（qcow2 安装盘实测）。英文向导与英文桌面见 [README.en.md](README.en.md)。*

> 本项目以 **GPL-3.0** 发布。任何衍生作品（修改、再分发、打包进自己的发行版）
> **必须以相同协议开源**，并保留作者署名与许可证全文。

---

## 这是什么

openAveryOS 不是一个从零写的内核，也不是换个壁纸的"美化版"。它由两层组成：

| 层 | 内容 | 许可 |
|---|---|---|
| **基座** | Ubuntu 24.04 LTS（内核、驱动、图形栈、systemd） | 各自原有开源许可（GPL/LGPL/BSD/MIT/Apache 等） |
| **自研层** | 桌面壳（底部胶囊任务栏）、Avery AI、应用工坊、白板、加速引擎、清理、权限中心、工具箱、设置中心、壁纸与输入法工具、补丁系统 | **GPL-3.0-or-later，版权归牛宗瀚Avery** |

自研层每一个源文件头部都有：

```
Copyright (c) 2026-2027 牛宗瀚Avery
SPDX-License-Identifier: GPL-3.0-or-later
```

## 核心特性

- **首次开机语言选择（7.3.5 新增）**：第一次开机先选 **简体中文 / English**，整个桌面
  （胶囊任务栏、启动器、设置中心、AI 助手、工具箱、此电脑、白板、安装器等）即时切换语言，
  系统区域（locale）随之切换；之后可在「设置 → 系统 → 语言」随时改。面向海外用户，开箱即用。
- **Avery AI 深度集成**：不是网页套壳。能读写文件、执行命令、模拟鼠标键盘点击界面，
  可接豆包（火山方舟）/通义千问/DeepSeek/Kimi/智谱，也可接 **本地大模型**（Ollama、LM Studio、vLLM），
  不联网、不付费、断网可用。
- **应用工坊**：说一句"我要一个记录班级座位表的工具"，AI 直接生成可运行的小程序，
  自动做成中文应用图标，并纳入权限体系。
- **权限中心**：任何软件第一次访问摄像头/麦克风/位置/文件/网络/录屏都会弹窗征求同意，
  在「设置 → 隐私和安全」里可统一撤销。
- **疾风 Gale 加速引擎**：三档性能策略 + 内存自动回收（memguard）+ zram 压缩内存。
- **白板**：多页画布、画笔/荧光笔/橡皮、导出 PNG 与 PDF、F11 全屏，为教学与会议准备。
- **单分区设计**：整个系统一个分区，不给用户制造"哪个盘满了"的困惑；外接 U 盘可自由多分区。
- **补丁升级**：`.avgpatch` 增量补丁，双击/一条命令安装，不需要重装系统。
- **快捷键**：Super+A/S/W/B/T/E/, 等一套统一入口（见 `docs/SHORTCUTS.md`）。

## 软件生态与兼容性（现状，未实现项如实标注）

| 类别 | 现状 | 说明 |
|---|---|---|
| Linux 原生软件 | ✅ 已支持 | 基于 Ubuntu 24.04 软件源，`apt` / `.deb` 直接安装；AppImage 可直接运行；Flatpak 需自行 `apt install flatpak` 后添加 Flathub |
| Windows `.exe` | ✅ 可用（需装 Wine） | 工具箱 →「兼容层」一键安装 Wine 9（约 300 MB，可选装、不进镜像体积）；装好后在文件管理器双击 `.exe` / `.msi` 即用 `avery-wine` 启动（自动初始化前缀 + 中文字体映射）。已在 Ubuntu 24.04 基座实测 64/32 位 PE 与图形程序 |
| Android 应用 | ⚠️ 兼容层已实现，未在无 binder 环境跑通 APK | 「兼容层」一键装 Waydroid；`.apk` 关联 `avery-android`（安装/启动/列表/状态）；本沙箱为无 binder 容器，未做真机 APK 验证 |
| 开机速度 | ⚠️ 模拟环境实测 120–160 秒 | QEMU 无 KVM 纯软件模拟下从加电到桌面约 120–160 秒；真机（SSD + KVM/裸机）预期更快，但**尚未真机实测**，故不承诺"30 秒开机" |

## 多架构支持（x86_64 / ARM64）

启动时由 `avery-arch` 自动识别 CPU 架构，`avery-hwdetect` 输出 `arch_norm / arch_deb / arch_supported`，`avery-adapt` 与兼容层据此自适应（详细见 `docs/MULTIARCH.md`）：

| 架构 | 桌面与系统层 | Wine 兼容层 | Waydroid 安卓层 | 预构建镜像 |
|---|---|---|---|---|
| x86_64（x64 / amd64） | ✅ | ✅ 实测通过 | ✅（需内核 binder） | 本仓库 Releases 提供源码包与增量补丁，完整镜像由构建机产出 |
| aarch64（ARM64） | ✅ 代码级适配（架构检测 + 能力矩阵） | ❌ 不提供 | ✅（需内核 binder） | 需在 arm64 的 Ubuntu 24.04 构建机按 `docs/BUILD.md` 产出 |
| x86（32 位）/ armhf | ⚠️ 未适配 | ❌ | ❌ | 不提供 |

> 三套 CPU 架构的完整安装镜像（每套约 2–4 GB）需要各自架构的 Ubuntu 24.04 根文件系统基座，本仓库只含自研层源码，不包含这些根文件系统；因此仓库里**没有**ARM 镜像二进制，只有 x86_64 的源码/补丁与可在 ARM64 构建机上复用的构建脚本。

## 版本与标签

- 当前版本 `openAveryOS 7.3.5`（`VERSION_ID=7.3.5`，代号 Aurora，以 `/etc/os-release` 为准）
- 首次公开发布打 tag `v7.0.0`，仓库保留自第一行代码起的完整提交历史，作为原创时间证据
- 版本号规则 `主版本.次版本.修订号`，桌面大改版递增主版本

## 目录结构

```
src/usr/local/bin/      命令行工具（avery-ai、avery-forge、avery-boost、avery-clean…）
src/opt/avery/          GTK 应用（桌面壳、AI、设置、工具箱、白板、壁纸、输入法…）
src/etc/                systemd 单元、autostart、xdg 配置
src/cfg/                Xfce 配置模板（壁纸通道、合成器开关）
docs/                   架构、构建、补丁、AI 接入、权限、快捷键、第三方依赖审计
scripts/                构建与打包辅助脚本
```

## 构建

见 `docs/BUILD.md`。要点：在 Ubuntu 24.04 上准备一个 ext4 分区镜像 →
`scripts/inject.sh` 注入 `src/` → 组装 MBR/分区表 → `qemu-img convert` 出 qcow2 →
`docs/BUILD.md` 的 ISO 章节出可引导 ISO。

## 云端运行（无需 KVM / 显示器）

没有虚拟化或图形硬件的云端机器，可以用 Docker + Xvfb 跑起与整机**同一入口**
（`/usr/local/bin/avery-desktop-start`）的真实桌面会话，并自动开窗、落笔、截图、出报告：

```bash
bash cloud/run-cloud.sh            # 构建镜像 + 跑冒烟，产物在 cloud-out/
bash cloud/run-cloud.sh serve      # 常驻会话，容器内可继续操作
```

详见 [cloud/README.md](cloud/README.md)。云端镜像用于验证系统层与界面交互，不替代
QEMU 整机启动测试；容器里没有内核 binder / Wine 多架构，因此 APK 与 .exe 实测仍需实机。

## 第三方组件与合规

见 `docs/THIRD-PARTY.md`。结论摘要：
**本项目没有把任何第三方源码混进自研目录**；自研目录 100% 为原创代码。
基座系统中的 Ubuntu 组件以独立程序形式被聚合分发，保持其原有许可证与版权，
本项目不对其做静态链接或改写，因此不构成许可冲突。
文中不出现上游发行版名称作为品牌标识，仅作为技术基座说明。

## 许可证：双重许可

本项目采用 **GPL-3.0-or-later + 商业授权** 双许可模式：

| 谁 | 怎么用 | 要不要付费 | 要不要开源自己的改动 |
|---|---|---|---|
| 个人 / 学生 / 爱好者 | 装、用、随便改，自己留着 | 免费 | 不需要 |
| 企业内部部署（不对外发布） | 全公司装、内部二次开发 | **免费** | **不需要**（GPL 只在"分发"时触发） |
| 对外发布原版或修改版 | 遵守 GPL-3.0 | 免费 | 需要，且同样以 GPL-3.0 授权下游 |
| 改完闭源卖 / 整机 OEM 预装 / 用我们商标 | 签商业授权 | 按合同 | 不需要 |

- 社区版许可全文：[LICENSE](LICENSE)（GNU 官方原文，未改动一字）
- 商业授权条款：[LICENSE-COMMERCIAL.md](LICENSE-COMMERCIAL.md)
- 分发二进制时必须同时提供对应源码（即本仓库）。

**任何衍生作品若对外发布，须以相同协议开源**；不愿开源就取得商业授权。
双许可能成立的前提是版权统一，因此外部贡献需按 `CONTRIBUTING.md` 签署贡献者许可。
