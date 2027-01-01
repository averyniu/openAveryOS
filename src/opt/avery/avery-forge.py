#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
"""Avery 应用工坊 —— 用一句话让 AI 给你写一个专属软件

流程：需求 →（有 AI Key 就走模型，没有就用内置模板）→ 生成单文件 GTK3 程序
→ 语法自检 → 写进 ~/应用/<名字>/ → 生成中文 .desktop → 询问权限 → 立即运行
生成的软件同样受「设置 → 隐私和安全 → 应用权限」管辖。
"""
import json, os, re, subprocess, sys

APPDIR = os.path.expanduser("~/应用")


def cfg():
    try:
        with open(os.path.expanduser("~/.config/avery/ai.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


SYS_PROMPT = """你是 openAveryOS 7 的应用生成器。请生成一个"单文件"的 Python3 + GTK3 桌面小程序。
硬性要求：
1) 只用标准库 + gi(Gtk 3.0)，不要任何第三方包，不要联网下载。
2) 第一行必须是注释 `# 名称: 中文应用名`（不超过 8 个字）。
3) 窗口标题用中文，界面语言用中文，控件留白舒适、按钮圆角。
4) 程序必须能被 `python3` 直接运行，`if __name__ == "__main__": main()` 收尾。
5) 只输出一个 ```python 代码块，不要解释。"""

TEMPLATES = {
"计算器": '''# 名称: 简易计算器
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

class Calc(Gtk.Window):
    def __init__(self):
        super().__init__(title="简易计算器")
        self.set_default_size(320, 420)
        self.expr = ""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_margin_start(10); box.set_margin_end(10); box.set_margin_top(10); box.set_margin_bottom(10)
        self.add(box)
        self.lbl = Gtk.Label(label="0")
        self.lbl.set_markup("<span size='xx-large'>0</span>")
        self.lbl.set_xalign(1)
        box.pack_start(self.lbl, False, False, 0)
        grid = Gtk.Grid(row_spacing=6, column_spacing=6)
        grid.set_row_homogeneous(True); grid.set_column_homogeneous(True)
        box.pack_start(grid, True, True, 0)
        keys = [["7","8","9","/"],["4","5","6","*"],["1","2","3","-"],["0",".","=","+"]]
        for r, row in enumerate(keys):
            for c, k in enumerate(row):
                b = Gtk.Button(label=k)
                b.connect("clicked", self.on_key, k)
                grid.attach(b, c, r, 1, 1)
        clr = Gtk.Button(label="清空 C")
        clr.connect("clicked", lambda *_: self.set(""))
        box.pack_start(clr, False, False, 0)
        self.connect("destroy", Gtk.main_quit)
    def set(self, s):
        self.expr = s
        self.lbl.set_markup("<span size='xx-large'>%s</span>" % (s or "0"))
    def on_key(self, _b, k):
        if k == "=":
            try:
                v = eval(self.expr.replace("/", "/"), {"__builtins__": {}}, {})
                self.set(("%g" % v) if isinstance(v, float) else str(v))
            except Exception:
                self.set("错误")
            return
        self.set(self.expr + k)

def main():
    w = Calc(); w.show_all(); Gtk.main()

if __name__ == "__main__":
    main()
''',
"待办清单": '''# 名称: 待办清单
import gi, os, json
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

F = os.path.expanduser("~/.config/avery/todo.json")

class Todo(Gtk.Window):
    def __init__(self):
        super().__init__(title="待办清单")
        self.set_default_size(420, 520)
        self.items = []
        try:
            self.items = json.load(open(F))
        except Exception:
            pass
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        for m in ("start", "end", "top", "bottom"):
            getattr(box, "set_margin_" + m)(12)
        self.add(box)
        rom = Gtk.Box(spacing=8)
        box.pack_start(rom, False, False, 0)
        self.entry = Gtk.Entry()
        self.entry.set_placeholder_text("加一条待办，回车确认")
        self.entry.connect("activate", self.add)
        rom.pack_start(self.entry, True, True, 0)
        b = Gtk.Button(label="添加")
        b.connect("clicked", self.add)
        rom.pack_start(b, False, False, 0)
        sw = Gtk.ScrolledWindow()
        box.pack_start(sw, True, True, 0)
        self.list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        sw.add(self.list)
        self.connect("destroy", Gtk.main_quit)
        self.refresh()
    def add(self, *_):
        t = self.entry.get_text().strip()
        if t:
            self.items.append({"t": t, "done": False})
            self.entry.set_text("")
            self.refresh()
    def toggle(self, i):
        self.items[i]["done"] = not self.items[i]["done"]
        self.refresh()
    def refresh(self):
        for c in self.list.get_children():
            self.list.remove(c)
        for i, it in enumerate(self.items):
            row = Gtk.Box(spacing=8)
            cb = Gtk.CheckButton(label=it["t"])
            cb.set_active(it["done"])
            cb.connect("toggled", lambda _c, i=i: self.toggle(i))
            row.pack_start(cb, True, True, 0)
            self.list.pack_start(row, False, False, 0)
        self.list.show_all()
        os.makedirs(os.path.dirname(F), exist_ok=True)
        json.dump(self.items, open(F, "w"))

def main():
    w = Todo(); w.show_all(); Gtk.main()

if __name__ == "__main__":
    main()
''',
"倒计时": '''# 名称: 倒计时
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib

class Timer(Gtk.Window):
    def __init__(self):
        super().__init__(title="倒计时")
        self.set_default_size(360, 300)
        self.left = 0
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        box.set_margin_start(20); box.set_margin_end(20)
        box.set_margin_top(20); box.set_margin_bottom(20)
        self.add(box)
        self.lbl = Gtk.Label()
        self.render(0)
        box.pack_start(self.lbl, True, True, 0)
        row = Gtk.Box(spacing=8)
        box.pack_start(row, False, False, 0)
        self.spin = Gtk.SpinButton.new_with_range(1, 180, 1)
        self.spin.set_value(5)
        row.pack_start(self.spin, False, False, 0)
        row.pack_start(Gtk.Label(label="分钟"), False, False, 0)
        b = Gtk.Button(label="开始")
        b.connect("clicked", self.start)
        row.pack_end(b, False, False, 0)
        self.src = None
        self.connect("destroy", Gtk.main_quit)
    def render(self, s):
        self.lbl.set_markup("<span size='48000' weight='bold'>%02d:%02d</span>" % (s // 60, s % 60))
    def start(self, *_):
        self.left = int(self.spin.get_value()) * 60
        if self.src is None:
            self.src = GLib.timeout_add_seconds(1, self.tick)
    def tick(self):
        if self.left <= 0:
            self.lbl.set_markup("<span size='48000' weight='bold' color='#dc2626'>时间到</span>")
            self.src = None
            return False
        self.left -= 1
        self.render(self.left)
        return True

def main():
    w = Timer(); w.show_all(); Gtk.main()

if __name__ == "__main__":
    main()
''',
}


def ai_generate(prompt):
    c = cfg()
    key = (c.get("key") or "").strip()
    base = (c.get("base") or "").strip().rstrip("/")
    model = (c.get("model") or "gpt-4o-mini").strip()
    if not key or not base:
        return None, "未配置 AI 密钥"
    import urllib.request
    body = json.dumps({"model": model, "temperature": 0.3,
                       "messages": [{"role": "system", "content": SYS_PROMPT},
                                    {"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(base + "/chat/completions", data=body,
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer " + key})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            data = json.loads(r.read())
        return data["choices"][0]["message"]["content"], ""
    except Exception as e:
        return None, "调用失败：%s" % e


def extract_code(text):
    m = re.search(r"```(?:python)?\s*(.*?)```", text, re.S)
    code = m.group(1) if m else text
    return code.strip()


def name_of(code, fallback):
    m = re.search(r"^#\s*名称[:：]\s*(\S+)", code, re.M)
    return (m.group(1) if m else fallback).strip()[:12]


def build(code, name, ask_perms=True):
    slug = re.sub(r"[^\w\u4e00-\u9fa5]+", "", name) or "myapp"
    d = os.path.join(APPDIR, slug)
    os.makedirs(d, exist_ok=True)
    f = os.path.join(d, "main.py")
    # 先在临时目录编译：语法不通过绝不覆盖已能用的旧应用，也不留半成品
    import tempfile, shutil
    tmpd = tempfile.mkdtemp(prefix="avery-forge-")
    tmpf = os.path.join(tmpd, "main.py")
    try:
        with open(tmpf, "w", encoding="utf-8") as fh:
            fh.write(code if code.endswith("\n") else code + "\n")
        rc = subprocess.run(["python3", "-m", "py_compile", tmpf], capture_output=True, text=True)
        if rc.returncode != 0:
            return None, "语法检查未通过，未写入应用目录：\n" + rc.stderr[-600:]
        shutil.copyfile(tmpf, f)
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)
    os.makedirs(os.path.expanduser("~/.local/share/applications"), exist_ok=True)
    # name 来自模型输出：换行/引号会直接写坏 .desktop（Entry 字段必须单行），
    # 这里压成单行并做 desktop 文件口径的转义。
    safe_name = " ".join(str(name).split()).replace("\\", "\\\\").replace('"', "'") or "我的应用"
    desk = os.path.expanduser("~/.local/share/applications/avery-app-%s.desktop" % slug)
    with open(desk, "w", encoding="utf-8") as fh:
        fh.write("[Desktop Entry]\nType=Application\nName=%s\nComment=Avery 应用工坊生成\n"
                 "Exec=/usr/bin/python3 %s\nIcon=applications-other\nTerminal=false\n"
                 "Categories=Utility;\n" % (safe_name, f))
    if ask_perms:
        subprocess.run(["avery-permctl", "ask", name, "files",
                        "这个应用需要读写你个人目录下的文件来保存数据。"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["avery-permctl", "ask", name, "notify",
                        "这个应用会向桌面推送通知。"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return f, ""


def make(prompt, tpl=None, run=True):
    if tpl:
        code, name = TEMPLATES[tpl], tpl
    else:
        text, err = ai_generate(prompt)
        if text is None:
            return None, err
        code = extract_code(text)
        if "import" not in code:
            return None, "模型没有返回可用代码"
        name = name_of(code, "我的应用")
    path, err = build(code, name)
    if path is None:
        return None, err
    if run:
        try:
            subprocess.Popen(["/usr/bin/python3", path], start_new_session=True)
        except Exception as e:
            return path, "应用已生成，但启动失败：%s" % e
    return path, ""


def gui():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, GLib

    win = Gtk.Window(title="Avery 应用工坊")
    win.set_default_size(760, 620)
    win.set_position(Gtk.WindowPosition.CENTER)
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    for m in ("start", "end", "top", "bottom"):
        getattr(outer, "set_margin_" + m)(16)
    win.add(outer)

    t = Gtk.Label()
    t.set_markup("<span size='x-large' weight='bold'>用一句话，生成你的专属软件</span>")
    t.set_xalign(0)
    outer.pack_start(t, False, False, 0)
    s = Gtk.Label(label="描述你要什么（例如：一个记录班级座位表的表格工具，可以拖拽换人）。"
                        "配置了 AI 就用模型写，没配也可以直接用下面的模板。")
    s.set_xalign(0)
    s.set_line_wrap(True)
    outer.pack_start(s, False, False, 0)

    sw = Gtk.ScrolledWindow()
    sw.set_size_request(-1, 150)
    outer.pack_start(sw, False, False, 0)
    tv = Gtk.TextView()
    tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
    sw.add(tv)

    row = Gtk.Box(spacing=8)
    outer.pack_start(row, False, False, 0)
    for tpl in TEMPLATES:
        b = Gtk.Button(label="模板：" + tpl)
        b.connect("clicked", lambda _b, t=tpl: self_run(tpl))
        row.pack_start(b, False, False, 0)

    self_status = Gtk.Label(label="就绪")
    self_status.set_xalign(0)
    outer.pack_start(self_status, False, False, 0)

    log = Gtk.TextView()
    log.set_editable(False)
    log.set_monospace(True)
    sw2 = Gtk.ScrolledWindow()
    outer.pack_start(sw2, True, True, 0)
    sw2.add(log)

    def say(msg):
        buf = log.get_buffer()
        buf.set_text(msg)
        self_status.set_text(msg.split("\n")[0][:80])

    def self_run(tpl):
        # 内置模板是自家代码，可以直接跑，但失败要如实报
        p, err = make("", tpl=tpl)
        say(("已生成并启动：%s" % p) if p else ("模板生成失败：%s" % err))

    def ask_run(code_hint):
        """AI 生成的代码会以当前用户身份运行，首次运行必须让用户明确同意。"""
        d = Gtk.MessageDialog(transient_for=win, modal=True,
                              message_type=Gtk.MessageType.WARNING,
                              buttons=Gtk.ButtonsType.NONE,
                              text="生成的程序将以你的身份运行")
        d.format_secondary_text(
            "它由模型生成，未经过人工审核：可以读写你的文件、访问网络。\n"
            "请确认你理解要做什么再运行；不确定就选「只保存不运行」。")
        d.add_button("只保存不运行", Gtk.ResponseType.CANCEL)
        d.add_button("保存并运行", Gtk.ResponseType.OK)
        ok = d.run() == Gtk.ResponseType.OK
        d.destroy()
        return ok

    def go(*_):
        import threading
        buf = tv.get_buffer()
        prompt = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False).strip()
        if not prompt:
            say("先写一句需求，例如：一个能把照片批量改名的工具")
            return
        self_status.set_text("正在生成，请稍候…（窗口不会卡住）")
        b.set_sensitive(False)

        def work():
            p, err = make(prompt, run=False)
            def done():
                b.set_sensitive(True)
                if not p:
                    say("生成失败：\n" + err)
                    return
                if ask_run(p):
                    try:
                        subprocess.Popen(["/usr/bin/python3", p], start_new_session=True)
                        tip = "已生成并运行：%s"
                    except Exception as e:
                        tip = "已生成，但启动失败（%s）：%%s" % e
                    say(tip % p + "\n\n可在「应用 → 全部应用」或桌面搜索里找到它。")
                else:
                    say("已生成，未运行：%s\n需要时到 ~/应用 里手动启动。" % p)
                return False
            GLib.idle_add(done)
        threading.Thread(target=work, daemon=True).start()

    bar = Gtk.Box(spacing=8)
    outer.pack_start(bar, False, False, 0)
    b = Gtk.Button(label="生成并运行")
    b.get_style_context().add_class("suggested-action")
    b.connect("clicked", go)
    bar.pack_end(b, False, False, 0)
    b2 = Gtk.Button(label="打开应用目录")
    b2.connect("clicked", lambda *_: subprocess.Popen(["thunar", APPDIR]))
    bar.pack_end(b2, False, False, 0)

    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()


def main():
    a = sys.argv[1:]
    os.makedirs(APPDIR, exist_ok=True)
    if a and a[0] == "--make" and len(a) > 1:
        p, err = make(" ".join(a[1:]), run=("--no-run" not in a))
        print(p if p else "失败：" + err)
        return 0 if p else 1
    if a and a[0] == "--template" and len(a) > 1:
        p, err = make("", tpl=a[1])
        print(p if p else "失败：" + err)
        return 0 if p else 1
    gui()


if __name__ == "__main__":
    sys.exit(main())
