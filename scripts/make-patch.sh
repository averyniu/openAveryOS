#!/bin/bash
# Copyright (c) 2026 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
# 生成增量补丁包（.averypatch），用户端 avery-update 直接安装，不用重装系统
# 用法：bash scripts/make-patch.sh <版本号> [变更的源码目录]
set -e
VER="${1:?用法: make-patch.sh 版本号}"
SRC="${2:-./src}"
OUT="dist/openAveryOS-patch-$VER.averypatch"
mkdir -p dist
STAGE=$(mktemp -d)
mkdir -p "$STAGE/patch"
cp -a "$SRC/opt" "$SRC/usr" "$SRC/etc" "$STAGE/patch/" 2>/dev/null || true
cat > "$STAGE/patch/apply.sh" <<'S'
#!/bin/bash
# 补丁安装脚本：以 root 运行，覆盖文件并重载服务
set -e
cd "$(dirname "$0")"
cp -a opt/. /opt/ 2>/dev/null || true
cp -a usr/. /usr/ 2>/dev/null || true
cp -a etc/. /etc/ 2>/dev/null || true
chmod +x /usr/local/bin/avery-* 2>/dev/null || true
systemctl daemon-reload 2>/dev/null || true
echo "补丁已应用，重新登录或重启后生效"
S
chmod +x "$STAGE/patch/apply.sh"
echo "$VER" > "$STAGE/patch/VERSION"
tar -C "$STAGE" -czf "$OUT" .
rm -rf "$STAGE"
echo "已生成 $OUT"
