# 云端镜像（Docker）—— 在没有虚拟化、没有显示器的机器上跑 openAveryOS

这不是安装镜像（ISO / qcow2 仍按 `docs/BUILD.md` 构建）。它把 openAveryOS 的整套自研层
（`src/`：胶囊任务栏、自研桌面层、白板、设置、控制中心、兼容层、工具箱、AI 等）塞进
一个 Ubuntu 24.04 容器里，用 **Xvfb** 做虚拟屏，用与整机 **同一个入口**
`/usr/local/bin/avery-desktop-start` 拉起真实桌面会话，然后用自动脚本开窗、截图、出报告。
用来在云端 / CI / 没有图形界面的服务器上验证“整套系统真的能起来”。

## 里面有什么

| 层 | 内容 |
| --- | --- |
| 基座 | `ubuntu:24.04` + Xvfb / D-Bus / xfwm4 / xfce4-settings / xfconf / thunar / xfce4-screenshooter / xfce4-terminal / xfce4-notifyd + GTK3 Python 绑定（`python3-gi`、`python3-gi-cairo`、`gir1.2-gtk-3.0`、`python3-cairo`）+ Noto Sans CJK + `librsvg2-common` / `adwaita-icon-theme`（SVG 图标加载器，缺它桌面图标会显示成菱形占位） |
| 自研层 | `src/` 整棵叠加树原样拷进 `/`（`/opt/avery`、`/usr/local/bin/avery-*`、`/usr/share/applications`、`/etc/xdg`…） |
| 云端入口 | `/usr/local/bin/avery-cloud`（`cloud/entry.sh`）|
| 冒烟脚本 | `/opt/avery-cloud/cloud_smoke.py`（`cloud/cloud_smoke.py`）|

用户 `avery`，家目录 `/home/avery`，预先放好 `.config/avery/.oobe-done`（不弹首次向导）。

## 构建与运行

```bash
# 需要 docker；在仓库根目录
bash cloud/run-cloud.sh            # 构建镜像 + 跑冒烟，产物在 cloud-out/
bash cloud/run-cloud.sh build      # 只构建镜像：averyos-cloud:7.3.0
bash cloud/run-cloud.sh serve      # 构建后常驻（docker run -it，容器里是活的桌面会话）
```

等价的手动命令：

```bash
docker build -f cloud/Dockerfile -t averyos-cloud:7.3.0 .
docker run --rm -v "$PWD/cloud-out:/out" -e AVERY_CLOUD_OUT=/out averyos-cloud:7.3.0 smoke
```

## 冒烟做什么（`cloud_smoke.py`）

1. 核对 `/etc/os-release` 是 openAveryOS；
2. 核对会话进程：`xfwm4`、`avery-desktop-icons.py`、`avery-dock.py`、`avery-dock-run`；
3. 等胶囊窗口 `Avery Dock` 出现，截图 **`shot-01-desktop.png`**（壁纸 + 桌面图标 + 胶囊）；
4. 开 `avery-whiteboard.py`，用 `xdotool` 真实鼠标事件落笔一条曲线，前后截图比对出
   **`shot-02-whiteboard.png` / `shot-03-whiteboard-drawn.png`**；
5. 逐个开窗截图：设置、控制中心、兼容层、工具箱、启动器、快捷菜单；
6. 点胶囊最左侧「启动器」按钮，验证点一下真能弹出启动器（`shot-10-dock-click-launcher.png`）；
7. 跑 `avery-arch --json`、`avery-android --status`、`avery-patch --version`；
8. 写 `cloud-report.json`：每步 ok/fail、窗口几何、截图色数、耗时；核心步骤全过退出码 0。

## 产物（`cloud-out/`）

```
cloud-report.json          本次冒烟报告（steps / shots / result / dur_sec）
shot-01-desktop.png        桌面：壁纸 + 图标 + 胶囊任务栏
shot-02/03-whiteboard*.png 白板：开窗 / 落笔后
shot-settings.png     …    控制中心 / 兼容层 / 工具箱 / 启动器 / 快捷菜单 / 胶囊点击
log-*.txt                  各应用的标准输出/错误
```

## 如实说明

- 容器里没有 systemd，也没有内核级能力（无 Wine 所需 i386 多架构、无 Waydroid 需要的 binder），
  所以 **Wine 跑 `.exe`、Waydroid 跑 APK 不在这个云端镜像的覆盖范围**，这两项仍靠 `scripts/selfcheck/wine-smoke.sh`
  与实机验证。
- 这个镜像只证明“系统层跑得起来、窗口画得出来、交互有反应”，不能代替 QEMU 里的整机启动测试
  （`docs/BUILD.md` 第 5 步）。
- 镜像体积较大（带了 CJK 字体与 Xfce 组件），只用于云端验证/演示。
