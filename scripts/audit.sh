#!/bin/bash
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
# 发布前静态自检：语法 / 命令引用 / 启动项 / 内核参数 / XML / 许可证头 / 重名
# （v114 修复：原先 cd 硬编码 /home/user/avery、目录结构引用已废弃的 v6/，
#   在任何环境下都会直接退出或检查不到任何文件——已改为按脚本自身定位仓库根 src/）
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PYTHONDONTWRITEBYTECODE=1   # py_compile 不落 __pycache__，避免污染仓库与误报
E=0
say() { echo "$1"; }
bad() { echo "  ✗ $1"; E=$((E+1)); }

SRC="$ROOT/src"
if [ ! -d "$SRC/opt/avery" ]; then
  echo "✗ 找不到 $SRC/opt/avery，请在 openAveryOS 仓库内运行" >&2
  exit 1
fi

say "== 1) 语法 =="
for f in "$SRC"/opt/avery/*.py "$SRC"/usr/local/bin/*; do
  [ -f "$f" ] || continue
  case "$f" in
    *.py) python3 -m py_compile "$f" 2>/dev/null || bad "py $f" ;;
    *) if head -1 "$f" | grep -q python3; then python3 -m py_compile "$f" 2>/dev/null || bad "py $f";
       else bash -n "$f" 2>/dev/null || bad "sh $f"; fi ;;
  esac
done

say "== 2) avery-* 命令引用 =="
mapfile -t refs < <(grep -rhoE '\bavery-[a-z0-9]+(-[a-z0-9]+)*' \
  "$SRC/opt/avery" "$SRC/usr/local/bin" "$SRC/usr/share/applications" "$SRC/etc" 2>/dev/null | sort -u)
for c in "${refs[@]}"; do
  # 这些不是可执行命令：图标名、配置/单元/规则文件名、临时文件前缀
  case "$c" in
    avery-app|avery-cat|avery-thumb) continue;;
    avery-autologin|avery-gale|avery-iosched|avery-menu|avery-pointer|avery-touchpad|avery-testpage|avery-index|avery-bg) continue;;
    avery-files|avery-trash|avery-lock|avery-lock-bg|avery-lock-page|avery-wallpaper) continue;;
    avery-lock-*) continue;;   # 锁屏页图片 avery-lock-pw/nopw/wrong/cool/dots/authed.jpg
    avery-rec) continue;;      # /tmp/avery-rec.pid 之类运行时文件名，不是命令
    # 以下均为文件名/前缀而非可执行命令（v114 核实后豁免）：
    avery-wallpaper-720|avery-wallpaper-1080) continue;;  # 壁纸图片 avery-wallpaper-720.jpg
    avery-gpu) continue;;      # /etc/environment.d/avery-gpu.conf 配置文件名
    avery-gpg) continue;;      # tempfile 前缀 avery-gpg-*.xxx
    avery-shot-marker) continue;; # /tmp/.avery-shot-marker 截图探测标记
    avery-guard|avery-guard.log) continue;; # avery-guard 是 avery-guard-apps 的 pkill 前缀；.log 是日志
    avery-nopasswd) continue;; # /etc/sudoers.d/90-avery-nopasswd 文件名
    avery-fonts) continue;;    # Wine prefix 内 $PREFIX/.avery-fonts 字体标记
  esac
  [ -f "$SRC/usr/local/bin/$c" ] || [ -f "$SRC/opt/avery/$c.py" ] || [ -f "$SRC/opt/avery/$c" ] || bad "命令缺失 $c"
done

say "== 3) 启动项 Exec / Icon =="
for f in "$SRC"/usr/share/applications/*.desktop; do
  [ -f "$f" ] || continue
  cmd=$(grep -m1 '^Exec=' "$f" | cut -d= -f2 | awk '{print $1}')
  icon=$(grep -m1 '^Icon=' "$f" | cut -d= -f2)
  [ -n "$cmd" ] && { [ -x "$SRC/usr/local/bin/$cmd" ] || command -v "$cmd" >/dev/null 2>&1 || bad "$f Exec=$cmd 不存在"; }
  if [ -n "$icon" ] && [ "${icon#/}" != "$icon" ]; then [ -f "$SRC$icon" ] || bad "$f Icon=$icon 不存在"; fi
done

say "== 4) 内核参数键名 =="
mapfile -t keys < <(grep -rhoE '^(vm|kernel|net)\.[a-z0-9_.]+' \
  "$SRC/usr/local/bin/avery-boost" "$SRC"/etc/sysctl.d/*.conf 2>/dev/null | sort -u)
for k in "${keys[@]}"; do
  [ -e "/proc/sys/$(echo "$k" | tr '.' '/')" ] || echo "  ! 本机无 $k（由运行时存在性检查兜底）"
done

say "== 5) XML 合法 =="
while IFS= read -r -d '' x; do
  python3 -c "import xml.etree.ElementTree as E,sys; E.parse(sys.argv[1])" "$x" 2>/dev/null || bad "xml $x"
done < <(find "$SRC/etc" -name '*.xml' -print0 2>/dev/null)

say "== 6) 许可证头 =="
for f in "$SRC"/opt/avery/*.py "$SRC"/usr/local/bin/*; do
  [ -f "$f" ] || continue
  head -8 "$f" | grep -q "SPDX-License-Identifier: GPL-3.0-or-later" || bad "无许可头 $f"
done

say "== 7) 重名快捷方式 =="
dup=$(grep -h '^Name=' "$SRC"/usr/share/applications/*.desktop 2>/dev/null | sort | uniq -d)
[ -n "$dup" ] && bad "重名: $dup"

say "== 结果：$([ $E -eq 0 ] && echo 全部通过 || echo "$E 个问题") =="
exit $E
