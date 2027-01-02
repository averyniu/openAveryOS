#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
"""Avery 工具箱 · 行业工作台
按行业视角把桌面系统常用能力做成可点即用的卡片：办公文档、教育课堂、设计创意、
开发工程、影音媒体、公共事务、制造硬件、财务数据、安全隐私、系统维护。
每张卡片都对应真实命令（soffice / qpdf / convert / ffmpeg / git / sha256sum ...），
执行结果直接回显，出错也会把 stderr 贴出来，不做假动作。
"""
import os, re, sys, subprocess, threading, time, shutil

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gdk, GLib, Pango

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import averylib as L
except Exception:                     # 独立运行时也不至于崩
    class _L:
        @staticmethod
        def installed_apps(ttl=5):
            return []
        @staticmethod
        def icon_pix(*a, **k):
            return None
    L = _L()

HOME = os.path.expanduser("~")
TS = lambda: time.strftime("%Y%m%d-%H%M%S")

CSS = b"""
.side { background: #f6f7f9; border-right: 1px solid #e3e5e9; }
.side button { border-radius: 8px; padding: 7px 10px; }
.side button.on { background: #e8f0ff; }
.grp { color: #8b9099; font-size: 11px; }
.card { background: #ffffff; border: 1px solid #e6e8ec; border-radius: 12px; padding: 14px; }
.h1 { font-size: 17px; font-weight: 700; }
.h2 { font-size: 14px; font-weight: 600; }
.dim { color: #6b7280; font-size: 12px; }
.out { background: #0f1115; color: #d7e3f4; border-radius: 8px; padding: 8px; font-size: 12px; }
"""


# ------------------------------------------------------------------ 工具
def sh(cmd, timeout=120, env=None):
    """执行命令，返回 (rc, 合并输出)"""
    try:
        p = subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True,
                           text=True, timeout=timeout, env=env)
        out = (p.stdout or "") + (p.stderr or "")
        return p.returncode, out.strip()
    except subprocess.TimeoutExpired:
        return 124, L.tr("执行超时（%ss）") % timeout
    except Exception as e:
        return 1, L.tr("执行失败：%s") % e


def _uniq(path):
    """目标已存在就自动加编号，绝不覆盖用户已有文件（v106 修）"""
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    for i in range(2, 1000):
        cand = "%s-%d%s" % (stem, i, ext)
        if not os.path.exists(cand):
            return cand
    return path


def _scaffold(name):
    """项目骨架改用 Python 直接建文件：旧版把项目名拼进 shell，
    带引号/分号就能注入命令，带空格还会建到错的目录（v106 修）"""
    name = (name or "").strip() or "my-project"
    if not re.fullmatch(r"[\w.\-\u4e00-\u9fa5]{1,40}", name):
        return 1, L.tr("项目名不合法：只允许中文、字母、数字、下划线、点和短横线")
    d = os.path.expanduser(os.path.join("~/Projects", name))
    os.makedirs(d, exist_ok=True)
    readme = os.path.join(d, "README.md")
    if not os.path.exists(readme):
        with open(readme, "w", encoding="utf-8") as f:
            f.write("# %s\n\n## 说明\n\n## 运行\n" % name)
    mainpy = os.path.join(d, "main.py")
    if not os.path.exists(mainpy):
        with open(mainpy, "w", encoding="utf-8") as f:
            f.write('def main():\n    print("hello from %s")\n\n\n'
                    'if __name__ == "__main__":\n    main()\n' % name)
    listing = "\n".join(sorted(os.listdir(d)))
    return 0, "%s\n\n%s" % (d, listing)


def have(bin_name):
    return bool(shutil.which(bin_name))


def screen_size():
    rc, out = sh("xrandr --current 2>/dev/null | awk '/\\*/{print $1; exit}'")
    return out.strip() if rc == 0 and "x" in out else "1280x800"


def b(script):
    """把一段 bash 交给系统执行（批量处理用）"""
    return ["bash", "-c", script]


def _report_cmd(a):
    """文件清单报表：用 Python 生成 CSV（不依赖 find 的 -printf 方言）"""
    d, ts = a["dir"], TS()
    code = (
        "import os,time,csv,sys\n"
        "root=sys.argv[1]; ts=sys.argv[2]; rows=[]\n"
        "for dp,dn,fn in os.walk(root):\n"
        "    dn[:]=[x for x in dn if x!='.git']\n"
        "    for f in fn:\n"
        "        p=os.path.join(dp,f)\n"
        "        try: st=os.stat(p)\n"
        "        except OSError: continue\n"
        "        rows.append([os.path.relpath(p,root),os.path.splitext(f)[1] or '-',st.st_size,"
        "time.strftime('%Y-%m-%d %H:%M',time.localtime(st.st_mtime))])\n"
        "out=os.path.join(root,'清单-'+ts+'.csv')\n"
        "fh=open(out,'w',newline='',encoding='utf-8-sig')\n"
        "w=csv.writer(fh); w.writerow(['名称','类型','字节','修改时间']); w.writerows(rows[:500]); fh.close()\n"
        "print('已生成',out)\n"
        "print('共',len(rows),'项')\n"
        "for r in rows[:5]: print('  ',r[0],r[2],'字节')\n"
    )
    return ["bash", "-c", 'python3 -c %s "$1" "$2"' % _q(code), "_", d, ts]


def _q(text):
    import shlex
    return shlex.quote(text)


