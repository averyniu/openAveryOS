#!/bin/bash
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
# avery-cloud —— openAveryOS 云端容器入口
#   1) 起 Xvfb 虚拟屏（默认 1440x900x24）
#   2) 起 D-Bus 会话总线（xfconf / xfsettingsd / 通知需要）
#   3) 用与 lightdm 会话完全相同的入口 /usr/local/bin/avery-desktop-start 拉起桌面
#   4) smoke: 跑自动化冒烟（截图 + 报告）；serve: 常驻；shell: 进 bash
set -u

export DISPLAY="${DISPLAY:-:99}"
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/tmp/runtime-avery}"
export HOME="${HOME:-/home/avery}"
GEOM="${AVERY_CLOUD_GEOM:-1440x900x24}"
MODE="${1:-smoke}"
OUT="${AVERY_CLOUD_OUT:-/out}"

mkdir -p "$XDG_RUNTIME_DIR" "$HOME/.local/share/avery" "$OUT" /tmp/avery-cloud
chmod 700 "$XDG_RUNTIME_DIR" 2>/dev/null || true

log() { echo "[cloud $(date +%H:%M:%S)] $*"; }

# 1) 虚拟显示
if ! xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; then
    Xvfb "$DISPLAY" -screen 0 "$GEOM" -nolisten tcp -ac \
         +extension GLX +extension RANDR +render -noreset >/tmp/avery-cloud/xvfb.log 2>&1 &
    for _ in $(seq 1 80); do
        xdpyinfo -display "$DISPLAY" >/dev/null 2>&1 && break
        sleep 0.25
    done
fi
log "display $DISPLAY $(xdpyinfo -display "$DISPLAY" 2>/dev/null | awk '/dimensions:/{print $2}')"

# 2) D-Bus 会话总线
if [ -z "${DBUS_SESSION_BUS_ADDRESS:-}" ]; then
    eval "$(dbus-launch --sh-syntax)" || true
    export DBUS_SESSION_BUS_ADDRESS DBUS_SESSION_BUS_PID
fi
log "dbus ${DBUS_SESSION_BUS_ADDRESS:-none}"

# 3) 桌面会话（与整机 lightdm 会话同一入口）
if ! pgrep -f "[a]very-dock-run" >/dev/null 2>&1; then
    setsid /usr/local/bin/avery-desktop-start >/tmp/avery-cloud/desktop-start.log 2>&1 &
    log "desktop-start pid=$!"
fi

case "$MODE" in
  smoke)
    python3 /opt/avery-cloud/cloud_smoke.py "$OUT"
    rc=$?
    log "smoke rc=$rc"
    # 收尾：把会话进程收掉，容器干净退出
    pkill -u "$(id -u)" -f "avery-(dock|desktop-icons|dock-run|clipd|desktop-guard)" 2>/dev/null || true
    pkill -u "$(id -u)" -x xfwm4 2>/dev/null || true
    exit $rc
    ;;
  serve)
    log "serve 模式：会话常驻（Ctrl-C 退出）"
    trap 'echo; pkill -u "$(id -u)" 2>/dev/null; exit 0' INT TERM
    while :; do wait; sleep 3600 & wait $!; done
    ;;
  shell)
    exec bash
    ;;
  *)
    echo "用法: avery-cloud [smoke|serve|shell]" >&2
    exit 2
    ;;
esac
