#!/bin/bash
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
# GUI 冒烟：有 xvfb-run + 可用 Gtk 时在虚拟屏里真实实例化面板；没有则 SKIP。
SELF="$(cd "$(dirname "$0")" && pwd)"
if ! command -v xvfb-run >/dev/null 2>&1; then
  echo "   gui: 缺少 xvfb-run，跳过（SKIP）"
  exit 0
fi
if ! python3 -c "import gi; gi.require_version('Gtk','3.0'); from gi.repository import Gtk" >/dev/null 2>&1; then
  echo "   gui: 当前环境没有可用 Gtk，跳过（SKIP）"
  exit 0
fi
unset DISPLAY WAYLAND_DISPLAY
timeout 120 xvfb-run -a -s "-screen 0 1280x800x24" python3 "$SELF/gui_smoke.py"
rc=$?
if [ $rc -eq 124 ]; then echo "   FAIL GUI 冒烟超时"; fi
exit $rc
