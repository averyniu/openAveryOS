# openAveryOS

**一个为"能当主力机"而做的桌面系统：Ubuntu 24.04 LTS 内核与驱动基座 + 自研 Xfce 桌面层 + 深度集成的 Avery AI。**

作者：**牛宗瀚Avery**
许可：**GNU General Public License v3.0 or later（GPL-3.0-or-later）**
官方仓库：`https://github.com/<你的 GitHub 用户名>/openAveryOS`（发布时把这里换成真实地址）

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
Copyright (c) 2026 牛宗瀚Avery
SPDX-License-Identifier: GPL-3.0-or-later
```

## 核心特性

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

## 第三方组件与合规

见 `docs/THIRD-PARTY.md`。结论摘要：
**本项目没有把任何第三方源码混进自研目录**；自研目录 100% 为原创代码。
基座系统中的 Ubuntu 组件以独立程序形式被聚合分发，保持其原有许可证与版权，
本项目不对其做静态链接或改写，因此不构成许可冲突。
文中不出现上游发行版名称作为品牌标识，仅作为技术基座说明。

## 许可证

GNU General Public License v3.0 or later。全文见 [LICENSE](LICENSE)（官方原文，未改动一字）。
分发二进制时须同时提供对应源码（即本仓库）。
