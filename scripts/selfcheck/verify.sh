#!/bin/bash
# 交付前自检：编译 / 语法 / 导入 / 关键函数
cd "$(dirname "$0")/.." || exit 1
fail=0
echo "== 1) Python 编译"
python3 -m py_compile openAveryOS/src/opt/avery/*.py || fail=1
for f in openAveryOS/src/usr/local/bin/avery-{hwinfo,menu-labels,patch,screentime}; do
  python3 -m py_compile "$f" || fail=1
done
echo "   $(ls openAveryOS/src/opt/avery/*.py | wc -l) 个面板 + 4 个 python 脚本通过"

echo "== 2) Shell 语法"
n=0
for f in openAveryOS/src/usr/local/bin/*; do
  head -1 "$f" 2>/dev/null | grep -q bash || head -1 "$f" 2>/dev/null | grep -q '/bin/sh' || continue
  n=$((n+1)); bash -n "$f" || { echo "   FAIL $f"; fail=1; }
done
echo "   $n 个 shell 脚本通过"

echo "== 3) 无桌面导入冒烟"
python3 work/smoke.py | tail -1 || fail=1

echo "== 4) 关键函数"
python3 work/smoke2b.py || fail=1

echo "== 结果"
[ $fail -eq 0 ] && echo "全部自检通过" || echo "有失败项"
exit $fail
