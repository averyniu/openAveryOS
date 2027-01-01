#!/bin/bash
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
# 一键：构建云端镜像 → 在容器里跑真实桌面会话 + 自动化冒烟 → 产物落 cloud-out/
#   用法：bash cloud/run-cloud.sh            # 构建 + 冒烟
#         bash cloud/run-cloud.sh build      # 只构建
#         bash cloud/run-cloud.sh serve      # 构建 + 常驻会话（docker run -it）
set -e
cd "$(dirname "$0")/.."
REPO_NAME="averyos-cloud:7.3.0"
OUT="$PWD/cloud-out"

if ! command -v docker >/dev/null 2>&1; then
    echo "没有 docker，跳过（云端镜像需要 docker 构建）" >&2
    exit 2
fi

echo "== 1/2 构建 $REPO_NAME"
docker build -f cloud/Dockerfile -t "$REPO_NAME" .

case "${1:-smoke}" in
  build) echo "构建完成"; exit 0 ;;
  serve)
    mkdir -p "$OUT"; chmod 777 "$OUT"
    exec docker run --rm -it -v "$OUT:/out" -e AVERY_CLOUD_OUT=/out "$REPO_NAME" serve
    ;;
  *)
    echo "== 2/2 跑云端冒烟（Xvfb + 真实桌面会话 + 截图）"
    mkdir -p "$OUT"; chmod 777 "$OUT"
    docker run --rm -v "$OUT:/out" -e AVERY_CLOUD_OUT=/out "$REPO_NAME" smoke
    rc=$?
    echo "产物在 $OUT ："
    ls -la "$OUT" | sed -n '1,40p'
    exit $rc
    ;;
esac
