#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
"""Avery 智能整理 v6 —— 让 AI（或内置规则）把一堆文件按用途归到子文件夹

安全设计：先预览、勾选、确认后才移动；每次整理写一份可撤销记录。
"""
import sys, os, json, time, shutil, threading, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib, Pango
import averylib as L

RULES = [
    ("文档", (".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods",
             ".txt", ".md", ".rtf", ".csv", ".epub")),
    ("图片", (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".svg", ".heic", ".tif", ".tiff")),
    ("视频", (".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v")),
    ("音频", (".mp3", ".flac", ".wav", ".aac", ".m4a", ".ogg", ".opus")),
    ("压缩包", (".zip", ".rar", ".7z", ".tar", ".gz", ".xz", ".bz2", ".zst")),
    ("安装包", (".deb", ".rpm", ".appimage", ".exe", ".msi", ".run", ".iso")),
    ("代码", (".py", ".c", ".h", ".cpp", ".js", ".ts", ".html", ".css", ".sh", ".json", ".yml", ".yaml")),
]

def rule_plan(files):
    out = []
    for f in files:
        ext = os.path.splitext(f)[1].lower()
        for cat, exts in RULES:
            if ext in exts:
                out.append({"file": f, "dir": L.tr(cat), "why": L.tr("扩展名 %s") % ext})
                break
        else:
            out.append({"file": f, "dir": L.tr("其他"), "why": L.tr("无匹配类型")})
    return out

def ai_plan(path, files, cfg):
    listing = "\n".join(files[:120])
    if L.ui_lang() == "en":
        prompt = ("Below is the file list of directory %s. Group the files into subfolders by purpose "
                  "(English names, 1-3 words). Output ONLY a JSON array; each item: "
                  "{\"file\":\"original file name\",\"dir\":\"subfolder name\",\"why\":\"one-sentence reason\"}. "
                  "No extra text.\n\n%s" % (path, listing))
    else:
        prompt = ("下面是目录 %s 里的文件列表。请把它们按用途分成若干个子文件夹（中文命名，2-6 个字），"
                  "只输出 JSON 数组，每项 {\"file\":\"原文件名\",\"dir\":\"子文件夹名\",\"why\":\"一句话理由\"}。"
                  "不要输出解释文字。\n\n%s" % (path, listing))
    body = {"model": cfg["model"], "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2, "max_tokens": 2000}
    req = urllib.request.Request(cfg["base"].rstrip("/") + "/chat/completions",
                                 data=json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + cfg["key"],
                                          "Content-Type": "application/json"})
    raw = urllib.request.urlopen(req, timeout=int(cfg.get("timeout", 90))).read().decode()
    txt = json.loads(raw)["choices"][0]["message"]["content"]
    m = txt[txt.find("["): txt.rfind("]") + 1]
    plan = json.loads(m)
    valid = set(files)
    return [p for p in plan if p.get("file") in valid and p.get("dir")]


