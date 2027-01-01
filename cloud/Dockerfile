# syntax=docker/dockerfile:1
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
# openAveryOS 7.3.0 云端镜像（amd64）
# 目标：在一台没有虚拟化、没有桌面硬件的 Linux 容器里，用 Xvfb 跑起真实的 openAveryOS 桌面会话
#       （xfwm4 + 自研桌面层 + 胶囊任务栏 + 全部 /opt/avery 应用），并可跑自动化冒烟出截图。
#
# 构建：docker build -f cloud/Dockerfile -t averyos-cloud:7.3.0 .
# 冒烟：docker run --rm -v "$PWD/cloud-out:/out" averyos-cloud:7.3.0 smoke
# 常驻：docker run --rm -it -v "$PWD/cloud-out:/out" averyos-cloud:7.3.0 serve
#
# 说明：这只是「把系统放进容器里跑」的云端验证/演示镜像，不是安装镜像。
#       真正的整机 ISO / qcow2 仍需按 docs/BUILD.md 用 Ubuntu 24.04 基座构建。

FROM ubuntu:24.04

ARG DEBIAN_FRONTEND=noninteractive
ENV LANG=zh_CN.UTF-8 \
    LANGUAGE=zh_CN:zh \
    LC_ALL=zh_CN.UTF-8 \
    LC_MESSAGES=zh_CN.UTF-8 \
    TZ=Asia/Shanghai \
    DISPLAY=:99 \
    XDG_RUNTIME_DIR=/tmp/runtime-avery \
    LIBGL_ALWAYS_SOFTWARE=1 \
    AVERY_CLOUD=1

# 1) 基座依赖：X 虚拟屏 + Xfce 窗口管理/设置 + GTK3 的 Python 绑定 + 中文字体 + 图标主题
#    图标主题用 Adwaita（avery-tune 会先探测已装主题：Papirus 未装就自动退回 Adwaita），
#    所以必须装 librsvg2-common——Adwaita 里 preferences-system / applications-utilities
#    这类图标只有 svg，缺 svg 加载器时全部渲染成占位菱形。
#    默认走腾讯云 Ubuntu 镜像源（境内构建机/云主机直连 archive.ubuntu.com 常超时）；
#    在能直连官方源的机器上可加：--build-arg APT_MIRROR=archive.ubuntu.com
ARG APT_MIRROR=mirrors.cloud.tencent.com
RUN sed -i -E "s#http://(archive|security)\.ubuntu\.com/ubuntu#http://${APT_MIRROR}/ubuntu#g" \
        /etc/apt/sources.list.d/ubuntu.sources \
    && apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates curl sudo \
        dbus dbus-x11 locales tzdata \
        xvfb xauth x11-utils x11-xserver-utils xdotool wmctrl \
        xfwm4 xfce4-settings xfconf thunar xfce4-screenshooter xfce4-terminal xfce4-notifyd \
        python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-gdkpixbuf-2.0 gir1.2-pango-1.0 \
        python3-cairo python3-pil \
        fonts-noto-cjk fontconfig librsvg2-common adwaita-icon-theme hicolor-icon-theme \
        libgl1 libegl1 libglx-mesa0 \
        procps psmisc iproute2 net-tools pciutils usbutils bc \
    && sed -i 's/^# *\(zh_CN.UTF-8 UTF-8\)/\1/' /etc/locale.gen \
    && locale-gen zh_CN.UTF-8 \
    && fc-cache -f >/dev/null 2>&1 \
    && rm -rf /var/lib/apt/lists/*

# 2) 注入 openAveryOS 自研层（与整机镜像同一套 src/ 叠加层）
COPY src/ /

# 3) 云端入口 + 自动化冒烟
COPY cloud/entry.sh /usr/local/bin/avery-cloud
COPY cloud/cloud_smoke.py /opt/avery-cloud/cloud_smoke.py

RUN chmod 755 /usr/local/bin/avery-cloud /opt/avery-cloud/cloud_smoke.py \
    && chmod 755 /usr/local/bin/* \
    && useradd -m -s /bin/bash avery \
    && mkdir -p /home/avery/.config/avery /home/avery/.local/share/avery /home/avery/Desktop /out \
    && touch /home/avery/.config/avery/.oobe-done \
    && chown -R avery:avery /home/avery /out \
    && fc-cache -f >/dev/null 2>&1 || true

USER avery
WORKDIR /home/avery

ENTRYPOINT ["/usr/local/bin/avery-cloud"]
CMD ["smoke"]