def _launch(ex):
    """按 .desktop 的 Exec 直接 exec（不经 shell）：路径带空格、带引号都不会被拆错，
    也不会把 Exec 里的 & | ; 当成 shell 语法执行。"""
    import shlex
    try:
        argv = shlex.split(ex)
    except Exception:
        return False
    if not argv:
        return False
    try:
        subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
        return True
    except Exception:
        return False


def _gpg_pre(pw):
    """把口令写进 0600 临时文件，供 gpg --passphrase-file 读取；
    口令不会出现在 argv（ps 可见）或 shell 命令里。"""
    import tempfile
    fd, path = tempfile.mkstemp(prefix="avery-gpg-")
    os.chmod(path, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write((pw or "") + "\n")
    return path


def _gpg(pw, args):
    """口令不放进 argv（ps 可见）也不放进 shell 字符串：写进 0600 临时文件，
    用 --passphrase-file 读取，结束即删。"""
    import tempfile
    fd, path = tempfile.mkstemp(prefix="avery-gpg-")
    try:
        os.chmod(path, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(pw + "\n")
        cmd = ["gpg", "--batch", "--yes", "--pinentry-mode", "loopback",
               "--passphrase-file", path] + args
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        return r.returncode, ((r.stdout or "") + (r.stderr or "")).strip()
    except Exception as e:
        return 1, "gpg 执行失败：%s" % e
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


# ------------------------------------------------------------------ 动作定义
# field: none | file | files | dir | text:<key>:<label>:<default>
INDUSTRIES = [
    ("office", "办公与文档", "合同、报告、表格、演示——企业日常最高频的一类操作", [
        dict(id="doc2pdf", t="文档转 PDF", d="Word / Excel / PPT / ODT 一次性转成 PDF，原目录输出",
             f="file", ext="文档|*.doc;*.docx;*.odt;*.xls;*.xlsx;*.ods;*.ppt;*.pptx;*.odp;*.txt;*.rtf",
             run=lambda a: ["soffice", "--headless", "--convert-to", "pdf", "--outdir",
                            os.path.dirname(a["file"]), a["file"]]),
        dict(id="pdfmerge", t="PDF 合并", d="选多个 PDF，按选择顺序合成一个文件", f="files",
             ext="PDF|*.pdf",
             run=lambda a: ["qpdf", "--empty", "--pages"] + a["files"] +
                           ["--", os.path.join(os.path.dirname(a["files"][0]), "合并-" + TS() + ".pdf")]),
        dict(id="pdfenc", t="PDF 加密", d="给 PDF 加打开密码（AES-256），适合合同、病历、卷宗",
             f="file", ext="PDF|*.pdf",
             run=lambda a: ["qpdf", "--encrypt", a["pw"], a["pw"], "256", "--", a["file"],
                            a["file"].rsplit(".", 1)[0] + "-加密.pdf"]),
        dict(id="pdfsplit", t="PDF 拆页", d="每个页面导出为单独 PDF，便于单页归档/送审",
             f="file", ext="PDF|*.pdf",
             run=lambda a: ["qpdf", "--split-pages", a["file"],
                            a["file"].rsplit(".", 1)[0] + "-页"]),
        dict(id="rename", t="批量重命名", d="按“前缀-序号”重排目录内文件，避免人工一个个改",
             f="dir", run=lambda a: b(
                 'cd %s || exit 2; i=1; for f in *; do [ -f "$f" ] || continue; '
                 'ext="${f##*.}"; mv -n -- "$f" "%s-$(printf %%03d $i).$ext"; i=$((i+1)); done; '
                 'ls -1 | head -20' % (_q(a["dir"]), a["prefix"]))),
    ]),
    ("edu", "教育课堂", "备课、上课、录课、布置作业需要的轻量工具", [
        dict(id="shot", t="全屏截图", d="立即截取整屏，存到图片目录，方便做课件",
             f="none", run=lambda a: b('mkdir -p ~/Pictures && cd ~/Pictures || exit 2; '
                                       'touch /tmp/.avery-shot-marker; '
                                       'xfce4-screenshooter -f -s . >/dev/null 2>&1; '
                                       'f=$(find . -maxdepth 1 -name "*.png" '
                                       '-newer /tmp/.avery-shot-marker -print | head -1); '
                                       'rm -f /tmp/.avery-shot-marker; '
                                       '[ -n "$f" ] && ls -l "$f" || echo "截图失败：没有生成文件"')),
        dict(id="rec", t="录制屏幕", d="录 30 秒整屏视频（MP4），讲题、演示、答疑都能用",
             f="none", run=lambda a: b(
                 'mkdir -p ~/视频 ~/Videos; cd ~/Videos; '
                 'ffmpeg -y -f x11grab -framerate 25 -video_size %s -i :0.0 -t 30 '
                 '-c:v libx264 -crf 26 -preset ultrafast 录屏-%s.mp4 2>&1 | tail -5; '
                 'ls -lh 录屏-%s.mp4' % (screen_size(), TS(), TS()))),
        dict(id="handout", t="生成讲义模板", d="一键生成带标题、要点、作业栏的 Markdown 讲义",
             f="text:title:讲义标题:第 1 课", run=lambda a: b(
                 'mkdir -p ~/Documents/讲义; f=~/Documents/讲义/"%s".md; '
                 'printf "# %s\\n\\n## 学习目标\\n- \\n\\n## 知识点\\n1. \\n\\n## 例题\\n\\n\\n## 课堂练习\\n- [ ] \\n\\n## 作业\\n- [ ] \\n" '
                 '> "$f"; echo "$f"; head -6 "$f"' % (a["title"], a["title"]))),
    ]),
    ("design", "设计创意", "做图前后的批量处理，省掉几百次手工点击", [
        dict(id="imgconv", t="图片批量转格式", d="整个目录统一转 PNG / JPG / WEBP",
             f="dir", run=lambda a: b(
                 'cd %s || exit 2; n=0; for f in *.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff; do '
                 '[ -f "$f" ] || continue; convert "$f" "${f%%.*}.%s" && n=$((n+1)); done; '
                 'echo "转换完成：$n 个"' % (_q(a["dir"]), a["fmt"].lower()))),
        dict(id="resize", t="批量缩放", d="按宽度等比缩放（做网页图、电商主图常用）",
             f="dir", run=lambda a: b(
                 'cd %s || exit 2; mkdir -p resized; n=0; for f in *.jpg *.jpeg *.png *.webp; do '
                 '[ -f "$f" ] || continue; convert "$f" -resize %sx resized/"$f" && n=$((n+1)); done; '
                 'echo "缩放完成：$n 个 → resized/"; ls resized | head -10' % (_q(a["dir"]), a["w"]))),
        dict(id="watermark", t="批量加水印", d="右下角加文字水印，内部资料、样品图防外流",
             f="dir", run=lambda a: b(
                 'cd %s || exit 2; mkdir -p watermarked; n=0; '
                 'for f in *.jpg *.jpeg *.png; do [ -f "$f" ] || continue; '
                 'convert "$f" -gravity southeast -fill "rgba(255,255,255,0.65)" '
                 '-pointsize 28 -annotate +24+24 "%s" watermarked/"$f" && n=$((n+1)); done; '
                 'echo "已加水印：$n 个 → watermarked/"' % (_q(a["dir"]), a["text"]))),
        dict(id="font", t="安装字体", d="把 .ttf/.otf 装进系统字体目录，设计/排版立即可用",
             f="files", ext="字体|*.ttf;*.otf;*.ttc",
             run=lambda a: b('mkdir -p ~/.fonts; cp -n %s ~/.fonts/; fc-cache -f >/dev/null 2>&1; '
                             'echo "已安装："; ls -1 ~/.fonts | tail -10'
                             % " ".join('"%s"' % x for x in a["files"]))),
    ]),
    ("dev", "开发工程", "写代码、拉仓库、查端口，环境一把配好", [
        dict(id="ssh", t="生成 SSH 密钥", d="ed25519 密钥对，用于 Git 平台与服务器登录",
             f="text:mail:邮箱或备注:dev@example.com", run=lambda a: b(
                 'mkdir -p ~/.ssh; chmod 700 ~/.ssh; k=~/.ssh/id_ed25519; '
                 '[ -f "$k" ] && k=~/.ssh/id_ed25519_%s; '
                 'ssh-keygen -t ed25519 -C "%s" -N "" -f "$k" >/dev/null && '
                 'echo "私钥：$k"; echo "公钥："; cat "$k.pub"' % (TS(), a["mail"]))),
        dict(id="gitinit", t="目录纳入 Git", d="初始化仓库并做第一次提交（本地，不联网）",
             f="dir", run=lambda a: b(
                 'cd %s || exit 2; git init -q 2>/dev/null; git add -A; '
                 'git -c user.name=Avery -c user.email=avery@localhost commit -qm "init: %s" 2>&1 | tail -3; '
                 'git log --oneline -3; git status -s | head -5' % (_q(a["dir"]), TS()))),
        dict(id="ports", t="端口占用", d="列出本机监听端口与对应进程，排查“端口被占”",
             f="none", run=lambda a: b("ss -ltnp 2>/dev/null | head -25")),
        dict(id="scaffold", t="生成项目骨架", d="建目录 + README + 入口文件，开工不用从空文件夹开始",
             f="text:name:项目名:my-project", run=lambda a: _scaffold(a["name"])),
    ]),
    ("media", "影音媒体", "转码、提取、抽帧，自媒体和会议记录都用得上", [
        dict(id="transcode", t="视频转 MP4", d="统一成 H.264 + AAC 的 MP4，兼容性最好",
             f="file", ext="视频|*.mp4;*.mov;*.mkv;*.avi;*.flv;*.webm;*.m4v;*.wmv",
             run=lambda a: ["ffmpeg", "-y", "-i", a["file"], "-c:v", "libx264", "-crf", "23",
                            "-preset", "veryfast", "-c:a", "aac",
                            _uniq(a["file"].rsplit(".", 1)[0] + "-转码.mp4")]),
        dict(id="audio", t="提取音频", d="从视频里抽出 MP3，做播客、听写、会议纪要",
             f="file", ext="视频|*.mp4;*.mov;*.mkv;*.avi;*.flv;*.webm",
             run=lambda a: b('out="%s.mp3"; ffmpeg -y -i "%s" -vn -map 0:a:0? -q:a 2 "$out" 2>&1 | tail -3; '
                             'if [ -s "$out" ]; then echo "已生成：$out"; ls -lh "$out"; '
                             'else echo "这个视频没有音频轨道，无法提取声音"; rm -f "$out"; fi'
                             % (a["file"].rsplit(".", 1)[0], a["file"]))),
        dict(id="frames", t="视频抽帧", d="每 N 秒存一张图，做封面、课件、字幕校对",
             f="file", ext="视频|*.mp4;*.mov;*.mkv;*.avi", run=lambda a: b(
                 'd="%s-帧"; mkdir -p "$d"; ffmpeg -y -i "%s" -vf fps=1/%s "$d/frame-%%04d.jpg" 2>&1 | tail -3; '
                 'echo "帧数：$(ls "$d" | wc -l)"' % (a["file"].rsplit(".", 1)[0], a["file"], a["sec"]))),
        dict(id="v720", t="压缩到 720p", d="体积大降、清晰度够用，适合发群、上传平台",
             f="file", ext="视频|*.mp4;*.mov;*.mkv;*.avi", run=lambda a: [
                 "ffmpeg", "-y", "-i", a["file"], "-vf", "scale=-2:720",
                 "-c:v", "libx264", "-crf", "26", "-preset", "veryfast", "-c:a", "aac",
                 a["file"].rsplit(".", 1)[0] + "-720p.mp4"]),
    ]),
    ("public", "公共事务", "政务、法务、医疗这类“要留痕、要归档”的场景", [
        dict(id="archive", t="文档归档整理", d="按文件类型自动分目录，并生成 manifest 索引表",
             f="dir", run=lambda a: b(
                 'cd %s || exit 2; for f in *; do [ -f "$f" ] || continue; '
                 'e="${f##*.}"; [ "$f" = "$e" ] && e=其他; mkdir -p "$e"; '
                 'mv -n "$f" "$e"/ 2>/dev/null; done; '
                 '{ echo "相对路径,大小(字节),修改时间"; '
                 'find . -type f ! -name manifest.csv -printf "%%P,%%s,%%TY-%%Tm-%%Td %%TH:%%TM\\n"; } > manifest.csv; '
                 'echo "归档完成，索引：$(pwd)/manifest.csv"; head -8 manifest.csv' % _q(a["dir"]))),
        dict(id="hash", t="文件指纹清单", d="对目录内每个文件算 SHA256，做证据固化与防篡改", f="dir",
             run=lambda a: b(
                 'cd %s || exit 2; find . -type f -print0 | sort -z | xargs -0 sha256sum > 指纹-%s.txt 2>/dev/null; '
                 'echo "已生成 指纹-%s.txt（$(wc -l < 指纹-%s.txt) 个文件）"; head -4 指纹-%s.txt'
                 % (_q(a["dir"]), TS(), TS(), TS(), TS()))),
        dict(id="report", t="文件清单报表", d="输出名称/大小/时间的 CSV，交给同事或上级查阅", f="dir",
             run=_report_cmd),
    ]),
    ("hw", "制造硬件", "车间、产线、维修台：看设备、看串口、看温度、打测试页", [
        dict(id="usb", t="外设清单", d="USB 与 PCI 设备一览，判断设备有没有被系统认到", f="none",
             run=lambda a: b('echo "== USB =="; lsusb 2>/dev/null; echo; echo "== PCI 摘要 =="; '
                             'lspci 2>/dev/null | head -15')),
        dict(id="serial", t="串口设备", d="列出 /dev/ttyUSB*、ttyACM*，烧录、调试、接仪表都用它", f="none",
             run=lambda a: b('ls -l /dev/ttyUSB* /dev/ttyACM* /dev/ttyS0 2>/dev/null || '
                             'echo "当前没有串口设备（插上 USB 转串口后会出现在这里）"')),
        dict(id="cam", t="摄像头检查", d="列出摄像头与支持的分辨率，远程巡检、视频会议前先看", f="none",
             run=lambda a: b('v4l2-ctl --list-devices 2>/dev/null || echo "没有检测到摄像头"')),
        dict(id="prt", t="打印测试页", d="打印机联调：发一页带主机名与时间的测试页", f="none",
             run=lambda a: b('f=/tmp/avery-testpage.txt; '
                             '{ echo "openAveryOS 7 打印测试页"; echo; echo "主机：$(hostname)"; '
                             'echo "时间：$(date "+%F %T")"; echo; echo "如果这页打得清楚，打印机已就绪。"; } > $f; '
                             'lp "$f" 2>&1; lpstat -p 2>/dev/null | head -5')),
        dict(id="temp", t="温度与风扇", d="读主板与 CPU 温度传感器，判断散热是否正常", f="none",
             run=lambda a: b('for z in /sys/class/thermal/thermal_zone*/temp; do '
                             '[ -f "$z" ] || continue; t=$(cat $z); echo "$(basename $(dirname $z)): $((t/1000))℃"; done; '
                             'command -v sensors >/dev/null && sensors 2>/dev/null | head -12 || '
                             'echo "（未装 lm-sensors，仅显示内核热区）"')),
    ]),
    ("data", "财务数据", "台账、报表、对账：小工具替代手工 Excel 操作", [
        dict(id="csvstat", t="CSV 汇总统计", d="每列的求和、均值、最大值、空值数，对账第一步", f="file",
             ext="表格|*.csv;*.txt", run=lambda a: b(
                 '''python3 - "$1" <<'PY'
import csv,sys
p=sys.argv[1]
rows=list(csv.reader(open(p,newline='',encoding='utf-8-sig')))
if not rows: print("空文件"); raise SystemExit
head=rows[0]; body=rows[1:]
print("列数 %d，数据行 %d" % (len(head), len(body)))
for i,h in enumerate(head):
    vals=[r[i] for r in body if i<len(r)]
    nums=[]; empty=0
    for v in vals:
        v=v.strip()
        if not v: empty+=1; continue
        try: nums.append(float(v.replace(",","")))
        except: pass
    if nums:
        print("%-14s 数值%d个 合计%.2f 均值%.2f 最大%.2f 空%d" % (h[:14],len(nums),sum(nums),sum(nums)/len(nums),max(nums),empty))
    else:
        print("%-14s 文本%d个 空%d" % (h[:14],len(vals)-empty,empty))
PY''' .replace('"$1"', _q(a["file"])))),
        dict(id="xls2csv", t="表格转 CSV", d="Excel / ODS 转 CSV，便于脚本批处理与入库", f="file",
             ext="表格|*.xls;*.xlsx;*.ods", run=lambda a: ["soffice", "--headless", "--convert-to", "csv",
                                                          "--outdir", os.path.dirname(a["file"]), a["file"]]),
        dict(id="dedup", t="CSV 去重排序", d="去掉重复行并排序，导出干净数据", f="file", ext="表格|*.csv",
             run=lambda a: b('f=%s; { head -1 "$f"; tail -n +2 "$f" | sort -u; } > "${f%%.*}-去重.csv"; '
                             'echo "原始 $(wc -l < "$f") 行 → 去重后 $(wc -l < "${f%%.*}-去重.csv") 行"; '
                             'head -5 "${f%%.*}-去重.csv"' % _q(a["file"]))),
    ]),
    ("sec", "安全隐私", "加密、脱敏、防火墙：把“别外泄”落到操作上", [
        dict(id="gpg", t="文件加密", d="对称加密（口令），发给别人前先加一层", f="file",
             run=lambda a: b('r=$(gpg --batch --pinentry-mode loopback --passphrase-file '
                            '"$AVERY_GPG_PW" -c %s 2>&1); rc=$?; echo "$r"; '
                            '[ $rc -eq 0 ] && ls -l %s.gpg || echo "加密失败 rc=$rc"'
                            % (_q(a["file"]), _q(a["file"]))),
             pre=lambda a: _gpg_pre(a["pw"])),
        dict(id="ungpg", t="文件解密", d="用口令解开 .gpg 文件", f="file",
             run=lambda a: b('out=%s.解密; r=$(gpg --batch --pinentry-mode loopback --passphrase-file '
                            '"$AVERY_GPG_PW" -o "$out" -d %s 2>&1); rc=$?; echo "$r"; '
                            '[ $rc -eq 0 ] && ls -l "$out" || echo "解密失败 rc=$rc"'
                            % (_q(a["file"]), _q(a["file"]))),
             pre=lambda a: _gpg_pre(a["pw"])),
        dict(id="strip", t="去除图片元数据", d="清掉 GPS、机身、时间等 EXIF，发图前脱敏", f="dir",
             run=lambda a: b('cd %s || exit 2; mkdir -p 脱敏; n=0; '
                             'for f in *.jpg *.jpeg *.png; do [ -f "$f" ] || continue; '
                             'convert "$f" -strip 脱敏/"$f" && n=$((n+1)); done; '
                             'echo "已脱敏：$n 个 → 脱敏/"' % _q(a["dir"]))),
        dict(id="fw", t="防火墙状态", d="看入站规则是放行还是拒绝，公网机器必查", f="none",
             run=lambda a: b("sudo -n ufw status verbose 2>/dev/null || systemctl is-active ufw 2>/dev/null")),
    ]),
    ("sys", "系统维护", "体检、清理、备份、更新——主力机长期稳定的底盘", [
        dict(id="checkup", t="系统体检", d="CPU/内存/磁盘/负载/温度/更新数，一屏看完", f="none",
             run=lambda a: b('echo "主机：$(hostname)   系统：$(. /etc/os-release; echo $PRETTY_NAME)"; '
                             'echo "内核：$(uname -r)"; echo "运行：$(uptime -p)"; echo; '
                             'echo "== 磁盘 =="; df -h / | tail -1; echo; echo "== 内存 =="; free -h | head -3; '
                             'echo; echo "== 负载 =="; cat /proc/loadavg; echo; echo "== 待更新包 =="; '
                             'apt list --upgradable 2>/dev/null | grep -c upgradable || true')),
        dict(id="clean", t="清理缓存", d="清 APT 缓存、缩略图缓存、回收站，安全不删文档", f="none",
             run=lambda a: b('before=$(df -k / | awk "NR==2{print $4}"); '
                             'sudo -n apt-get clean >/dev/null 2>&1; rm -rf ~/.cache/thumbnails/* 2>/dev/null; '
                             'rm -rf ~/.local/share/Trash/files/* 2>/dev/null; '
                             'after=$(df -k / | awk "NR==2{print $4}"); '
                             'echo "释放：$(( (after-before)/1024 )) MB"; df -h / | tail -1')),
        dict(id="backup", t="备份我的资料", d="打包桌面/文档/图片/视频到家目录，出 tar.gz", f="none",
             run=lambda a: b('o=~/Avery备份-%s.tar.gz; '
                             'tar czf "$o" -C ~ Desktop Documents 图片 Pictures 视频 Videos 2>/dev/null '
                             '|| tar czf "$o" -C ~ Desktop Documents 2>/dev/null; '
                             'ls -lh "$o"' % TS())),
        dict(id="smart", t="磁盘健康", d="读 SMART 自检结果，提前发现硬盘要坏", f="none",
             run=lambda a: b('d=$(lsblk -no PKNAME $(findmnt -no SOURCE /) 2>/dev/null | head -1); '
                             '[ -z "$d" ] && d=sda; echo "磁盘：/dev/$d"; '
                             'sudo -n smartctl -H /dev/$d 2>&1 | tail -3; '
                             'sudo -n smartctl -A /dev/$d 2>/dev/null | head -8')),
        dict(id="upd", t="检查更新", d="列出可升级的包数量（真正升级请到设置→系统）", f="none",
             run=lambda a: b('echo "正在刷新软件源…"; sudo -n apt-get update -qq 2>&1 | tail -3; '
                             'n=$(apt list --upgradable 2>/dev/null | grep -c upgradable); echo "可升级：$n 个"; '
                             'apt list --upgradable 2>/dev/null | grep upgradable | head -8')),
    ]),
]

INDUSTRIES.append(("avery", "Avery 自带工具", "系统自研的一整套工具：白板、应用工坊、权限中心、加速、清理、壁纸、输入法、卸载、补丁", [
    dict(id="wb", t="白板（教学 / 开会）", d="多页画布 · 画笔/荧光笔/橡皮 · 导出 PNG 与 PDF · F11 全屏",
         f="none", run=lambda a: b('setsid avery-whiteboard >/dev/null 2>&1 & echo "白板已打开"')),
    dict(id="forge", t="应用工坊（AI 写软件）", d="说一句话，让 Avery AI 给你生成一个专属小程序，自动做成应用图标",
         f="none", run=lambda a: b('setsid avery-forge >/dev/null 2>&1 & echo "应用工坊已打开"')),
    dict(id="perm", t="权限中心", d="查看 / 撤销每个软件对摄像头、麦克风、文件、网络的授权",
         f="none", run=lambda a: b('setsid avery-permctl gui >/dev/null 2>&1 & echo "权限中心已打开"')),
    dict(id="boost", t="加速引擎 · 疾风 Gale", d="三档性能模式，一键提速并释放内存",
         f="none", run=lambda a: b('setsid avery-boost-gui >/dev/null 2>&1 & echo "加速面板已打开"')),
    dict(id="clean", t="一键清理", d="包缓存 / 缓存 / 日志 / 回收站 / 内存，只清可再生成的临时数据（不可还原）",
         f="none", run=lambda a: b('setsid avery-clean-gui >/dev/null 2>&1 & echo "清理面板已打开"')),
    dict(id="wall", t="壁纸与锁屏", d="桌面壁纸与锁屏壁纸分别设置，支持任意本地图片",
         f="none", run=lambda a: b('setsid avery-wallpaper >/dev/null 2>&1 & echo "壁纸设置已打开"')),
    dict(id="ime", t="输入法设置", d="候选词数量、模糊音、云拼音、行业词库导入",
         f="none", run=lambda a: b('setsid avery-ime >/dev/null 2>&1 & echo "输入法设置已打开"')),
    dict(id="uninst", t="卸载软件", d="只列出自己装的软件，系统组件自动过滤，卸载前二次确认",
         f="none", run=lambda a: b('setsid avery-uninstall >/dev/null 2>&1 & echo "卸载面板已打开"')),
    dict(id="patch", t="补丁升级", d="查看已装补丁与可用补丁，不需要重装系统",
         f="none", run=lambda a: b('avery-patch list 2>&1 | head -12')),
    dict(id="keys", t="快捷键速查", d="Super 组合键一览，随时可以打印或截图保存",
         f="none", run=lambda a: b('avery-shortcuts --help >/dev/null 2>&1 & echo "快捷键表已弹出"')),
]))
INDUSTRIES.append(("apps", "开源软件", "已安装的开源软件按用途分组，点图标直接启动（图标与名称保留原作者版本）", []))
# 上面这条是「快捷方式」类页面，由 page_open_apps 动态生成


FIELDS = {
    "file": ("选择文件", None),
    "files": ("选择文件（可多选）", None),
    "dir": ("选择文件夹", None),
    "none": ("", None),
}


class Card:
    """一张功能卡：标题 + 说明 + 参数 + 执行 + 输出"""

    def __init__(self, win, spec):
        self.win = win
        self.spec = spec
        self.arg = None
        self.files = []
        self.texts = {}

    def build(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.get_style_context().add_class("card")
        h = Gtk.Label(label=L.tr(self.spec["t"])); h.set_xalign(0)
        h.get_style_context().add_class("h2")
        box.pack_start(h, False, False, 0)
        d = Gtk.Label(label=L.tr(self.spec["d"])); d.set_xalign(0); d.set_line_wrap(True)
        d.get_style_context().add_class("dim")
        box.pack_start(d, False, False, 0)

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        f = self.spec["f"]
        if f in ("file", "files", "dir"):
            btn = Gtk.Button(label=L.tr(FIELDS[f][0]))
            btn.connect("clicked", self.pick)
            row.pack_start(btn, False, False, 0)
            self.lbl = Gtk.Label(label=L.tr("未选择")); self.lbl.set_xalign(0)
            self.lbl.get_style_context().add_class("dim")
            row.pack_start(self.lbl, True, True, 0)
        elif f.startswith("text:"):
            _, key, label, default = f.split(":", 3)
            lb = Gtk.Label(label=L.tr(label)); lb.set_xalign(0)
            row.pack_start(lb, False, False, 0)
            e = Gtk.Entry(); e.set_text(default); e.set_width_chars(18)
            self.texts[key] = e
            row.pack_start(e, True, True, 0)
        # 口令/数字/前缀等附加参数
        extra = {"pdfenc": ("pw", "打开密码", "avery123"), "gpg": ("pw", "口令", "avery123"),
                 "ungpg": ("pw", "口令", "avery123"), "rename": ("prefix", "前缀", "文件"),
                 "resize": ("w", "宽度px", "1920"), "watermark": ("text", "水印文字", "Avery 内部资料"),
                 "imgconv": ("fmt", "目标格式", "png"), "frames": ("sec", "间隔秒", "2")}.get(self.spec["id"])
        if extra:
            k, lb, dv = extra
            l2 = Gtk.Label(label=L.tr(lb)); l2.set_xalign(0)
            row.pack_start(l2, False, False, 0)
            e2 = Gtk.Entry(); e2.set_text(dv); e2.set_width_chars(12)
            self.texts[k] = e2
            row.pack_start(e2, False, False, 0)
            if k == "pw":
                e2.set_visibility(False)
        run = Gtk.Button(label=L.tr("执行"))
        run.get_style_context().add_class("suggested-action")
        run.connect("clicked", self.do_run)
        row.pack_end(run, False, False, 0)
        box.pack_start(row, False, False, 0)

        self.out = Gtk.Label(label="")
        self.out.set_xalign(0); self.out.set_selectable(True)
        self.out.set_line_wrap(True)
        self.out.set_ellipsize(Pango.EllipsizeMode.END)
        self.out.set_lines(10)
        self.out.get_style_context().add_class("out")
        self.out.set_no_show_all(True)
        box.pack_start(self.out, False, False, 0)
        return box

    # -------------------------------------------------- 参数
    def pick(self, *_):
        f = self.spec["f"]
        kind = Gtk.FileChooserAction.SELECT_FOLDER if f == "dir" else Gtk.FileChooserAction.OPEN
        dlg = Gtk.FileChooserDialog(title=L.tr(FIELDS[f][0]), parent=self.win, action=kind)
        dlg.add_buttons(L.tr("取消"), Gtk.ResponseType.CANCEL, L.tr("确定"), Gtk.ResponseType.OK)
        dlg.set_select_multiple(f == "files")
        if self.spec.get("ext"):
            name, pat = self.spec["ext"].split("|", 1)
            flt = Gtk.FileFilter(); flt.set_name(L.tr(name))
            for p in pat.split(";"):
                flt.add_pattern(p)
            dlg.add_filter(flt)
            fa = Gtk.FileFilter(); fa.set_name(L.tr("全部文件")); fa.add_pattern("*")
            dlg.add_filter(fa)
        if f == "dir":
            dlg.set_current_folder(HOME)
        if dlg.run() == Gtk.ResponseType.OK:
            if f == "files":
                self.files = dlg.get_filenames()
                self.lbl.set_text(L.tr("已选 %d 个文件") % len(self.files))
            else:
                self.arg = dlg.get_filename()
                self.lbl.set_text(os.path.basename(self.arg) or self.arg)
        dlg.destroy()

    def collect(self):
        a = {"file": self.arg, "dir": self.arg, "files": self.files}
        for k, e in self.texts.items():
            a[k] = e.get_text().strip()
        return a

    # -------------------------------------------------- 执行
    def do_run(self, *_):
        a = self.collect()
        f = self.spec["f"]
        if f in ("file", "dir") and not a.get("file"):
            return self.show(L.tr("请先选择文件夹") if f == "dir" else L.tr("请先选择文件"), True)
        if f == "files" and not a["files"]:
            return self.show(L.tr("请先选择文件"), True)
        if f == "files" and len(a["files"]) < 2 and self.spec["id"] == "pdfmerge":
            return self.show(L.tr("PDF 合并至少需要选择 2 个文件"), True)
        env, pre = None, None
        if self.spec.get("pre"):
            pre = self.spec["pre"](a)
            env = dict(os.environ, AVERY_GPG_PW=pre)
        try:
            cmd = self.spec["run"](a)
        except Exception as e:
            if pre:
                try:
                    os.remove(pre)
                except OSError:
                    pass
            return self.show(L.tr("参数不完整：%s") % e, True)
        self.show(L.tr("执行中…"), False, True)
        threading.Thread(target=self._worker, args=(cmd, env, pre), daemon=True).start()

    def _worker(self, cmd, env=None, pre=None):
        t0 = time.time()
        try:
            rc, out = sh(cmd, timeout=900, env=env)
        finally:
            if pre:
                try:
                    os.remove(pre)
                except OSError:
                    pass
        dt = time.time() - t0
        tail = out.strip().splitlines()[-8:]
        msg = (L.tr("✔ 完成（%.1fs）\n") % dt if rc == 0 else L.tr("✘ 失败 rc=%s（%.1fs）\n") % (rc, dt)) \
              + "\n".join(tail[-8:])
        GLib.idle_add(self.show, msg, rc != 0, False)

    def show(self, text, err=False, busy=False):
        self.out.set_text(text)
        self.out.set_no_show_all(False)
        self.out.show()
        return False


class Win(Gtk.Window):
    def __init__(self, page="office"):
        super().__init__(title=L.tr("本地工具箱"))
        self.set_default_size(1180, 900)
        self.set_position(Gtk.WindowPosition.CENTER)
        try:
            self.set_icon_name("avery")
        except Exception:
            pass
        prov = Gtk.CssProvider(); prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.add(root)

        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        side.get_style_context().add_class("side")
        side.set_size_request(220, -1)
        head = Gtk.Label(); head.set_markup("<b>%s</b>" % GLib.markup_escape_text(L.tr("本地工具箱"))); head.set_xalign(0)
        head.set_margin_top(18); head.set_margin_bottom(10); head.set_margin_start(18)
        side.pack_start(head, False, False, 0)

        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        root.pack_start(side, False, False, 0)
        root.pack_start(self.scroll, True, True, 0)

        self.buttons = {}
        for key, title, _sub, _acts in INDUSTRIES:
            btn = Gtk.Button(); btn.set_relief(Gtk.ReliefStyle.NONE)
            lb = Gtk.Label(label=L.tr(title)); lb.set_xalign(0); lb.set_margin_start(8)
            btn.add(lb)
            btn.connect("clicked", lambda *a, k=key: self.show_page(k))
            side.pack_start(btn, False, False, 0)
            self.buttons[key] = btn

        foot = Gtk.Label(label=L.tr("所有操作都在这台电脑本地执行"))
        foot.get_style_context().add_class("dim")
        foot.set_margin_bottom(12)
        side.pack_end(foot, False, False, 0)

        self.pages = {}
        self.show_page(page if page in self.buttons else "office")
        self.show_all()

    def show_page(self, key):
        if key not in self.pages:
            spec = next(i for i in INDUSTRIES if i[0] == key)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.set_margin_top(18); box.set_margin_bottom(18)
            box.set_margin_start(20); box.set_margin_end(20)
            h = Gtk.Label(label=L.tr(spec[1])); h.set_xalign(0); h.get_style_context().add_class("h1")
            box.pack_start(h, False, False, 0)
            sub = Gtk.Label(label=L.tr(spec[2])); sub.set_xalign(0); sub.set_line_wrap(True)
            sub.get_style_context().add_class("dim")
            box.pack_start(sub, False, False, 0)
            if key == "apps":
                box.pack_start(self.apps_page(), False, False, 0)
            else:
                for s in spec[3]:
                    box.pack_start(Card(self, s).build(), False, False, 0)
            self.pages[key] = box
        box = self.pages[key]
        old = self.scroll.get_child()
        if old is not box:
            if old is not None:
                self.scroll.remove(old)
            self.scroll.add(box)
            box.show_all()
        adj = self.scroll.get_vadjustment()
        if adj is not None:
            adj.set_value(0)
        for k, btn in self.buttons.items():
            ctx = btn.get_style_context()
            ctx.remove_class("on")
            if k == key:
                ctx.add_class("on")


    # ---------------- 开源软件快捷方式 ----------------
    CAT_ZH = [
        ("网络", ["Network", "WebBrowser", "Email", "Chat", "InstantMessaging", "FileTransfer"]),
        ("办公", ["Office", "WordProcessor", "Spreadsheet", "Presentation", "TextEditor"]),
        ("影音", ["AudioVideo", "Audio", "Video", "Player", "Recorder"]),
        ("图形", ["Graphics", "Photography", "2DGraphics", "RasterGraphics", "VectorGraphics"]),
        ("开发", ["Development", "IDE", "Debugger", "WebDevelopment"]),
        ("系统工具", ["System", "Settings", "Utility", "FileTools", "TerminalEmulator",
                      "FileManager", "PackageManager", "Monitor", "Security"]),
    ]

    def apps_page(self):
        wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        try:
            apps = L.installed_apps(ttl=3)
        except Exception:
            apps = []
        buckets = {}
        for a in apps:
            cats = (a.get("Categories") or "").split(";")
            pick = "其他"
            for zh, keys in self.CAT_ZH:
                if any(k in cats for k in keys):
                    pick = zh
                    break
            buckets.setdefault(pick, []).append(a)
        order = ["网络", "办公", "影音", "图形", "开发", "系统工具", "其他"]
        shown = 0
        for zh in order:
            items = sorted(buckets.get(zh, []), key=lambda x: x["_name"])
            if not items:
                continue
            head = Gtk.Label(label=L.tr(zh) + L.tr("（%d）") % len(items))
            head.set_xalign(0)
            head.get_style_context().add_class("h2")
            wrap.pack_start(head, False, False, 0)
            flow = Gtk.FlowBox()
            flow.set_valign(Gtk.Align.START)
            flow.set_max_children_per_line(8)
            flow.set_selection_mode(Gtk.SelectionMode.NONE)
            flow.set_row_spacing(6)
            flow.set_column_spacing(6)
            for a in items:
                b = Gtk.Button()
                b.set_relief(Gtk.ReliefStyle.NONE)
                bb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
                img = Gtk.Image()
                px = L.icon_pix(a.get("Icon"), 34)
                if px:
                    img.set_from_pixbuf(px)
                else:
                    img.set_from_icon_name("application-x-executable", Gtk.IconSize.DND)
                bb.pack_start(img, False, False, 0)
                lb = Gtk.Label(label=a["_name"][:10])
                lb.set_ellipsize(3)
                lb.set_max_width_chars(10)
                bb.pack_start(lb, False, False, 0)
                b.add(bb)
                b.set_tooltip_text("%s\n%s" % (a["_name"], a.get("Comment") or a.get("_exec", "")))
                b.connect("clicked", lambda _w, ex=a.get("_exec", ""): _launch(ex))
                flow.add(b)
                shown += 1
            wrap.pack_start(flow, False, False, 0)
        if not shown:
            wrap.pack_start(Gtk.Label(label=L.tr("没有读到已安装的应用")), False, False, 0)
        tip = Gtk.Label(label=L.tr("共 %d 个应用 · 图标和名称都保留各自开源项目的原样，没有改写") % shown)
        tip.get_style_context().add_class("dim")
        tip.set_xalign(0)
        wrap.pack_start(tip, False, False, 0)
        return wrap


def main():
    w = Win(sys.argv[1] if len(sys.argv) > 1 else "office")
    w.connect("destroy", Gtk.main_quit)
    Gtk.main()


if __name__ == "__main__":
    main()
