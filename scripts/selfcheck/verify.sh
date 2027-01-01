#!/bin/bash
# openAveryOS 交付前自检：编译 / shell 语法 / 无桌面导入 / 关键函数
# 用法：bash scripts/selfcheck/verify.sh（任意目录下运行都可以）
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT" || exit 1
SELF="$ROOT/scripts/selfcheck"
fail=0

echo "== 1) Python 编译"
python3 -m py_compile src/opt/avery/*.py || fail=1
for f in src/usr/local/bin/avery-hwinfo src/usr/local/bin/avery-menu-labels \
         src/usr/local/bin/avery-patch src/usr/local/bin/avery-screentime; do
  python3 -m py_compile "$f" || fail=1
done
echo "   $(ls src/opt/avery/*.py | wc -l) 个面板 + 4 个 python 脚本通过"

echo "== 2) Shell 语法"
n=0
for f in src/usr/local/bin/*; do
  head -1 "$f" 2>/dev/null | grep -qE 'bash|/bin/sh' || continue
  n=$((n+1)); bash -n "$f" || { echo "   FAIL $f"; fail=1; }
done
echo "   $n 个 shell 脚本通过"

echo "== 3) 无桌面导入冒烟"
python3 "$SELF/smoke.py" | tail -1 || fail=1

echo "== 4) 关键函数"
python3 "$SELF/smoke2b.py" || fail=1

echo "== 5) Wine 兼容层实测"
bash "$SELF/wine-smoke.sh" || fail=1

echo "== 6) GUI 冒烟（白板/快捷菜单/兼容层）"
bash "$SELF/gui-smoke.sh" || fail=1

echo "== 7) 静态检查（pyflakes，可用才跑）"
if python3 -m pyflakes --version >/dev/null 2>&1; then
  python3 -m pyflakes src/opt/avery/*.py && echo "   pyflakes 全绿" || fail=1
else
  echo "   SKIP：未安装 pyflakes"
fi

echo "== 8) shellcheck（可用才跑，warning 级以上）"
if shellcheck --version >/dev/null 2>&1; then
  _sc_bad=0
  while IFS= read -r -d '' f; do
    shellcheck -S warning "$f" || _sc_bad=1
  done < <(find scripts src -name '*.sh' -print0)
  [ $_sc_bad -eq 0 ] && echo "   shellcheck 全绿" || fail=1
else
  echo "   SKIP：未安装 shellcheck"
fi

echo "== 结果"
[ $fail -eq 0 ] && echo "全部自检通过" || echo "有失败项"
exit $fail
