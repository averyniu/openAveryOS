## 7.3.5 首次开机语言选择：中文 / English（v116，2027-01-02）

本版面向海外用户：**首次开机先选系统语言——简体中文 / English**。选完整个桌面即时切换，系统区域（locale）随之切换；之后可在「设置 → 系统 → 语言」随时改。

- **首启语言页（OOBE 改造）**：`avery-oobe` 在 `ui.json` 无语言记录时，先出**双语同屏**的语言选择页（中英文案同时显示，不需要用户先懂其中一种），选定后写入 `ui.json` 并经 `avery-root set-locale` 白名单切换系统 locale，再进入原有设置向导。已选过语言的系统不受影响，直接进桌面。
- **自研层全组件 i18n（12 个）**：设置中心、胶囊任务栏、启动器、快捷菜单、控制中心、安装器、白板、此电脑、文件整理、Avery AI、工具箱、OOBE 的全部界面文案经 `L.tr()` 包装。中文为源语言，英文环境查 `ZH2EN` 词典（1023 条），未收录原样返回，不会出现空白文案。
- **AI 助手英文回复**：英文环境下系统提示词追加英文回复指令（覆盖默认中文总结规则），工具输出由 AI 用英文转述；文件整理 AI 在英文环境生成英文目录名。
- **修复真实 Bug（QEMU 实测发现，桌面层拦截点击）**：`avery-desktop-icons` 的 `fullscreen()` 使 xfwm4 把 keep_below 桌面层抬进全屏层（高于普通窗口），盖住 OOBE 并拦截鼠标点击（表现为键盘可激活、鼠标无响应）。改为 move+size_request+resize 铺满、show 后再断言 keep_below 严格置底；同时图标标签经 `L.tr` 包装并随 `ui_lang` 变化即时重建（英文桌面图标名跟随）。smoke2b v116 回归锁。
- **修复真实 Bug（QEMU 实测发现，home 属主）**：复用 rootfs 重建镜像时 `/home/avery` 与 `.config` 残留 `root:root 755`，lightdm 以 avery 身份写 `.Xauthority` 被拒 → 会话 2.4 秒退出回落 greeter，自动登录失效。`avery-firstboot` 现每次开机无条件修复 home 顶层属主（不 -R 全 home，避免扫用户文件），构建脚本同步 chown；smoke2b v116 回归锁。
- **修复真实 Bug（ui_lang 缓存键碰撞）**：en/zh 的 `ui.json` 字节数相同，连续两次写入可能落在同一 mtime 刻度（文件系统时间戳粒度有限），`(mtime_ns, size)` 缓存键碰撞导致快速切换语言后返回旧值。缓存键加入 `st_ino`（`save_json` 走 tmp+replace，ino 必变），smoke2b v116 三连快速切换实测回归锁。
- **修复真实 Bug（QEMU 实测发现，IME 步骤误报失败）**：向导「导入词库」步骤写完词盘后立即 `fcitx5-remote -r`，但首启时 fcitx5 可能尚未就绪、自定义会话未必有会话总线（`DBUS_SESSION_BUS_ADDRESS`），重载命令必失败 → 步骤被判 ✗（词其实已落盘、下次启动即生效）。改为重试 5 次（间隔 1.5s）+ best-effort：仍失败仅 stderr 提示，不再把已成功的导入判为失败。
- **逻辑耦合保护（翻译不得破坏行为）**：dock 启动器搜索词改 `_q` 字段取原始查询（不再解析翻译后的显示名）；此电脑单实例检测 grep 双语标题；快捷菜单动作 key 保持中文、渲染时才翻译；录屏/截图文件名与个人目录名保持原样（命令行校验耦合）。
- **英文日期不依赖进程 locale**：dock 英文日期用显式英文月/周数组，zh locale 下不会冒出中文月份。
- **版本标识**：os-release / lsb-release / issue / motd 升至 7.3.5（Aurora）；构建脚本默认版本 7.3.5。
- **如实标注的边界**：AI 工具描述与工具原始输出、部分独立小工具 GUI（壁纸/输入法/工坊/权限中心）本轮仍为中文文案，后续版本补齐；个人目录名保持现状以避免路径耦合。
- **回归锁**：`smoke2b.py` 新增 v116 断言（首启状态 / 词典规模 / 整串合并词条命中 / 缓存 ino / 各组件耦合保护）。
- 自检全过：verify.sh 8 步 + audit.sh 7 项全绿（含 GUI 冒烟：白板/快捷菜单/兼容面板在新 i18n 代码下构建正常）。
- **下载**：见 [Releases](https://github.com/averyniu/openAveryOS/releases/latest)（源码包、`openAveryOS-7.3.5-v116.avgpatch`、x86_64 整机镜像 ISO/qcow2）。
- **整机镜像产物与校验和**（含全部 v116 修复的最终构建）：`openAveryOS-7.3.5-x86_64.qcow2` 1,383,596,032 字节，sha256 `7bf2d7cac5ba85c8bf05045a396c3fc87521529065a184dc5c5af6fbd7bd27d8`；`openAveryOS-7.3.5-x86_64.iso` 1,386,383,360 字节，sha256 `e020f3e4522457ae866caf9911498714361c37e3fcca7941939c32ce20930c28`；`openAveryOS-7.3.5-v116.avgpatch` 168,448 字节，sha256 `b0371a8c6a1d8a7edff0b90c53d3f454e3ab6a17b4a0f28ed0b5524b2b5d20be`；`openAveryOS-7.3.5-source.zip` 6,852,974 字节，sha256 `30058bdb41ae1ad3bdf6c9a88999c6617dc651d19d893d73207a4e88f39689b8`。
- **实机验证（QEMU x86_64 TCG，最终镜像三路全过）**：qcow2 与 ISO live 首启均出双语同屏语言选择页；English 链路向导 8/8 ✓（含 IME 词库导入）→ 完整英文桌面；中文链路 8/8 ✓ → 完整中文桌面；ISO live 同路进入完整 live 桌面。截图入库 `docs/img/oobe-language.png`、`desktop-qcow2.png`（英文桌面）、`desktop-live-iso.png`。

## 7.3.4 深度审查修复（v115，2027-01-01）

本轮为人工级代码深审（非模式扫描）：精读本地 AI 网关、剪贴板守护、看门狗、桌面守护、更新入口、共享库 averylib、白板渲染核心、工具箱线程模型，修复 3 处真实缺陷：

- **配置写入竞态（数据丢失）**：`averylib.save_json` 用固定 `.tmp` 文件名——胶囊常驻进程（`avery-dock`）与设置面板是两个进程，都会写 `dock.json`，交错写入会写坏 JSON，`load_json` 回退空字典后**用户固定的应用列表被清空**。tmp 改为带 pid 后缀 + `os.replace` 原子替换（与 v113 令牌文件同一策略）。`desktop.json`（设置面板）同源修复。
- **用量统计原子化**：网关 `save_usage` 直接 `open(p,"w")`——多线程请求计数时崩溃/断电会留下写坏的一半 JSON，下次启动用量清零。已改原子覆写。
- **回归锁**：三处修复全部固化进 `smoke2b.py` v115 断言（含 save_json 双写实测、tmp 残留检查）。

审查确认无问题的部分：网关鉴权用 `hmac.compare_digest`、令牌文件 0600、补丁路径三层校验、剪贴板守护 5 秒 busy 看门狗、watchdog flock 单实例、白板脏矩形 16ms 合并刷新、工具箱工作线程均经 `GLib.idle_add` 桥接回主线程、shell 调用输入来源全部受控（X 窗口 id / 本机用户名）。

- 自检全过：verify.sh 8 步 + audit.sh 7 项全绿。
- **下载**：见 [Releases](https://github.com/averyniu/openAveryOS/releases/latest)（源码包、`openAveryOS-7.3.4-v115.avgpatch`）。

## 7.3.3 工程质量（v114，2027-01-01）

- **`scripts/audit.sh` 整个复活**：原先 `cd /home/user/avery` 硬编码旧路径（任何环境直接退出），且全部检查引用早已不存在的 `v6/` 目录结构——发布前静态自检实际从未在新结构下运行过。已改为按脚本自身定位仓库根 `src/`，7 项检查（语法 / avery-* 命令引用 / 启动项 Exec+Icon / 内核参数键名 / XML / 许可证头 / 重名快捷方式）全部真实生效，并通过核实为文件名前缀误报的 7 个引用（`avery-wallpaper-720.jpg`、`avery-gpu.conf`、`avery-gpg-*` 临时文件、`.avery-shot-marker`、`avery-guard.log`、`90-avery-nopasswd` sudoers、`.avery-fonts`）加白名单。
- **shellcheck 接入自检**：`verify.sh` 新增第 8 步（可用才跑），对 `scripts/`、`src/` 全部 `.sh`（含 profile.d 片段）做 warning 级检查；修复 `audit.sh` 中 find 输出进 for 循环等 4 处 shell 隐患，全仓 shellcheck 全绿。
- **avery-patch 全链路 E2E 固化**：`smoke2b.py` 新增真实补丁包 pack→info→apply→rollback 回归（monkeypatch 隔离 STATE/版本文件，不污染系统），验证安装生效与回滚还原字节级一致。
- 清理仓库内误留的 `__pycache__` 编译产物。
- 自检全过：verify.sh 8 步全绿（含 pyflakes + shellcheck）、audit.sh 7 项全绿、E2E 实测。
- **下载**：见 [Releases](https://github.com/averyniu/openAveryOS/releases/latest)（源码包、`openAveryOS-7.3.3-v114.avgpatch`）。

# openAveryOS 7.1 (Aurora) — 发布说明 / Release Notes

## 7.3.4 整机镜像（v115 随版，2027-01-01）

Release v7.3.4 资产区新增 x86_64 整机镜像（含 v115 全部修复，`scripts/build-full-images.sh` 全自动构建）：

- `openAveryOS-7.3.4-x86_64.iso`（1,390,837,760 B）
- `openAveryOS-7.3.4-x86_64.qcow2`（1,389,887,488 B，20 GiB 虚拟盘）

**实机验证（QEMU x86_64，TCG）**：
- qcow2 直启：开机 → 自动登录 → 完整桌面（壁纸/桌面图标/胶囊任务栏/时钟）全部正常，约 100 秒进入稳定桌面。
- ISO live：Live 会话完整进桌面，胶囊任务栏正常显示（本版修复后，旧版"TCG 下 live 胶囊不显示"的已知项一并消除）。

**本版构建修复一个关键 Bug**：构建脚本 mksquashfs 带 `-e` 排除 `/dev /run /sys /proc`，
导致 squashfs 根目录缺失这些空目录，casper 挂载 `/root/dev` 失败直接进 emergency shell
（Live 无法启动）。已改为不带排除（rootfs 中的静态设备节点保留），并在 QEMU 实测确认修复。

## 7.3.2 整机镜像（v113 随版，2027-01-01）

Release v7.3.2 资产区新增 x86_64 整机镜像（由 `scripts/build-full-images.sh` 全自动构建）：

- `openAveryOS-7.3.2-x86_64.iso`（1,391,200,256 B）
  sha256 `d799d95a02aa31d929409bf8be242601fcaf9c7964ba3007e51d6755b8511187`
  Live 体验/安装盘：BIOS + UEFI 双引导，casper 直接起桌面，菜单含"安全模式（nomodeset）"。
- `openAveryOS-7.3.2-x86_64.qcow2`（20 GiB 虚拟盘）
  sha256 见 Release 资产 digest；GRUB→内核 6.8 → systemd → lightdm 自动登录 avery → 自研桌面。
- 内容：Ubuntu 24.04 基座 + Xfce 组件 + 自研桌面全套（v109–v113 全部修复）+
  fcitx5 中文输入 + NetworkManager + ufw + Noto Sans CJK。
- **已验证（QEMU TCG 实机开机）**：qcow2 自动登录进桌面，欢迎向导/桌面图标/胶囊任务栏/时钟全部正常；
  ISO live 起桌面，壁纸与全套品牌图标正常。
- **已知问题**：ISO live 在 QEMU TCG 下胶囊与欢迎向导窗口可能不显示（进程正常运行，安装盘无此问题）；
  真机引导请在物理机/带 KVM 的环境复验。

## 7.3.2 稳健性优化（v113，2027-01-01）

- **本地 AI 网关修复**：`avery-local-api` 的令牌文件存在但内容为空/损坏时，旧版 `O_EXCL` 新建会 `FileExistsError` 直接崩掉整个网关；改为原子覆写并重新发放令牌。用量统计对被写坏的非数字计数做了归一化，不再丢那一笔用量。
- **剪贴板**：点「复制」现在检查 `set_text` 返回值；含 `\0` 或超长文本不再出现"界面显示已复制、剪贴板却是空的"。
- **应用工坊**：模型返回的应用名里带换行/引号会把 `.desktop` 写坏（启动器里整项消失），已压成单行并转义。
- **系统设置**（5 处 shell 拼接改列表参数）：头像路径含单引号/空格会复制失败甚至命令注入（改 `shutil.copyfile` + argv）；麦克风/扬声器音量、静音、试音的设备名拼接；触控板 `xinput` 调用；磁盘用量统计的 `du` 家目录未加引号（家目录带空格的用户直接没输出）。
- **静态检查全绿并固化**：`pyflakes` 对全部 29 个面板模块清零（清理 28 处未使用导入/变量），并作为 `verify.sh` 第 7 步固化进自检；`smoke2b.py` 增加 v113 断言（令牌原子覆写、复制返回值、desktop 转义、列表参数助手）。
- 自检全过：28+ 面板编译、shell 语法、关键函数断言（v109–v113）、Wine 64/32 位 PE 实测、GUI 冒烟、pyflakes。
- **下载**：见 [Releases](https://github.com/averyniu/openAveryOS/releases/latest)（源码包、`openAveryOS-7.3.2-v113.avgpatch`）。

## 7.3.1 云端运行与图标修复（v112，2027-01-01）

- **整套系统已在云端跑起来**：新增 `cloud/`（Dockerfile、`avery-cloud` 入口、`cloud_smoke.py`、`run-cloud.sh`），用 Ubuntu 24.04 + Xvfb + xfwm4 在容器里拉起与整机**同一入口** `/usr/local/bin/avery-desktop-start` 的真实桌面会话，并自动开窗、模拟鼠标落笔、截图出 `cloud-report.json`。
- **云端冒烟全过**：系统标识、xfwm4、自研桌面层、胶囊任务栏与守护、白板真实落笔、设置、控制中心、兼容层、工具箱、启动器、快捷菜单、胶囊点击启动器、CLI 共 18 项检查 `pass（核心失败 0，提示失败 0）`，截图见 `cloud-out/` 与 Release 云端验证包。
- **图标显示修复（v112 实查出的缺陷）**：
  1. `src/` 下 4 张 PNG 被误加文本版权头且 PNG 魔数损坏（`art/avery-icon.png`、`avery-toolbox.png` 三处），导致 GdkPixbuf 无法加载；已重新生成并加入 PNG 文件头校验断言。
  2. 云端镜像缺少 `librsvg2-common`，Adwaita 里 `preferences-system` 等只有 `.svg` 的图标全部加载失败 → 桌面显示菱形占位；已补齐 SVG 加载器。
  3. `avery-tune` 无条件把图标主题写成 Papirus，未安装时会退回占位图；改为探测已安装主题（Papirus > Adwaita > hicolor）。
  4. `averylib.icon_pix` / 胶囊图标解析补上 `*-symbolic` 回退；新增 `scripts/gen-icons.py` 按品牌视觉生成 28 个自研图标（`/usr/share/icons/avery` + hicolor 48/64/128），修复胶囊按钮图标对不上的问题。
- **限制（如实）**：云端镜像是验证/演示容器，不含 systemd、Wine 所需 i386 多架构与 Waydroid 所需内核 binder，不能替代 QEMU 整机启动测试与 APK/.exe 实机验证；整机 ISO 与 ARM64 镜像仍需按 `docs/BUILD.md` / `docs/MULTIARCH.md` 构建。
- **下载**：见 [Releases](https://github.com/averyniu/openAveryOS/releases/latest)（源码包、`openAveryOS-7.3.1-v112.avgpatch` 与云端验证包）。

---

## 7.3.0 更新（v111，2027-01-01）

- **白板流畅度**：离屏缓存 + 脏矩形 16ms 合并刷新 + 中点二次贝塞尔平滑 + 单点落墨；修复导出 PNG 一直报错（`Gdk.cairo_create(surface)` → `cairo.Context(surface)`）。实测 500 次移动事件 0.9ms，导出图笔迹正确。
- **胶囊交互**：窗口图标按 `.desktop` 的 StartupWMClass/Icon/通用名匹配并在后续轮询补齐；右键菜单对象保活、关闭窗口失败时用 `xdotool` 兜底；全屏隐藏按“全屏窗口是否覆盖胶囊所在显示器”判断，多屏看视频不再误藏本屏胶囊。
- **快捷菜单 / 控制中心**：修复消息侧栏被 `no_show_all` 锁死永远打不开；截图按“目录新增图片”判定，兼容 xfce4-screenshooter 自己起名，超时如实报失败。
- **安卓兼容层**：新增 `avery-android`（`--status/--launch/--install/--list/--test`）与 `.apk` 文件关联；兼容层面板增加「启动安卓」「安装 APK…」按钮与 binder 诊断。CLI 各分支已用 mock 验证；真实 APK 需内核 binder（本沙箱无）。
- **架构自适配**：新增 `avery-arch` 与 `averylib.arch_info()`；hwdetect/adapt 输出并应用架构能力矩阵；非 x86_64 自动禁用 Wine、非 x86_64/arm64 禁用 Waydroid。
- **其它**：`avery-tune` 修复 xfconf 数组/菜单路径被写成 `-s` 的 bug；启动器搜索 120ms 防抖。
- **自检**：新增 GUI 冒烟（xvfb 下真实实例化白板/快捷菜单/兼容层）与 v111 断言，`verify.sh` 全部通过。
- **限制（如实）**：本轮沙箱是无特权容器（无 KVM / systemd / binder / 20GB Ubuntu 基座），未重建整机 ISO、未跑真实 APK；未产出 ARM64 镜像二进制（见 `docs/MULTIARCH.md`）。
- **下载**：见 [Releases](https://github.com/averyniu/openAveryOS/releases/latest)（源码包 + `openAveryOS-7.3.0-v111.avgpatch`）。

---

## 7.2.0 更新：Wine 兼容层实装（v110，2027-01-01）

- **Wine 兼容层落地**：「兼容层」一键安装 Wine 9（wine64 + wine32:i386 + winetricks + 中文字体）；装完自动初始化前缀、写中文字体映射并自检。
- **`.exe` 双击可用**：新增 `avery-wine.desktop`（PE/MSI MIME 关联）与 `/etc/xdg/mimeapps.list` 默认关联，文件管理器双击 `.exe` / `.msi` 直接走 `avery-wine`；`.msi` 自动交给 `msiexec`。
- **`avery-wine` 增强**：支持 `--init` / `--test` / `--version`；自动初始化前缀（修正“先建字体目录导致 wineboot 永不执行”）；CJK 字体映射扩展到 Tahoma / MS Shell Dlg / SimSun / 微软雅黑 / 黑体 / 明体；无图形显示时自动借 `xvfb-run`。
- **兼容层界面**：状态显示 Wine 版本与前缀是否就绪；新增「测试运行」「运行 .exe…」「打开 C 盘」入口，安装后自动初始化 + 自检。
- **实测结果**（Ubuntu 24.04 基座 + Wine 9.0）：64 位与 32 位真实 PE 可执行文件输出 `AVERY_WINE_HELLO_OK` 并返回 0；`wine notepad` 图形程序正常启动；`avery-wine --test` 通过。实测已固化到 `scripts/selfcheck/wine-smoke.sh`（未装 Wine 的机器自动 SKIP），`verify.sh` 全部通过。
- **下载**：见 [Releases · averyniu/openAveryOS](https://github.com/averyniu/openAveryOS/releases/latest)（源码包 + `openAveryOS-7.2.0-v110.avgpatch` 增量补丁）。

---

## 7.1.1 维护更新（v109，2027-01-01）

- **设置页崩溃修复**：文件共享开关、查看登录记录、卸载确认、清空回收站 4 处 `AttributeError`（`L.CONF`、`self.win`、`render_apps`）已修。
- **胶囊任务栏**：右键“自动隐藏/固定显示”与设置页统一到 `autohide`，切换不再清空 `pinned/scale`；窗口按钮不再每 3 秒全量重排；`size-changed` 不再产生永不停的 300 ms 定时器；多屏定位不再被拽回主屏中心。
- **截图/录屏**：`xfce4-screenshooter -s` 改传目录（AI 截图与工具箱全屏截图恢复可用）；maim 区域截图补 `-s`；录屏失败时能看到真实 ffmpeg 报错。
- **AI 长对话**：历史裁剪不再以孤立的 `tool` 消息开头，避免 OpenAI 兼容接口 400。
- **其它**：分辨率下拉当前项错位、桌面“主文件夹”`~` 不展开、`GenericName[zh_CN]` 判断、WLAN 连接参数注入、`avery-patch rollback` 路径校验、`%%` 字面量处理。

下载：见 [Releases · averyniu/openAveryOS](https://github.com/averyniu/openAveryOS/releases/latest)（源码包 + `openAveryOS-7.1.1-v109.avgpatch` 增量补丁）。

---

发布日期：2026-12-31　　标签：`v7.1.0`　　作者：牛宗瀚Avery　　许可：GPL-3.0-or-later

## 一个包内含四件，怎么用

| 拿到的东西 | 做什么 |
| --- | --- |
| `openAveryOS-7-live.iso` | 刻到 U 盘（`dd if=...iso of=/dev/sdX bs=4M`）→ 开机向导 → 直接进 live 桌面试用，也可以装到硬盘 |
| `openAveryOS-7.qcow2` | 虚拟机镜像。`qemu-system-x86_64 -m 2048 -smp 2 -hda openAveryOS-7.qcow2`，或 Virt-Manager / VMware 里导入 |
| `openAveryOS-7-功能与优势说明.docx` | 完整功能说明书（功能、优点、许可、实测限制都在里面） |
| `openAveryOS-7-source.zip` / 本文件夹 | 全部源码，解压即可作为工程目录导入任意 AI 编程工具（Vibe Coding / Cursor / Claude Code 等） |

## 校验值（下载后先对一遍）

```
openAveryOS-7-live.iso   2628976640 B   3eba4abea1fefc7e9b3961509ba508dea1f7c5045a8b4d2b65257a7303700768
openAveryOS-7.qcow2      7370899456 B   143c7dcfcb64f7f2bdb9f374ab2d81cd61135bc7cd427f22a180744aa307edb7
```

## 这版做了什么

- **品牌彻底去上游**：`/etc/lsb-release`、`issue`、`issue.net`、`motd`、`os-release` 全部是 openAveryOS 7 (Aurora)，TTY 横幅与系统信息里不出现上游发行版名。
- **桌面壳自研化**：xfdesktop 在虚拟显卡上稳定 SIGSEGV，已用自研桌面层 `avery-desktop-icons`（Cairo 画壁纸 + 左列 6 图标）替换，锁屏脚本不再等 xfdesktop。
- **胶囊任务栏**：底部一栏放应用格、搜索、任务中心、总菜单、常用应用、系统托盘、时钟；最右侧多一个「总菜单」按钮，按一下划出二级菜单（消息侧栏 / 输入法 / 音量进度条 / 电池（仅笔记本显示）/ 任务中心 / 快速截屏 / 录屏 / 系统设置）。
- **兼容层**：工具箱 →「兼容层」提供 Wine 与 Waydroid 的一键安装器（可选装，不进 ISO 体积）。
- **AveryAI**：本地网关 `127.0.0.1:8765`（`/health`、`/v1/models`、`/v1/chat/completions`、`/v1/usage`），支持接入 workbuddy 之类的客户端按额度调用，也能挂本地大模型。
- **系统应用防删除**：系统自带开源软件受 `avery-guard-apps` 保护，误删会被拦下并提示。
- **光标精度**：关闭指针加速、光标 32px（`avery-pointer`）。

## 已知限制（不美化）

| 项 | 状态 |
| --- | --- |
| 开机默认中文输入法 | 开机后仍是 English 状态，点一次胶囊「输入法」或按 `Ctrl+Space` 即切中文，之后全局保持 |
| 30 秒开机 | 未达成。QEMU 纯软件模拟 40–60 秒，真机 SSD 未实测 |
| Wine 跑 .exe、Waydroid 跑 APK | 安装器就绪，尚未跑通真实程序（Wine 已于 7.2.0 实测跑通；Waydroid 仍未验证） |
| `Ctrl+Alt+Q` | 第一次按常常不生效，需要再按一次 |

## 怎么改、怎么重新出镜像

```bash
# 1. 装工具
sudo apt-get install -y squashfs-tools xorriso mtools grub-pc-bin qemu-utils fuse2fs

# 2. 改源码
#    自研层在 src/ 下（opt/avery/*.py、usr/local/bin/avery-*、etc/*、home/avery/.*）
#    改完注入到根文件系统镜像
sudo python3 scripts/inject.py            # 把 src/ 同步进 part30.img

# 3. 出 raw 盘 / qcow2
bash scripts/mkraw.sh 103                  # -> build/AveryOS-103.img
qemu-img convert -O qcow2 build/AveryOS-103.img openAveryOS-7.qcow2

# 4. 出 ISO
bash scripts/iso7.sh                       # -> build/openAveryOS-7-live.iso
```

## 许可与商业授权

- 社区版：**GPL-3.0-or-later**，可自由使用、修改、再分发；衍生作品必须以相同协议开源并保留署名。
- 商业授权：企业要闭源集成、二次销售，需另行购买商业许可（见 `LICENSE-COMMERCIAL.md`）。
- 第三方组件清单与许可审计：`docs/THIRD-PARTY.md`。
