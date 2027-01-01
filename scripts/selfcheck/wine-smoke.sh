#!/bin/bash
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
# openAveryOS Wine 兼容层实测（真实运行，不是静态检查）
# - 机器上没有 wine 时输出 SKIP 并以 0 退出（构建机/CI 安全）
# - 有 wine 时：在临时 HOME 里初始化前缀 → 跑 --test → 用 mingw 编译真实 exe 再运行
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
AW="$ROOT/src/usr/local/bin/avery-wine"
SELF="$ROOT/scripts/selfcheck"

if ! command -v wine >/dev/null 2>&1; then
  echo "   wine: 未安装 Wine，跳过实测（SKIP）"
  exit 0
fi

TMPH="$(mktemp -d /tmp/avery-wine-test.XXXXXX)"
trap 'rm -rf "$TMPH"' EXIT
export HOME="$TMPH"
export WINEDEBUG="-all"
fail=0

if ! timeout 180 bash "$AW" --test >"$TMPH/test.out" 2>"$TMPH/test.err"; then
  echo "   FAIL avery-wine --test 失败:"; tail -5 "$TMPH/test.err"; fail=1
else
  echo "   $(tail -1 "$TMPH/test.out" | sed 's/（前缀.*//')"
fi

CC64="$(command -v x86_64-w64-mingw32-gcc || true)"
if [ -n "$CC64" ]; then
  "$CC64" -O2 -o "$TMPH/hello.exe" "$SELF/wine_hello.c" || fail=1
  out="$(timeout 90 bash "$AW" "$TMPH/hello.exe" 2>"$TMPH/run.err")"
  if printf '%s' "$out" | grep -q AVERY_WINE_HELLO_OK; then
    echo "   real exe: hello.exe (PE) 输出正确"
  else
    echo "   FAIL real exe 没输出 AVERY_WINE_HELLO_OK:"; tail -5 "$TMPH/run.err"; fail=1
  fi
  CC32="$(command -v i686-w64-mingw32-gcc || true)"
  if [ -n "$CC32" ]; then
    "$CC32" -O2 -o "$TMPH/hello32.exe" "$SELF/wine_hello.c" || fail=1
    out32="$(timeout 90 bash "$AW" "$TMPH/hello32.exe" 2>"$TMPH/run32.err")"
    if printf '%s' "$out32" | grep -q AVERY_WINE_HELLO_OK; then
      echo "   real exe: hello32.exe (32 位 PE) 输出正确"
    else
      echo "   FAIL 32 位 exe 没输出 AVERY_WINE_HELLO_OK:"; tail -5 "$TMPH/run32.err"; fail=1
    fi
  fi
else
  echo "   未装 mingw-w64，跳过真实 exe 编译（仅验证内置 cmd）"
fi

if [ $fail -eq 0 ]; then echo "   Wine 兼容层实测通过"; else echo "   Wine 兼容层实测失败"; fi
exit $fail
