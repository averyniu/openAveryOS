# 第三方依赖与许可证审计

审计时间：2026-12-30（openAveryOS 7 发布复审）　　审计人：牛宗瀚Avery　　范围：本仓库 `src/` 全部文件 + 基座系统包清单

## 一、结论（先说结果）

1. **本仓库 `src/` 目录下没有任何第三方源码**。164 个文件（其中 121 个源码/配置文件）全部为本项目原创，版权归牛宗瀚Avery，许可 GPL-3.0-or-later。
2. 基座系统使用的是发行版仓库里的**独立软件包**（GTK、Xfce、fcitx5、ImageMagick…），
   以"聚合分发"方式共存，本项目**不修改、不静态链接、不内联**它们的源码，因此各自保持原有许可。
3. 宽松许可（MIT / BSD / Apache-2.0）的组件**可以**并入 GPL 项目，不冲突；
   MPL-2.0 组件（LibreOffice、Firefox）为文件级 copyleft，**只要不改它们的文件**就不触发开源义务。
4. **未发现任何专有（闭源）代码被复制进本项目**。系统中若有厂商驱动（如 NVIDIA 二进制驱动），
   属于用户自行安装的可选组件，不随本项目源码分发。

## 二、本项目自研部分

| 目录 | 内容 | 许可 |
|---|---|---|
| `src/opt/avery/*.py` | 桌面壳、Avery AI、设置、工具箱、白板、壁纸、输入法、权限中心、应用工坊 | GPL-3.0-or-later |
| `src/usr/local/bin/avery-*` | 加速引擎、清理、内存守护、补丁、会话、快捷键、硬件检测等 | GPL-3.0-or-later |
| `src/etc/`、`src/cfg/` | systemd 单元、autostart、Xfce 配置 | GPL-3.0-or-later |
| `src/usr/share/avery/dict/industry.txt` | 行业词库（自行整理） | GPL-3.0-or-later |

## 三、运行时依赖（不随仓库分发，系统包管理器安装）

| 组件 | 许可 | 与本项目的关系 | 是否需额外处理 |
|---|---|---|---|
| GTK+ 3 | LGPL-2.1-or-later | 动态链接库调用 | 否（LGPL 允许动态链接） |
| PyGObject | LGPL-2.1-or-later | Python 绑定，动态调用 | 否 |
| cairo | LGPL-2.1 / MPL-1.1 | 图形绘制 | 否 |
| Python 3 | PSF-2.0 | 解释器 | 否 |
| Xfce 组件（xfwm4/xfdesktop/thunar 等） | GPL-2.0+ / LGPL / BSD | 作为独立进程运行 | 否 |
| fcitx5 及拼音引擎 | GPL-3.0 / LGPL-2.1 | 独立进程 | 否 |
| zenity | LGPL-3.0 | 被调用弹窗 | 否 |
| ImageMagick | ImageMagick License（Apache-2.0 兼容） | 命令行调用 | 否 |
| FFmpeg | LGPL-2.1+（发行版默认构建） | 命令行调用 | 否 |
| qpdf | Apache-2.0 | 命令行调用 | 否 |
| LibreOffice | MPL-2.0 | 独立应用 | 否（未修改其文件） |
| Firefox | MPL-2.0 | 独立应用 | 否（未修改其文件） |
| GIMP / VLC / Inkscape 等 | GPL-2.0+ / GPL-3.0+ | 独立应用 | 否 |

## 四、需要注意的两条

1. **MPL-2.0 组件**（LibreOffice、Firefox）：如果将来你修改了它们的具体文件，
   被修改的文件必须以 MPL 公开，其余部分仍可用 GPL。目前未修改，因此无义务。
2. **GPL-3 的"安装信息"条款**（§6）：本项目面向通用 PC，不做启动签名锁，
   用户可自由替换系统组件，符合要求。若将来做"锁定引导"的设备（如安全启动强制签名），
   必须随附可用于替换的密钥或方法，否则违规。

## 五、商标

系统界面不出现上游发行版名称作为品牌；`/etc/os-release` 的品牌字段为 Avery OS。
上游名称仅在文档中作为"技术基座"事实性说明出现，属于合理使用，不构成商标使用。

## 六、openAveryOS 7 发布复审补充

| 依赖 | 许可 | 结论 |
|---|---|---|
| PyGObject（GTK3 Python 绑定） | LGPL-2.1+ | 动态链接调用，本项目按 GPL 分发，兼容 |
| GTK3 / GLib / Pango / Cairo | LGPL-2.1+ | 系统库，独立进程调用，兼容 |
| Xfce4 组件（xfwm4/xfdesktop/thunar/xfce4-notifyd） | GPL-2.0+/LGPL | 作为独立程序被调用，未修改源码，兼容 |
| fcitx5 | LGPL-2.1+ | 独立守护进程，兼容 |
| ffmpeg（录屏调用） | LGPL/GPL（视构建） | 以命令行调用，未链接；Ubuntu 版为 GPL 构建，仅调用不构成衍生 |
| Firefox / LibreOffice / VLC | MPL-2.0 / MPL / GPL | 独立应用，未修改其文件，不触发额外义务 |
| Python 3.12 / Pillow / numpy | PSF / MIT-CMU / BSD | 宽松许可，可并入 GPL |

**结论**：openAveryOS 7 发布版本未混入 GPL-2.0-only、AGPL 或专有代码；
宽许可组件（MIT/BSD/Apache/PSF）与 GPL-3.0 兼容；MPL 组件以独立程序形式分发不触发文件级 copyleft。
如后续引入新第三方代码，须在本文件追加审计行后再合并。