class Win(Gtk.Window):
    def __init__(self, path):
        super().__init__(title=L.tr("Avery 智能整理"))
        self.path = os.path.abspath(os.path.expanduser(path))
        self.set_default_size(780, 560)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.plan = []
        self.last_log = None

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        root.set_margin_top(10); root.set_margin_bottom(10)
        root.set_margin_start(12); root.set_margin_end(12)
        self.add(root)

        head = Gtk.Box(spacing=8)
        head.pack_start(Gtk.Label(label=L.tr("目录：")), False, False, 0)
        self.e_path = Gtk.Entry()
        self.e_path.set_text(self.path)
        head.pack_start(self.e_path, True, True, 0)
        b_scan = Gtk.Button(label=L.tr("分析"))
        b_scan.connect("clicked", self.analyze)
        head.pack_start(b_scan, False, False, 0)
        root.pack_start(head, False, False, 0)

        self.status = Gtk.Label(); self.status.set_xalign(0)
        self.status.set_line_wrap(True)
        root.pack_start(self.status, False, False, 0)

        store = Gtk.ListStore(bool, str, str, str)
        self.store = store
        tv = Gtk.TreeView(model=store)
        for i, (title, w) in enumerate((("", 40), (L.tr("文件"), 300), (L.tr("移动到"), 160), (L.tr("理由"), 220))):
            if i == 0:
                cr = Gtk.CellRendererToggle()
                cr.set_property("activatable", True)
                cr.connect("toggled", self.on_toggle)
                col = Gtk.TreeViewColumn("", cr, active=0)
            else:
                cr = Gtk.CellRendererText()
                cr.set_property("ellipsize", Pango.EllipsizeMode.END)
                col = Gtk.TreeViewColumn(title, cr, text=i)
                col.set_resizable(True)
                col.set_min_width(w)
            tv.append_column(col)
        sw = Gtk.ScrolledWindow()
        sw.add(tv)
        root.pack_start(sw, True, True, 0)

        bar = Gtk.Box(spacing=8)
        self.btn_apply = Gtk.Button(label=L.tr("应用整理"))
        self.btn_apply.set_sensitive(False)
        self.btn_apply.connect("clicked", self.apply)
        bar.pack_start(self.btn_apply, False, False, 0)
        b_undo = Gtk.Button(label=L.tr("撤销上一次整理"))
        b_undo.connect("clicked", self.undo)
        bar.pack_start(b_undo, False, False, 0)
        self.lbl_ai = Gtk.Label(); self.lbl_ai.set_xalign(0)
        bar.pack_start(self.lbl_ai, True, True, 0)
        root.pack_start(bar, False, False, 0)

        self.connect("destroy", Gtk.main_quit)
        self.show_all()

    def on_toggle(self, cr, path):
        self.store[path][0] = not self.store[path][0]

    def files(self):
        try:
            return sorted(f for f in os.listdir(self.path)
                          if not f.startswith(".") and os.path.isfile(os.path.join(self.path, f)))
        except Exception:
            return []

    def analyze(self, *a):
        raw = self.e_path.get_text().strip() or "~"
        p = os.path.abspath(os.path.expanduser(raw))
        if not os.path.isdir(p):
            self.store.clear(); self.plan = []
            self.btn_apply.set_sensitive(False)
            self.status.set_text(L.tr("这个路径不是一个可读目录：%s") % p)
            return
        if not os.access(p, os.R_OK | os.W_OK):
            self.store.clear(); self.plan = []
            self.btn_apply.set_sensitive(False)
            self.status.set_text(L.tr("没有读写权限：%s（整理需要能创建子目录并移动文件）") % p)
            return
        self.path = p
        files = self.files()
        self.store.clear()
        self.plan = []
        if not files:
            self.status.set_text(L.tr("这个目录里没有可整理的文件。"))
            return
        cfg = L.ai_config()
        if L.ai_ready():
            self.status.set_text(L.tr("正在让 %s 分析 %d 个文件…") % (cfg["model"], len(files)))
            threading.Thread(target=self.ai_work, args=(files, cfg), daemon=True).start()
        else:
            self.plan = rule_plan(files)
            self.fill()
            self.status.set_text(L.tr("未配置 AI，使用内置规则整理（按文件类型）。共 %d 个文件。") % len(files))

    def ai_work(self, files, cfg):
        try:
            plan = ai_plan(self.path, files, cfg)
            GLib.idle_add(self.fill_ai, plan, len(files))
        except Exception as e:
            GLib.idle_add(self.fill_ai, rule_plan(files), len(files),
                          L.tr("AI 分析失败（%s），已回退到内置规则。") % str(e)[:60])

    def fill_ai(self, plan, n, msg=""):
        self.plan = plan
        self.fill()
        self.status.set_text((msg + " ") + L.tr("AI 给出 %d 条整理建议，确认后点「应用整理」。") % n)
        return False

    def fill(self):
        self.store.clear()
        clean = []
        for p in self.plan:
            d = str(p.get("dir", "")).strip()
            f = str(p.get("file", "")).strip()
            # 子目录只能是本目录下的一层名字：挡住 ../、/etc、带分隔符的返回值
            if not d or "/" in d or "\\" in d or d in (".", "..") or d.startswith("."):
                continue
            if not f or "/" in f or f in (".", ".."):
                continue
            clean.append({"file": f, "dir": d, "why": p.get("why", ""), "_checked": True})
        self.plan = clean
        for p in self.plan:
            self.store.append([True, p["file"], p["dir"], p.get("why", "")])
        self.btn_apply.set_sensitive(bool(self.plan))

    def apply(self, *a):
        moves = []
        skipped = []
        renamed = []
        missing = []
        for row in self.store:
            if row[0]:
                src = os.path.join(self.path, row[1])
                dst_dir = os.path.join(self.path, row[2])
                dst = os.path.join(dst_dir, row[1])
                if not os.path.exists(src):
                    missing.append(row[1])
                    continue
                if os.path.exists(dst):
                    # 目标同名：改成“名字-2.ext”并入，既不覆盖也不丢下（v107 修）
                    stems = os.path.splitext(row[1])
                    for i in range(2, 1000):
                        cand = os.path.join(dst_dir, "%s-%d%s" % (stems[0], i, stems[1]))
                        if not os.path.exists(cand):
                            dst = cand
                            renamed.append(row[1])
                            break
                    else:
                        skipped.append(row[1])
                        continue
                moves.append((src, dst_dir, dst))
        if not moves:
            self.status.set_text(L.tr("没有需要移动的文件。"))
            return
        done = []
        for src, d, dst in moves:
            try:
                os.makedirs(d, exist_ok=True)
                shutil.move(src, dst)
                done.append([src, dst])
            except Exception as e:
                self.status.set_text(L.tr("移动失败：%s") % e)
        if not done:
            self.status.set_text(L.tr("没有文件被移动；请检查目录权限或文件是否已被移走。"))
            return
        log = os.path.expanduser("~/.local/share/avery/organize-%s.json" % time.strftime("%Y%m%d-%H%M%S"))
        os.makedirs(os.path.dirname(log), exist_ok=True)
        with open(log, "w", encoding="utf-8") as f:
            json.dump(done, f, ensure_ascii=False, indent=1)
        self.last_log = log
        L.audit("organize", "%s → %d 个文件" % (self.path, len(done)))
        tip = L.tr("已整理 %d 个文件。") % len(done)
        if renamed:
            tip += L.tr("其中 %d 个因目标同名已自动加编号（如 -2）并入。") % len(renamed)
        if skipped:
            tip += L.tr("有 %d 个同名文件连编号都满了，未移动（%s）。") % (len(skipped), skipped[0])
        if missing:
            tip += L.tr("有 %d 个文件在分析后已不存在（%s）。") % (len(missing), missing[0])
        self.status.set_text(tip + L.tr("记录：%s") % log)
        self.analyze()

    def undo(self, *a):
        log = self.last_log
        if not log or not os.path.exists(log):
            logs = sorted([os.path.join(os.path.dirname(L.AUDIT), f) for f in
                           os.listdir(os.path.dirname(L.AUDIT)) if f.startswith("organize-")])
            log = logs[-1] if logs else None
        if not log:
            self.status.set_text(L.tr("没有可撤销的整理记录。"))
            return
        try:
            with open(log, encoding="utf-8") as f:
                done = json.load(f)
            n = 0
            bad = []
            for src, dst in done:
                if not os.path.exists(dst):
                    bad.append(os.path.basename(dst) + L.tr("（已被移走）"))
                    continue
                if os.path.exists(src):
                    bad.append(os.path.basename(src) + L.tr("（原位置已有同名文件）"))
                    continue
                try:
                    os.makedirs(os.path.dirname(src), exist_ok=True)
                    shutil.move(dst, src)
                    n += 1
                except Exception as e:
                    bad.append(os.path.basename(dst) + L.tr("（%s）") % str(e)[:40])
            tip = L.tr("已撤销 %d 个文件的移动。") % n
            if bad:
                tip += L.tr("未撤销 %d 个：%s") % (len(bad), L.tr("；").join(bad[:3]))
            self.status.set_text(tip)
            L.audit("organize-undo", "%d 个文件" % n)
            self.analyze()
        except Exception as e:
            self.status.set_text(L.tr("撤销失败：%s") % e)


def main():
    path = os.path.expanduser("~/下载")
    if not os.path.isdir(path):
        path = os.path.expanduser("~")
    for i, a in enumerate(sys.argv):
        if a == "--path" and i + 1 < len(sys.argv):
            path = os.path.expanduser(sys.argv[i + 1])
    Win(path)
    Gtk.main()


if __name__ == "__main__":
    main()
