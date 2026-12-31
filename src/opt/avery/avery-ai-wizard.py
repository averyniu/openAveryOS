#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
"""Avery AI 接入向导 —— 不用记 API 文档，选一个服务、粘一个 Key 就能用

覆盖：豆包（火山方舟）、通义千问、DeepSeek、Kimi、智谱、WorkBuddy 自定义、
本地大模型（Ollama / LM Studio / vLLM，无需 Key、不花钱、断网可用）。
说明：WorkBuddy、豆包客户端、千问办公这类"订阅制桌面软件"本身不对外提供
可直接调用的本地 API，本向导不伪造借用登录态；如果套餐附带开放接口，
用"自定义"填 Base / Key / 模型即可。
"""
import json, os, subprocess, sys

PRESETS = [
    ("doubao",     "豆包 · 火山方舟",   "https://ark.cn-beijing.volces.com/api/v3", "", "doubao-seed-1-6-250615"),
    ("qwen",       "通义千问 · 阿里云", "https://dashscope.aliyuncs.com/compatible-mode/v1", "", "qwen-plus"),
    ("deepseek",   "DeepSeek",          "https://api.deepseek.com/v1", "", "deepseek-chat"),
    ("kimi",       "Kimi · 月之暗面",   "https://api.moonshot.cn/v1", "", "moonshot-v1-8k"),
    ("zhipu",      "智谱 GLM",          "https://open.bigmodel.cn/api/paas/v4", "", "glm-4-flash"),
    ("workbuddy",  "WorkBuddy / 自定义", "", "", ""),
    ("ollama",     "本地大模型 Ollama", "http://127.0.0.1:11434/v1", "ollama", "qwen2.5:3b"),
    ("lmstudio",   "本地 LM Studio",    "http://127.0.0.1:1234/v1", "lmstudio", "local-model"),
]

CFG = os.path.expanduser("~/.config/avery/ai.json")


def save(preset, base, key, model):
    os.makedirs(os.path.dirname(CFG), exist_ok=True)
    d = {}
    try:
        d = json.load(open(CFG, encoding="utf-8"))
    except Exception:
        pass
    d.update({"enabled": True, "base": base.rstrip("/"), "key": key, "model": model,
              "preset": preset})
    tmp = CFG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.chmod(tmp, 0o600)
    os.replace(tmp, CFG)


def test():
    c = json.load(open(CFG, encoding="utf-8"))
    import urllib.request
    body = json.dumps({"model": c["model"], "max_tokens": 8,
                       "messages": [{"role": "user", "content": "ping"}]}).encode()
    req = urllib.request.Request(c["base"] + "/chat/completions", data=body,
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer " + (c.get("key") or "")})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return True, "连接成功，AI 已可用"
    except Exception as e:
        msg = str(e)
        if "401" in msg or "403" in msg:
            return False, "Key 无效或没有该模型权限（401/403）"
        if "timeout" in msg.lower():
            return False, "连接超时：本地模型没启动，或网络不通"
        return False, "连接失败：%s" % msg[:160]


def gui():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, GLib

    win = Gtk.Window(title="Avery AI 接入向导")
    win.set_default_size(620, 640)
    win.set_position(Gtk.WindowPosition.CENTER)
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    for m in ("start", "end", "top", "bottom"):
        getattr(outer, "set_margin_" + m)(18)
    win.add(outer)

    t = Gtk.Label()
    t.set_markup("<span size='x-large' weight='bold'>给 Avery AI 接一个大模型</span>")
    t.set_xalign(0)
    outer.pack_start(t, False, False, 0)
    s = Gtk.Label(label="选服务 → 粘 Key → 测试 → 完成。不想花钱就选「本地大模型」，"
                        "完全离线、零费用（需先在本机装 Ollama）。")
    s.set_xalign(0); s.set_line_wrap(True)
    outer.pack_start(s, False, False, 0)

    combo = Gtk.ComboBoxText()
    for pid, name, base, key, model in PRESETS:
        combo.append(pid, name)
    combo.set_active(0)
    outer.pack_start(combo, False, False, 0)

    grid = Gtk.Grid(row_spacing=8, column_spacing=10)
    outer.pack_start(grid, False, False, 0)

    def row(r, label, widget):
        lb = Gtk.Label(label=label); lb.set_xalign(0)
        grid.attach(lb, 0, r, 1, 1)
        grid.attach(widget, 1, r, 1, 1)

    e_base = Gtk.Entry(); e_key = Gtk.Entry(); e_model = Gtk.Entry()
    e_key.set_visibility(False)
    row(0, "接口地址", e_base)
    row(1, "API Key", e_key)
    row(2, "模型名", e_model)

    status = Gtk.Label(label=""); status.set_xalign(0); status.set_line_wrap(True)
    outer.pack_start(status, False, False, 0)

    def fill(*_):
        pid = combo.get_active_id()
        for p, n, base, key, model in PRESETS:
            if p == pid:
                e_base.set_text(base); e_key.set_text(key); e_model.set_text(model)
                if p in ("ollama", "lmstudio"):
                    status.set_text("本地模型：先安装 Ollama（官网一行命令），再 ollama pull qwen2.5:3b。无需 Key。")
                elif p == "workbuddy":
                    status.set_text("WorkBuddy / 豆包工作 / 千问办公 为订阅制客户端，不提供本地 API；"
                                    "若你的套餐有开放接口，把 Base / Key / 模型填进来即可。")
                else:
                    status.set_text("到对应平台控制台创建 API Key，粘贴到上面。")
    combo.connect("changed", fill)
    fill()

    def do_save_and_test(*_):
        if not e_base.get_text().strip() or not e_model.get_text().strip():
            status.set_text("接口地址和模型名不能为空")
            return
        if combo.get_active_id() not in ("ollama", "lmstudio") and not e_key.get_text().strip():
            status.set_text("这个服务需要 API Key")
            return
        save(combo.get_active_id(), e_base.get_text(), e_key.get_text(), e_model.get_text())
        status.set_text("正在测试连接…")
        while Gtk.events_pending():
            Gtk.main_iteration()
        ok, msg = test()
        status.set_text(("✓ " if ok else "✗ ") + msg)

    bar = Gtk.Box(spacing=8)
    outer.pack_start(bar, False, False, 0)
    b = Gtk.Button(label="保存并测试")
    b.get_style_context().add_class("suggested-action")
    b.connect("clicked", do_save_and_test)
    bar.pack_end(b, False, False, 0)
    b2 = Gtk.Button(label="本地模型安装说明")
    b2.connect("clicked", lambda *_: status.set_text(
        "在终端执行：sudo apt install -y ollama 或 curl -fsSL https://ollama.com/install.sh | sh\n"
        "然后：ollama pull qwen2.5:3b（约 2GB，一次下载永久离线可用）\n"
        "再回到这里选「本地大模型 Ollama」点保存并测试。"))
    bar.pack_start(b2, False, False, 0)

    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()


if __name__ == "__main__":
    gui()
