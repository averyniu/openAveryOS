#!/bin/bash
# Copyright (c) 2026 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
# 介绍片 v81：左侧完整显示真实系统截图（不裁切），右侧配文字说明
# 画布 1920x1080 / 底色 0x0b1020；截图 1180x664 放在 (40,208)
set -e
cd /home/user/avery
FB=/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc
FR=/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc
OUT=${1:?用法: make-video3.sh 输出.mp4}
T=/tmp/user/vid3
rm -rf "$T"; mkdir -p "$T"

frame() { # $1=截图 $2=标题 $3=说明行1 $4=说明行2 $5=输出
  local img="$1" title="$2" l1="$3" l2="$4" out="$5"
  printf '%s' "$l1" > "$T/a.txt"
  printf '%s' "$l2" > "$T/b.txt"
  ffmpeg -y -loglevel error \
    -f lavfi -i "color=c=0x0b1020:s=1920x1080:d=1" \
    -i "$img" \
    -filter_complex "\
[1:v]scale=1180:664:force_original_aspect_ratio=decrease,pad=1180:664:(ow-iw)/2:(oh-ih)/2:color=0x0b1020[s];\
[0:v][s]overlay=40:208[bg];\
[bg]drawbox=x=1240:y=300:w=4:h=452:color=0xff8a4c@1:t=fill,\
drawtext=fontfile=$FB:text='AVERY OS':fontcolor=0xff8a4c:fontsize=30:x=1280:y=300,\
drawtext=fontfile=$FB:text='$title':fontcolor=white:fontsize=56:x=1280:y=356,\
drawtext=fontfile=$FR:textfile=$T/a.txt:fontcolor=0xa8b4cc:fontsize=32:x=1280:y=470,\
drawtext=fontfile=$FR:textfile=$T/b.txt:fontcolor=0xa8b4cc:fontsize=32:x=1280:y=522,\
drawtext=fontfile=$FR:text='openAveryOS 24.04 LTS · GPL-3.0-or-later':fontcolor=0x6c7690:fontsize=24:x=1280:y=790[o]" \
    -map "[o]" -frames:v 1 "$out"
}

declare -a IMG TITLE L1 L2 DUR
IMG[0]="work/v81-desk4.png"; TITLE[0]="自研桌面";      L1[0]="深蓝渐变壁纸 + 橙色 A 标";  L2[0]="胶囊任务栏 · 桌面图标各一份"; DUR[0]=4
IMG[1]="work/S4.png";        TITLE[1]="开机锁屏";      L1[1]="开机第一屏是 Avery 锁屏页"; L2[1]="密码校验交给系统登录层";     DUR[1]=3
IMG[2]="work/cc-open2.png";  TITLE[2]="控制中心";      L1[2]="免打扰 位置 飞行 投屏 省电"; L2[2]="护眼 深色 录音 计时 计算器"; DUR[2]=5

i=0
: > "$T/list.txt"
for ((k=0; k<3; k++)); do
  i=$((k+1))
  frame "${IMG[$k]}" "${TITLE[$k]}" "${L1[$k]}" "${L2[$k]}" "$T/p$i.png"
  ffmpeg -y -loglevel error -loop 1 -i "$T/p$i.png" -t "${DUR[$k]}" \
    -vf "zoompan=z='min(zoom+0.00018,1.02)':d=$((30*${DUR[$k]})):s=1920x1080:fps=30,format=yuv420p" \
    -c:v libx264 -preset veryfast -crf 20 "$T/g$i.mp4"
  echo "file '$T/g$i.mp4'" >> "$T/list.txt"
done
ffmpeg -y -loglevel error -f concat -safe 0 -i "$T/list.txt" \
  -vf "fade=t=in:st=0:d=0.4" -c:v libx264 -preset medium -crf 21 \
  -pix_fmt yuv420p -movflags +faststart "$OUT"
ls -l "$OUT"
echo VIDEO3_OK
