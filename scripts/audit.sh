#!/bin/bash
# Copyright (c) 2026 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
# 发布前静态自检：语法 / 命令引用 / 启动项 / 图标 / 内核参数 / XML / 许可证头
cd /home/user/avery || exit 1
E=0
say() { echo "$1"; }
bad() { echo "  ✗ $1"; E=$((E+1)); }

say "== 1) 语法 =="
for f in v6/opt/avery/*.py v6/usr/local/bin/*; do
  [ -f "$f" ] || continue
  case "$f" in
    *.py) python3 -m py_compile "$f" 2>/dev/null || bad "py $f" ;;
    *) if head -1 "$f" | grep -q python3; then python3 -m py_compile "$f" 2>/dev/null || bad "py $f";
       else bash -n "$f" 2>/dev/null || bad "sh $f"; fi ;;
  esac
done

say "== 2) avery-* 命令引用 =="
for c in $(grep -rhoE '\bavery-[a-z0-9]+(-[a-z0-9]+)*' v6/opt/avery v6/usr/local/bin v6/usr/share/applications v6/etc 2>/dev/null | sort -u); do
  # 这些不是可执行命令：图标名、配置/单元/规则文件名、临时文件前缀
  case "$c" in
    avery-app|avery-cat|avery-thumb) continue;;
    avery-autologin|avery-gale|avery-iosched|avery-menu|avery-pointer|avery-touchpad|avery-testpage|avery-index|avery-bg) continue;;
    avery-files|avery-trash|avery-lock|avery-lock-bg|avery-lock-page|avery-wallpaper) continue;;
    avery-lock-*) continue;;   # 锁屏页图片 avery-lock-pw/nopw/wrong/cool/dots/authed.jpg
    avery-rec) continue;;      # /tmp/avery-rec.pid 之类运行时文件名，不是命令
  esac
  [ -f "v6/usr/local/bin/$c" ] || [ -f "v6/opt/avery/$c.py" ] || [ -f "v6/opt/avery/$c" ] || bad "命令缺失 $c"
done

say "== 3) 启动项 Exec / Icon =="
for f in v6/usr/share/applications/*.desktop; do
  cmd=$(grep -m1 '^Exec=' "$f" | cut -d= -f2 | awk '{print $1}')
  icon=$(grep -m1 '^Icon=' "$f" | cut -d= -f2)
  [ -n "$cmd" ] && { [ -x "v6/usr/local/bin/$cmd" ] || command -v "$cmd" >/dev/null 2>&1 || bad "$f Exec=$cmd 不存在"; }
  if [ -n "$icon" ] && [ "${icon#/}" != "$icon" ]; then [ -f "v6$icon" ] || bad "$f Icon=$icon 不存在"; fi
done

say "== 4) 内核参数键名 =="
for k in $(grep -rhoE '^(vm|kernel|net)\.[a-z0-9_.]+' v6/usr/local/bin/avery-boost v6/etc/sysctl.d/*.conf 2>/dev/null | sort -u); do
  [ -e "/proc/sys/$(echo "$k" | tr '.' '/')" ] || echo "  ! 本机无 $k（由运行时存在性检查兜底）"
done

say "== 5) XML 合法 =="
for x in $(find v6/etc -name '*.xml'); do
  python3 -c "import xml.etree.ElementTree as E,sys; E.parse(sys.argv[1])" "$x" 2>/dev/null || bad "xml $x"
done

say "== 6) 许可证头 =="
for f in v6/opt/avery/*.py v6/usr/local/bin/*; do
  [ -f "$f" ] || continue
  head -8 "$f" | grep -q "SPDX-License-Identifier: GPL-3.0-or-later" || bad "无许可头 $f"
done

say "== 7) 重名快捷方式 =="
dup=$(grep -h '^Name=' v6/usr/share/applications/*.desktop | sort | uniq -d)
[ -n "$dup" ] && bad "重名: $dup"

say "== 结果：$([ $E -eq 0 ] && echo 全部通过 || echo "$E 个问题") =="
exit $E
