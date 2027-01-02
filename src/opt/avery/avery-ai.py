#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
"""Avery AI 助手 v25 —— WorkBuddy 级桌面智能体

相比 v24 的升级：
  · 会话侧栏：多会话持久化、可切换、可删除、自动起标题
  · 流式输出（SSE）：边说边显示，可随时「停止」
  · 多轮工具代理：一次提问可连续执行多步工具（默认上限 10 轮），
    每一步都有状态卡片（执行中 / 成功 / 失败 / 被拒绝），可点开看完整返回
  · 权限分级：严格（每步确认）/ 智能（只确认有风险的动作）/ 自动
  · 工具从 12 个扩到 30+：系统信息、进程、磁盘、网络、窗口、工作区、
    文件读写/搜索/回收站、截图、鼠标点击拖动滚动、按键、输入、剪贴板、
    音量、亮度、Wi-Fi、蓝牙、电池、通知、装软件、网页抓取、联网搜索…
  · Markdown 渲染：标题 / 列表 / 粗体 / 行内代码 / 代码块 / 链接
  · 输入框支持多行（Enter 发送、Shift+Enter 换行）、可附文件路径
  · 出错时给出可操作的排查建议（地址 / Key / 模型名 / 网络）
"""
import sys, os, json, re, time, ssl, threading, subprocess, uuid, html as _html
import urllib.request, urllib.parse, urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gdk, GLib
import averylib as L
from averylib import t

SESS_FILE = os.path.expanduser("~/.config/avery/ai-sessions.json")
MAX_ROUNDS_DEFAULT = 10

CSS = b"""
.chatbg { background: #f6f7fb; }
.side { background: #14171f; }
.side label { color: #c9d1e0; }
.side .s-title { color: #ffffff; font-weight: 700; font-size: 14px; }
.side button { background: transparent; border: none; box-shadow: none; color: #c9d1e0; padding: 4px 6px; }
.side button:hover { background: #232838; border-radius: 6px; }
.side .active { background: #2a3350; border-radius: 8px; }
.bubble-u { background: #dbe7ff; border-radius: 14px; padding: 10px 13px; }
.bubble-a { background: #ffffff; border: 1px solid #e5e8f0; border-radius: 14px; padding: 10px 13px; }
.av-u { background: #2f6bff; color: #ffffff; border-radius: 14px; padding: 4px 7px; font-size: 11px; font-weight: 700; }
.av-a { background: #14171f; color: #ffffff; border-radius: 14px; padding: 4px 7px; font-size: 11px; font-weight: 700; }
.tool { background: #eef2ff; color: #24365e; border-radius: 9px; padding: 7px 11px; font-size: 12px; }
.tool-ok { background: #e9f8ef; color: #14663a; border-radius: 9px; padding: 7px 11px; font-size: 12px; }
.tool-err { background: #fdeceb; color: #8b1f18; border-radius: 9px; padding: 7px 11px; font-size: 12px; }
.hint { color: #6b7280; font-size: 11px; }
.title { font-size: 15px; font-weight: 700; }
.chip { background: #ffffff; border: 1px solid #d9ddea; border-radius: 14px; padding: 5px 11px; font-size: 12px; }
.chip:hover { background: #eef2ff; }
.entry { border-radius: 10px; }
.status { color: #6b7280; font-size: 11px; }
"""

DANGER = ("rm -rf /", "rm -rf /*", "mkfs", "dd if=/dev/zero of=/dev/sd", ":(){", "chmod -R 777 /",
          "> /dev/sd", "shutdown", "poweroff", "reboot", "init 0", "init 6",
          "mv /* /dev/null", "dd of=/dev/sd", "wipefs", "mkswap /dev/sd")

RISK_HIGH = ("install_package",)
RISK_MID = ("run_command", "run_background", "write_file", "make_dir", "trash_path", "kill_process", "type_text")

# ------------------------------------------------------------------ 工具定义
def _f(name, desc, props=None, req=None):
    return {"type": "function", "function": {
        "name": name, "description": desc,
        "parameters": {"type": "object", "properties": props or {}, "required": req or []}}}


TOOLS = [
 _f("system_info", "读取本机真实状态：内核、CPU、内存、磁盘、显卡渲染、运行时长"),
 _f("hardware_info", "读取硬件规格：机型、CPU、内存、显卡、屏幕、触控板、电池、蓝牙（只列内置）"),
 _f("device_list", "列出外接设备：USB、摄像头、蓝牙设备、打印机、串口"),
 _f("list_processes", "列出最占 CPU 的进程（含 PID、CPU%、内存%、命令）"),
 _f("kill_process", "按 PID 结束进程（会先确认）", {"pid": {"type": "integer"}}, ["pid"]),
 _f("disk_usage", "查看各分区剩余空间"),
 _f("net_info", "查看网络：IP、网关、连接状态、DNS"),
 _f("get_time", "获取当前日期、时间、星期"),
 _f("open_app", "打开已安装的应用（中文名或英文名都行）", {"name": {"type": "string"}}, ["name"]),
 _f("open_path", "用文件管理器打开一个目录", {"path": {"type": "string"}}, ["path"]),
 _f("window_list", "列出当前所有窗口（标题、所在工作区）"),
 _f("window_control", "按标题关键词操作窗口：focus 切前台 / minimize 最小化 / close 关闭",
     {"title": {"type": "string"}, "action": {"type": "string", "enum": ["focus", "minimize", "close"]}},
     ["title", "action"]),
 _f("workspace", "切换虚拟工作区（1-4 / next / prev）", {"target": {"type": "string"}}, ["target"]),
 _f("list_dir", "列出目录内容", {"path": {"type": "string"}}, ["path"]),
 _f("read_file", "读取文本文件（最多 6000 字）", {"path": {"type": "string"}}, ["path"]),
 _f("write_file", "把文本写入文件（会先确认；append=true 为追加）",
     {"path": {"type": "string"}, "content": {"type": "string"}, "append": {"type": "boolean"}},
     ["path", "content"]),
 _f("search_files", "按文件名关键词搜索本机文件", {"query": {"type": "string"}}, ["query"]),
 _f("trash_path", "把文件/文件夹移到回收站（不会真删除）", {"path": {"type": "string"}}, ["path"]),
 _f("run_command", "执行一条 shell 命令（受权限策略约束，通常需要确认）",
     {"command": {"type": "string"}, "timeout": {"type": "integer"}}, ["command"]),
 _f("run_background", "后台执行命令，不阻塞（适合启动服务、长时间任务）", {"command": {"type": "string"}}, ["command"]),
 _f("install_package", "用 apt 安装软件包（需要联网，会先确认）", {"packages": {"type": "string"}}, ["packages"]),
 _f("screenshot", "截取整个屏幕保存到图片目录"),
 _f("mouse_click", "模拟鼠标点击屏幕像素坐标（可双击、可右键）",
     {"x": {"type": "integer"}, "y": {"type": "integer"},
      "button": {"type": "string", "enum": ["left", "right", "middle"]},
      "double": {"type": "boolean"}}, ["x", "y"]),
 _f("mouse_move", "把鼠标移动到屏幕坐标", {"x": {"type": "integer"}, "y": {"type": "integer"}}, ["x", "y"]),
 _f("mouse_drag", "按住左键从 (x1,y1) 拖到 (x2,y2)",
     {"x1": {"type": "integer"}, "y1": {"type": "integer"},
      "x2": {"type": "integer"}, "y2": {"type": "integer"}}, ["x1", "y1", "x2", "y2"]),
 _f("mouse_scroll", "在当前位置滚动滚轮（正数向上、负数向下）", {"amount": {"type": "integer"}}, ["amount"]),
 _f("key_press", "模拟按键或组合键，如 ctrl+alt+t、enter、super、alt+F4",
     {"keys": {"type": "string"}}, ["keys"]),
 _f("type_text", "向当前焦点窗口输入文字（会先确认）", {"text": {"type": "string"}}, ["text"]),
 _f("clipboard_get", "读取剪贴板内容"),
 _f("clipboard_set", "把文字写入剪贴板", {"text": {"type": "string"}}, ["text"]),
 _f("notify", "发一条桌面通知", {"text": {"type": "string"}}, ["text"]),
 _f("volume", "读取或设置音量：action=get / set / mute / unmute",
     {"action": {"type": "string"}, "value": {"type": "integer"}}, ["action"]),
 _f("brightness", "读取或设置屏幕亮度：action=get / set，value 为 10-100",
     {"action": {"type": "string"}, "value": {"type": "integer"}}, ["action"]),
 _f("wifi", "Wi-Fi 操作：list 列热点 / status 当前连接 / connect 连接（需 ssid，可选 password）",
     {"action": {"type": "string"}, "ssid": {"type": "string"}, "password": {"type": "string"}}, ["action"]),
 _f("bluetooth", "蓝牙操作：status / scan / devices / on / off", {"action": {"type": "string"}}, ["action"]),
 _f("power_info", "读取电池与电源状态"),
 _f("open_url", "用浏览器打开网址", {"url": {"type": "string"}}, ["url"]),
 _f("web_fetch", "抓取一个网页的正文文本（最多 4000 字）", {"url": {"type": "string"}}, ["url"]),
 _f("web_search", "联网搜索（必应，失败自动换 DuckDuckGo），返回标题+链接+摘要",
     {"query": {"type": "string"}}, ["query"]),
 _f("open_settings", "打开系统设置页：wlan/bt/network/link/desktop/display/sound/notify/system/apps/"
     "health/access/storage/power/touchpad/bio/privacy/user/ai", {"page": {"type": "string"}}, ["page"]),
 _f("organize_folder", "打开智能整理窗口，让用户预览确认后整理文件夹", {"path": {"type": "string"}}, ["path"]),
]

SYS_PROMPT = (
 "你是 openAveryOS 7（基于 Linux 的自研桌面系统）内置的 AI 助手，名字叫「Avery AI」。"
 "你能真正操作这台电脑，不是只会聊天：可以用工具读硬件、开应用、管窗口、切工作区、读写文件、"
 "执行命令（前台/后台）、装软件、截图、模拟鼠标点击与拖动、按键、输入文字、控制音量亮度、"
 "查 Wi-Fi 与蓝牙、联网搜索和抓网页。\n"
 "工作方式：\n"
 "1) 能动手就直接动手，先调用工具再回答，不要只描述步骤让用户自己点。\n"
 "2) 复杂任务拆成多步，逐步执行；每步根据工具返回决定下一步。\n"
 "3) 拿到结果后用中文简洁总结，必要时分点；不要复述工具原始输出。\n"
 "4) 危险动作（删系统、格式化、关机）先说明再执行，被用户拒绝就停下并给替代方案。\n"
 "5) 不确定就直说不知道，绝不编造数据；引用搜索结果要带来源链接。\n"
 "6) 涉及屏幕操作时先 screenshot 看画面，再按坐标点，避免盲点。\n"
 "7) 回答尽量短，能一句说清就别写三段。"
)

# ------------------------------------------------------------------ Markdown
def md2markup(text):
    s = str(text or "")
    # 代码块：先抽成占位符，避免正文转义时把代码里的 & " < 二次转义
    _blocks = []

    def _cb(m):
        _blocks.append(m.group(1).strip("\n"))
        return "\x00CB%d\x00" % (len(_blocks) - 1)

    s = re.sub(r"```[a-zA-Z0-9+\-#]*\n(.*?)```", _cb, s, flags=re.S)
    s = _html.escape(s)
    s = re.sub("\x00CB(\\d+)\x00",
               lambda m: "%s%s%s" % ("<tt>", _html.escape(_blocks[int(m.group(1))]), "</tt>"),
               s)
    s = re.sub(r"`([^`\n]+)`", r"<tt>\1</tt>", s)
    s = re.sub(r"\*\*([^*\n]+)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"(?m)^#{1,6}\s*(.+)$", r"<b>\1</b>", s)
    s = re.sub(r"(?m)^\s*[-*]\s+", "• ", s)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^\)]+)\)", r'<a href="\2">\1</a>', s)
    s = re.sub(r"(?<![\"'=])(https?://[^\s<]+)", r'<a href="\1">\1</a>', s)
    return s


def fmt_args(args):
    try:
        safe = dict(args) if isinstance(args, dict) else args
        if isinstance(safe, dict):
            for k in list(safe):
                if k.lower() in ("password", "key", "token", "api_key", "apikey"):
                    safe[k] = "******"
        d = json.dumps(safe, ensure_ascii=False)
    except Exception:
        d = str(args)
    return d if len(d) <= 110 else d[:107] + "…"


class App(Gtk.Window):
    def __init__(self, quick=False):
        super().__init__(title="Avery AI")
        self.cfg = L.ai_config()
        self.quick = quick
        self.history = []          # OpenAI 消息（不含 system）
        self.busy = False
        self.cancel = False
        self.t0 = 0.0
        self.tokens = 0
        self.cards = []
        self.live = None
        self.sessions = []
        self.cur_sid = None
        self.set_default_size(470 if quick else 1120, 640 if quick else 760)
        self.set_position(Gtk.WindowPosition.CENTER)
        if quick:
            self.set_keep_above(True)

        prov = Gtk.CssProvider()
        prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(self.get_screen(), prov,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.add(root)
        if not quick:
            root.pack_start(self.build_side(), False, False, 0)
        root.pack_start(self.build_main(), True, True, 0)

        self.connect("destroy", Gtk.main_quit)
        self.show_all()
        self.btn_stop.hide()
        self.entry.grab_focus()
        self.load_sessions()
        if self.sessions and (self.sessions[0].get("msgs") or []):
            self.load_session(self.sessions[0]["id"])
        else:
            self.new_chat()
        if not L.ai_ready():
            self.add_bubble("a", L.tr("**还没配置接口。** 点右上角 ⚙ → AI 助手，填上 Base URL、API Key 和模型名即可。\n支持任何 OpenAI 兼容服务（官方、DeepSeek、通义、Kimi、本地 vLLM / Ollama 都能用）。"))

    # ---------------- 侧栏 ----------------
    def build_side(self):
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        side.get_style_context().add_class("side")
        side.set_size_request(226, -1)
        side.set_margin_top(10); side.set_margin_bottom(10)
        side.set_margin_start(8); side.set_margin_end(8)

        head = Gtk.Box(spacing=6)
        tt = Gtk.Label(label="Avery AI")
        tt.get_style_context().add_class("s-title")
        tt.set_xalign(0)
        head.pack_start(tt, True, True, 0)
        b_new = Gtk.Button(label="＋")
        b_new.set_tooltip_text("新对话")
        b_new.connect("clicked", self.new_chat)
        head.pack_end(b_new, False, False, 0)
        side.pack_start(head, False, False, 0)

        self.side_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sw.add(self.side_list)
        side.pack_start(sw, True, True, 0)

        foot = Gtk.Label(label=L.tr("会话保存在本机"))
        foot.get_style_context().add_class("hint")
        side.pack_end(foot, False, False, 0)
        return side

    def refresh_side(self):
        for ch in self.side_list.get_children():
            ch.destroy()
        for s in self.sessions[:40]:
            row = Gtk.Box(spacing=2)
            b = Gtk.Button(label=(s["title"] or L.tr("新对话"))[:16])
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_alignment(0, 0.5)
            b.connect("clicked", lambda _w, sid=s["id"]: self.load_session(sid))
            row.pack_start(b, True, True, 0)
            x = Gtk.Button(label="✕")
            x.set_relief(Gtk.ReliefStyle.NONE)
            x.set_tooltip_text("删除这个会话")
            x.connect("clicked", lambda _w, sid=s["id"]: self.del_session(sid))
            row.pack_end(x, False, False, 0)
            if s["id"] == self.cur_sid:
                row.get_style_context().add_class("active")
            self.side_list.pack_start(row, False, False, 0)
        self.side_list.show_all()

    # ---------------- 主区 ----------------
    def build_main(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)

        head = Gtk.Box(spacing=8)
        head.set_margin_top(8); head.set_margin_bottom(6)
        head.set_margin_start(12); head.set_margin_end(12)
        self.lbl_title = Gtk.Label(label="Avery AI")
        self.lbl_title.get_style_context().add_class("title")
        self.lbl_title.set_xalign(0)
        head.pack_start(self.lbl_title, False, False, 0)
        self.lbl_model = Gtk.Label(label=self.cfg.get("model", ""))
        self.lbl_model.get_style_context().add_class("hint")
        head.pack_start(self.lbl_model, False, False, 0)

        self.cmb_perm = Gtk.ComboBoxText()
        for k, v in (("ask", L.tr("严格确认")), ("smart", L.tr("智能确认")), ("auto", L.tr("自动执行"))):
            self.cmb_perm.append(k, v)
        cur = str(self.cfg.get("permission", "smart"))
        self.cmb_perm.set_active_id(cur if cur in ("ask", "smart", "auto") else "smart")
        self.cmb_perm.set_tooltip_text("AI 动手前的确认策略")
        self.cmb_perm.connect("changed", self.on_perm)
        head.pack_end(self.cmb_perm, False, False, 0)
        b_set = Gtk.Button(label="⚙")
        b_set.set_relief(Gtk.ReliefStyle.NONE)
        b_set.set_tooltip_text("AI 设置：接口、Key、模型、权限")
        b_set.connect("clicked", lambda *a: L.spawn("avery-settings --page ai"))
        head.pack_end(b_set, False, False, 0)
        self.btn_new2 = Gtk.Button(label=t("new_chat") if "new_chat" in getattr(L, "T", {}).get("zh", {}) else "新对话")
        self.btn_new2.set_relief(Gtk.ReliefStyle.NONE)
        self.btn_new2.connect("clicked", self.new_chat)
        head.pack_end(self.btn_new2, False, False, 0)
        box.pack_start(head, False, False, 0)

        # 对话区
        self.sw = Gtk.ScrolledWindow()
        self.sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.sw.get_style_context().add_class("chatbg")
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.box.set_margin_top(10); self.box.set_margin_bottom(10)
        self.box.set_margin_start(14); self.box.set_margin_end(14)
        self.sw.add(self.box)
        box.pack_start(self.sw, True, True, 0)

        # 快捷指令
        chips = Gtk.Box(spacing=6)
        chips.set_margin_start(12); chips.set_margin_end(12)
        for txt in (L.tr("整理下载文件夹"), L.tr("看看这台电脑配置"), L.tr("清理缓存腾空间"), L.tr("装个截图工具"), L.tr("现在几点了")):
            b = Gtk.Button(label=txt)
            b.get_style_context().add_class("chip")
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.connect("clicked", lambda _w, s=txt: self.quick_send(s))
            chips.pack_start(b, False, False, 0)
        box.pack_start(chips, False, False, 0)

        # 输入区
        wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        wrap.set_margin_top(8); wrap.set_margin_bottom(10)
        wrap.set_margin_start(12); wrap.set_margin_end(12)
        row = Gtk.Box(spacing=6)
        self.entry = Gtk.TextView()
        self.entry.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.entry.set_size_request(-1, 64)
        self.entry.get_style_context().add_class("entry")
        self.entry.connect("key-press-event", self.on_key)
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.add(self.entry)
        row.pack_start(sc, True, True, 0)

        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.btn = Gtk.Button(label=L.tr("发送"))
        self.btn.connect("clicked", self.send)
        col.pack_start(self.btn, False, False, 0)
        self.btn_stop = Gtk.Button(label=L.tr("停止"))
        self.btn_stop.connect("clicked", self.stop)
        col.pack_start(self.btn_stop, False, False, 0)
        row.pack_end(col, False, False, 0)
        wrap.pack_start(row, False, False, 0)

        bar = Gtk.Box(spacing=8)
        self.status = Gtk.Label(label=L.tr("Enter 发送 · Shift+Enter 换行"))
        self.status.get_style_context().add_class("status")
        self.status.set_xalign(0)
        bar.pack_start(self.status, True, True, 0)
        self.lbl_tok = Gtk.Label(label="")
        self.lbl_tok.get_style_context().add_class("status")
        bar.pack_end(self.lbl_tok, False, False, 0)
        wrap.pack_start(bar, False, False, 0)
        box.pack_start(wrap, False, False, 0)
        return box

    # ---------------- 会话 ----------------
    def load_sessions(self):
        try:
            with open(SESS_FILE, "r", encoding="utf-8") as f:
                self.sessions = json.load(f) or []
        except Exception:
            self.sessions = []
        self.sessions = [x for x in self.sessions if (x.get("msgs") or []) or x["id"] == self.cur_sid]
        self.refresh_side()

    def save_sessions(self):
        try:
            os.makedirs(os.path.dirname(SESS_FILE), exist_ok=True)
            tmp = SESS_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.sessions[:40], f, ensure_ascii=False)
            os.chmod(tmp, 0o600)
            os.replace(tmp, SESS_FILE)
        except Exception:
            pass

    def new_chat(self, *a):
        if self.busy:
            return
        for ch in self.box.get_children():
            ch.destroy()
        self.history = []
        self.cur_sid = uuid.uuid4().hex[:12]
        self.sessions.insert(0, {"id": self.cur_sid, "title": "", "ts": time.time(), "msgs": []})
        self.refresh_side()
        self.add_bubble("a", L.tr("新对话开始。想让我做什么？\n比如：「把窗口都整理一下」「看看磁盘还剩多少」「打开设置里的蓝牙」「帮我在火狐搜今天的新闻」。"))
        self.save_sessions()

    def load_session(self, sid):
        if self.busy:
            return
        s = next((x for x in self.sessions if x["id"] == sid), None)
        if not s:
            return
        for ch in self.box.get_children():
            ch.destroy()
        self.cur_sid = sid
        self.history = []
        self.lbl_title.set_text((s.get("title") or "新对话")[:24])
        for m in s.get("msgs", []):
            role = m.get("role")
            if role == "user":
                self.history.append(m)
                self.add_bubble("u", m.get("content", ""))
            elif role == "assistant" and m.get("content"):
                self.history.append(m)
                self.add_bubble("a", m.get("content", ""))
            elif role == "tool":
                self.history.append(m)
        if not s.get("msgs"):
            self.add_bubble("a", L.tr("这个会话还没有内容。直接说要做什么就行，比如「看看这台电脑配置」。"))
        self.refresh_side()

    def del_session(self, sid):
        self.sessions = [x for x in self.sessions if x["id"] != sid]
        self.save_sessions()
        if sid == self.cur_sid:
            self.cur_sid = None
            if self.sessions:
                self.load_session(self.sessions[0]["id"])
            else:
                self.new_chat()
        else:
            self.refresh_side()

    def persist(self):
        s = next((x for x in self.sessions if x["id"] == self.cur_sid), None)
        if not s:
            return
        s["msgs"] = self.history[-60:]
        if not s["title"]:
            for m in self.history:
                if m.get("role") == "user":
                    s["title"] = (m.get("content") or "新对话")[:20]
                    break
        self.save_sessions()
        self.refresh_side()

    # ---------------- 消息气泡 ----------------
    def add_bubble(self, role, text):
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        av = Gtk.Label(label=(L.tr("你") if role == "u" else "AI"))
        av.get_style_context().add_class("av-u" if role == "u" else "av-a")
        av.set_valign(Gtk.Align.START)
        bubble = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        bubble.get_style_context().add_class("bubble-u" if role == "u" else "bubble-a")
        lab = Gtk.Label()
        lab.set_line_wrap(True)
        lab.set_xalign(0)
        lab.set_selectable(True)
        lab.set_max_width_chars(38 if self.quick else 76)
        try:
            lab.set_markup(md2markup(text))
        except Exception:
            lab.set_text(str(text))
        bubble.pack_start(lab, False, False, 0)
        foot = Gtk.Box(spacing=6)
        ftime = Gtk.Label(label=time.strftime("%H:%M"))
        ftime.get_style_context().add_class("hint")
        foot.pack_start(ftime, False, False, 0)
        if role == "a":
            cp = Gtk.Button(label=L.tr("复制"))
            cp.set_relief(Gtk.ReliefStyle.NONE)
            cp.get_style_context().add_class("hint")
            cp.connect("clicked", lambda _w: self.copy_text(text))
            foot.pack_start(cp, False, False, 0)
        bubble.pack_start(foot, False, False, 0)

        if role == "u":
            row.pack_end(bubble, False, False, 0)
            row.pack_end(av, False, False, 0)
        else:
            row.pack_start(av, False, False, 0)
            row.pack_start(bubble, False, False, 0)
        self.box.pack_start(row, False, False, 0)
        self.box.show_all()
        self.scroll_bottom()
        return {"row": row, "label": lab}

    def copy_text(self, text):
        try:
            p = subprocess.Popen(["xclip", "-selection", "clipboard"], stdin=subprocess.PIPE)
            p.communicate(str(text).encode())
            self.flash_status(L.tr("已复制"))
        except Exception as e:
            self.flash_status(L.tr("复制失败：%s") % e)

    def add_tool_card(self, name, args):
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        lab = Gtk.Label()
        lab.set_xalign(0)
        lab.set_line_wrap(True)
        lab.set_max_width_chars(40 if self.quick else 78)
        lab.get_style_context().add_class("tool")
        base = "%s %s" % (name, fmt_args(args))
        lab.set_text("● 正在执行 " + base)
        row.pack_start(lab, True, True, 0)
        self.box.pack_start(row, False, False, 0)
        self.box.show_all()
        self.scroll_bottom()
        card = {"row": row, "label": lab, "name": name, "result": "", "base": base}
        self.cards.append(card)
        return card

    def set_card(self, card, state, result):
        card["result"] = result
        cls = {"run": "tool", "ok": "tool-ok", "err": "tool-err"}.get(state, "tool")
        icon = {"run": "●", "ok": "✓", "err": "✕"}.get(state, "●")
        body = card.get("base") or card["name"]
        card["label"].get_style_context().remove_class("tool")
        for c in ("tool", "tool-ok", "tool-err"):
            card["label"].get_style_context().remove_class(c)
        card["label"].get_style_context().add_class(cls)
        card["label"].set_text("%s %s — %s" % (icon, body, str(result)[:90].replace("\n", " ")))
        card["label"].set_tooltip_text(str(result)[:1500])
        self.scroll_bottom()

    def flash_status(self, txt):
        self.status.set_text(txt)

    def scroll_bottom(self):
        adj = self.sw.get_vadjustment()
        adj.set_value(adj.get_upper() - adj.get_page_size())
        return False

    # ---------------- 输入 ----------------
    def on_key(self, w, ev):
        if ev.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            if ev.state & Gdk.ModifierType.SHIFT_MASK:
                return False
            self.send()
            return True
        return False

    def get_input(self):
        b = self.entry.get_buffer()
        return b.get_text(b.get_start_iter(), b.get_end_iter(), True).strip()

    def clear_input(self):
        self.entry.get_buffer().set_text("")

    def quick_send(self, text):
        if self.busy:
            return
        self.clear_input()
        self.entry.get_buffer().set_text(text)
        self.send()

    def on_perm(self, *a):
        v = self.cmb_perm.get_active_id() or "smart"
        d = L.load_json("ai.json", {})
        d["permission"] = v
        L.save_json("ai.json", d)
        self.cfg = L.ai_config()

    # ---------------- 发送 ----------------
    def send(self, *a):
        text = self.get_input()
        if not text or self.busy:
            return
        if not L.ai_ready():
            self.add_bubble("a", L.tr("还没配置接口。点 ⚙ → AI 助手 填写 Base URL / API Key / 模型名。"))
            return
        self.clear_input()
        self.add_bubble("u", text)
        self.history.append({"role": "user", "content": text})
        self.busy = True
        self.cancel = False
        self.t0 = time.time()
        self.tokens = 0
        self.btn.set_sensitive(False)
        self.btn.hide()
        self.btn_stop.show()
        self.status.set_text("思考中…")
        self.live = None
        threading.Thread(target=self.work, args=(text,), daemon=True).start()

    def stop(self, *a):
        self.cancel = True
        self.flash_status(L.tr("正在停止…"))

    def finish(self):
        self.busy = False
        self.btn.set_sensitive(True)
        self.btn.show()
        self.btn_stop.hide()
        return False

    # ---------------- 请求 ----------------
    def _headers(self):
        cfg = self.cfg
        h = {"Authorization": "Bearer " + cfg.get("key", ""), "Content-Type": "application/json"}
        if cfg.get("org"):
            h["OpenAI-Organization"] = cfg["org"]
        if cfg.get("headers"):
            try:
                h.update(json.loads(cfg["headers"]))
            except Exception:
                pass
        return h

    def _url(self):
        return self.cfg.get("base", "").rstrip("/") + "/chat/completions"

    def _open(self, req, timeout):
        # 与 averylib 同一口径：证书失败不能自动带 API Key 做不校验重试。
        try:
            return urllib.request.urlopen(req, timeout=timeout,
                                          context=ssl.create_default_context())
        except urllib.error.URLError as e:
            r = getattr(e, "reason", e)
            cert_error = isinstance(r, ssl.SSLError) or "CERTIFICATE" in str(r)
            if cert_error and os.environ.get("AVERY_ALLOW_INSECURE_TLS") == "1":
                return urllib.request.urlopen(req, timeout=timeout,
                                              context=ssl._create_unverified_context())
            raise

    def _live_update(self, text):
        if self.live is None:
            self.live = self.add_bubble("a", text or "…")
        else:
            try:
                self.live["label"].set_markup(md2markup(text or "…"))
            except Exception:
                pass
        self.scroll_bottom()
        return False

    def call_model(self, msgs):
        cfg = self.cfg
        body = {"model": cfg.get("model"), "messages": msgs,
                "temperature": float(cfg.get("temperature", 0.4)),
                "max_tokens": int(cfg.get("max_tokens", 1500)),
                "tools": TOOLS, "tool_choice": "auto"}
        if cfg.get("stream", True):
            body["stream"] = True
            body["stream_options"] = {"include_usage": True}
        req = urllib.request.Request(self._url(), data=json.dumps(body).encode(),
                                     headers=self._headers())
        resp = self._open(req, int(cfg.get("timeout", 120)))
        ctype = resp.headers.get("Content-Type", "") or ""
        if "event-stream" not in ctype:
            raw = resp.read().decode("utf-8", "ignore")
            d = json.loads(raw)
            m = (d.get("choices") or [{}])[0].get("message") or {}
            return m.get("content") or "", m.get("tool_calls") or [], d.get("usage") or {}

        content, calls, usage = "", {}, {}
        buf = b""
        for raw in resp:
            if self.cancel:
                try:
                    resp.close()
                except Exception:
                    pass
                break
            buf += raw
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                line = line.strip()
                if not line.startswith(b"data:"):
                    continue
                payload = line[5:].strip()
                if payload in (b"[DONE]", b""):
                    continue
                try:
                    d = json.loads(payload.decode("utf-8", "ignore"))
                except Exception:
                    continue
                if d.get("usage"):
                    usage = d["usage"]
                for ch in d.get("choices") or []:
                    delta = ch.get("delta") or {}
                    piece = delta.get("content")
                    if piece:
                        content += piece
                        GLib.idle_add(self._live_update, content)
                    for tc in delta.get("tool_calls") or []:
                        i = tc.get("index", 0)
                        slot = calls.setdefault(i, {"id": "", "type": "function",
                                                    "function": {"name": "", "arguments": ""}})
                        if tc.get("id"):
                            slot["id"] = tc["id"]
                        fn = tc.get("function") or {}
                        if fn.get("name"):
                            slot["function"]["name"] = fn["name"]
                        if fn.get("arguments"):
                            slot["function"]["arguments"] += fn["arguments"]
        return content, [calls[k] for k in sorted(calls)], usage

    # ---------------- 主流程 ----------------
    def work(self, text):
        try:
            cfg = L.ai_config()
            self.cfg = cfg
            rounds = int(cfg.get("max_rounds", MAX_ROUNDS_DEFAULT) or MAX_ROUNDS_DEFAULT)
            hist = self.history[-30:]
            # 切点可能落在 assistant(tool_calls) 与其 tool 响应之间：开头孤立的 tool / 半截 tool_calls
            # 会让 OpenAI 兼容接口直接 400（messages with role 'tool' must be a response...），
            # 且之后该会话每条消息都失败，必须丢掉（v109 修）
            while hist and (hist[0].get("role") == "tool"
                            or (hist[0].get("role") == "assistant" and hist[0].get("tool_calls"))):
                hist = hist[1:]
            sys_prompt = SYS_PROMPT
            if L.ui_lang() == "en":
                sys_prompt += ("\nIMPORTANT: The user's interface language is English. Always reply in English "
                               "(this overrides rule 3 above). Tool outputs may be in Chinese; translate and "
                               "summarize them in English.")
            msgs = [{"role": "system", "content": sys_prompt}] + hist
            last_sig, repeat = None, 0
            for _ in range(rounds):
                if self.cancel:
                    GLib.idle_add(self.done, "", L.tr("已停止"), True)
                    return
                content, calls, usage = self.call_model(msgs)
                if self.cancel:
                    GLib.idle_add(self.done, "", L.tr("已停止"), True)
                    return
                if usage.get("total_tokens"):
                    self.tokens += int(usage["total_tokens"])
                if not calls:
                    ans = content.strip() or L.tr("（模型没有返回内容）")
                    self.history.append({"role": "assistant", "content": ans})
                    GLib.idle_add(self.done, ans,
                                  "%.1fs · %d tokens" % (time.time() - self.t0, self.tokens))
                    return
                sig = json.dumps([[c["function"]["name"], c["function"].get("arguments")]
                                  for c in calls], sort_keys=True)
                repeat = repeat + 1 if sig == last_sig else 1
                last_sig = sig
                if repeat > 2:
                    GLib.idle_add(self.done, L.tr("（模型重复要求同一个动作，已中止以防死循环）"),
                                  L.tr("已中止"), True)
                    return
                # 流式气泡已经把这轮的说明显示出来了，直接留作正文，不再重复插入
                self.live = None
                msgs.append({"role": "assistant", "content": content or "", "tool_calls": calls})
                self.history.append({"role": "assistant", "content": content or "",
                                     "tool_calls": calls})
                for c in calls:
                    fn = c["function"]["name"]
                    raw = c["function"].get("arguments") or "{}"
                    try:
                        args = json.loads(raw)
                    except Exception:
                        args = {}
                    card = self._call_ui(self.add_tool_card, fn, args)
                    if self.cancel:
                        self._call_ui(self.set_card, card, "err", L.tr("用户已停止"))
                        GLib.idle_add(self.done, "", L.tr("已停止"), True)
                        return
                    # 只有审批在 GTK 主线程；真正执行留在后台线程，避免长命令卡死 UI/停止按钮。
                    denied = self._call_ui(self.authorize_tool, fn, args)
                    result = denied if denied else self.exec_tool(fn, args, authorized=True)
                    ok = not (str(result).startswith("用户拒绝") or str(result).startswith("已阻止")
                              or str(result).startswith("执行失败") or str(result).startswith("未知工具"))
                    self._call_ui(self.set_card, card, "ok" if ok else "err", result)
                    msgs.append({"role": "tool", "tool_call_id": c.get("id", ""),
                                 "content": str(result)[:4000]})
                    self.history.append({"role": "tool", "content": str(result)[:4000],
                                         "tool_call_id": c.get("id", "")})
            GLib.idle_add(self.done, L.tr("（工具调用达到上限 %d 轮，先停在这里，你可以让我继续）") % rounds,
                          L.tr("达到轮数上限"), True)
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", "ignore")[:300]
            except Exception:
                pass
            GLib.idle_add(self.fail, "HTTP %s %s\n%s" % (e.code, e.reason, detail))
        except Exception as e:
            GLib.idle_add(self.fail, "%s: %s" % (type(e).__name__, str(e)[:200]))

    def _call_ui(self, fn, *a):
        box = {}
        ev = threading.Event()

        def go():
            try:
                box["r"] = fn(*a)
            except Exception as e:
                box["r"] = "工具执行异常：%s" % e
            ev.set()
            return False
        GLib.idle_add(go)
        ev.wait(600)
        return box.get("r", "工具超时")

    def done(self, ans, meta, quiet=False):
        if ans:
            if self.live is not None and not quiet:
                # 直接把流式气泡定稿成最终回答，避免出现两条一样的内容
                try:
                    self.live["label"].set_markup(md2markup(ans))
                except Exception:
                    pass
            else:
                if self.live is not None:
                    try:
                        self.live["row"].destroy()
                    except Exception:
                        pass
                self.add_bubble("a", ans)
        self.live = None
        GLib.idle_add(self.scroll_bottom)
        self.lbl_tok.set_text(meta if meta else "")
        self.flash_status(L.tr("Enter 发送 · Shift+Enter 换行"))
        self.persist()
        self.finish()
        return False

    def fail(self, err):
        if self.live is not None:
            try:
                self.live["row"].destroy()
            except Exception:
                pass
            self.live = None
        self.add_bubble("a", L.tr("**请求失败**：%s\n\n排查顺序：\n1. 设置里 Base URL 是否以 `/v1` 结尾\n2. API Key 是否有效、额度是否够\n3. 模型名是否存在于该服务\n4. 本机能否联网（可让我执行 `net_info` 看网络）") % err)
        self.flash_status(L.tr("失败"))
        self.persist()
        self.finish()
        return False

    # ---------------- 权限 ----------------
    def confirm(self, title, detail):
        d = Gtk.MessageDialog(transient_for=self, modal=True, text=title,
                              message_type=Gtk.MessageType.QUESTION)
        d.format_secondary_text(str(detail)[:900])
        d.add_button(L.tr("拒绝"), Gtk.ResponseType.CANCEL)
        d.add_button(L.tr("允许"), Gtk.ResponseType.OK)
        r = d.run()
        d.destroy()
        return r == Gtk.ResponseType.OK

    def need_confirm(self, name, args):
        mode = self.cmb_perm.get_active_id() or "smart"
        if mode == "auto":
            return name in RISK_HIGH
        if mode == "ask":
            return name not in ("system_info", "hardware_info", "device_list", "get_time",
                                "list_dir", "read_file", "search_files", "window_list",
                                "clipboard_get", "power_info", "disk_usage", "net_info",
                                "list_processes", "screenshot", "notify")
        # smart
        if name in RISK_HIGH:
            return True
        if name in RISK_MID:
            cmd = str(args.get("command", ""))
            if name == "run_command" and any(k in cmd for k in (
                    "rm ", "sudo", "apt", "pip", "dd ", "mkfs", "chmod", "chown", "systemctl",
                    "kill", "pkill", "> /etc", "mv /", "curl | sh", "wget | sh")):
                return True
            return name in ("write_file", "trash_path", "kill_process", "make_dir",
                             "type_text", "run_background")
        return False

    # ---------------- 工具实现 ----------------
    def authorize_tool(self, name, args):
        """在 GTK 主线程做危险判定/弹窗；返回空串表示允许，否则为拒绝原因。"""
        cmd_check = ""
        if name in ("run_command", "run_background"):
            cmd_check = str(args.get("command", ""))
        if cmd_check and any(d in cmd_check for d in DANGER):
            L.audit("ai_blocked", cmd_check, ok=False)
            return "已阻止：这条命令可能破坏系统。如确需执行请自己在终端运行。"
        if self.need_confirm(name, args):
            label = {"run_command": L.tr("允许 AI 执行这条命令？"), "run_background": L.tr("允许 AI 后台执行？"),
                     "install_package": L.tr("允许 AI 安装软件包？"), "write_file": L.tr("允许 AI 写入文件？"),
                     "trash_path": L.tr("允许 AI 把文件移到回收站？"), "kill_process": L.tr("允许结束这个进程？"),
                     "type_text": L.tr("允许 AI 输入文字？"), "make_dir": L.tr("允许创建目录？"),
                     "run_sudo": L.tr("允许以管理员权限执行？")}.get(name, L.tr("允许 AI 执行 %s？") % name)
            detail = fmt_args(args)
            if not self.confirm(label, detail):
                L.audit("ai_denied", "%s %s" % (name, detail), ok=False)
                return "用户拒绝了这个操作"
        return ""

    def exec_tool(self, name, args, authorized=False):
        if not authorized:
            denied = self.authorize_tool(name, args)
            if denied:
                return denied
        try:
            r = self._dispatch(name, args)
        except Exception as e:
            L.audit(name, fmt_args(args), ok=False)
            return "执行失败：%s" % str(e)[:200]
        L.audit("ai:" + name, fmt_args(args)[:300], ok=True)
        return r if str(r).strip() else "（已完成，没有输出）"

    def _dispatch(self, name, args):
        cfg = self.cfg
        if name.startswith("mouse_") and not cfg.get("allow_mouse", False):
            return "已阻止：用户关闭了自动鼠标权限"
        # ---- 信息类
        if name == "system_info":
            out = [L.run("uname -srm"),
                   "CPU：" + L.run("grep -m1 'model name' /proc/cpuinfo | cut -d: -f2").strip(),
                   "核心：" + L.run("nproc"),
                   "内存：" + L.run("free -h | awk '/Mem:/{print $2\" 总 / \"$3\" 已用 / \"$7\" 可用\"}'"),
                   "磁盘：" + L.run("df -h / | tail -1 | awk '{print $2\" 总 / \"$4\" 可用\"}'"),
                   "渲染：" + (L.run("glxinfo -B 2>/dev/null | grep -i 'OpenGL renderer' | head -1").strip()
                            or "软件渲染"),
                   "运行时长：" + L.run("uptime -p 2>/dev/null || uptime")]
            return "\n".join([x for x in out if str(x).strip()])
        if name == "hardware_info":
            return L.run("avery-hwinfo --pretty", 15) or "读取失败"
        if name == "device_list":
            parts = ["USB：\n" + (L.run("lsusb 2>/dev/null") or "未发现")]
            cams = L.run("ls /dev/video* 2>/dev/null").split()
            parts.append("摄像头：" + ("、".join(cams) if cams else "未发现"))
            bt = L.run("bluetoothctl devices 2>/dev/null | head -8").strip()
            parts.append("蓝牙：" + (bt.replace("\n", " | ") if bt else "无已配对设备"))
            pr = L.run("lpstat -p -d 2>/dev/null | head -5").strip()
            parts.append("打印机：" + (pr.replace("\n", " | ") if pr else "未配置"))
            parts.append("串口：" + (L.run("ls /dev/ttyUSB* /dev/ttyACM* 2>/dev/null") or "无"))
            return "\n".join(parts)
        if name == "list_processes":
            return L.run("ps -eo pid,pcpu,pmem,comm --sort=-pcpu 2>/dev/null | head -13")
        if name == "kill_process":
            pid = int(args.get("pid", 0))
            if pid <= 1:
                return "PID 不合法"
            # 走 avery-kill 的系统进程保护名单，不能绕过胶囊/会话保护。
            r = subprocess.run(["avery-kill", str(pid)], capture_output=True,
                               text=True, timeout=15)
            return (r.stdout + r.stderr).strip() or "avery-kill 返回 %d" % r.returncode
        if name == "disk_usage":
            return L.run("df -h | grep -Ev 'tmpfs|udev|loop'")
        if name == "net_info":
            return "\n".join(["IP：\n" + L.run("ip -4 addr show scope global | grep -E 'inet |^[0-9]'"),
                              "路由：\n" + L.run("ip route | head -3"),
                              "状态：" + L.run("nmcli -t -f GENERAL.STATE dev show 2>/dev/null | head -1")])
        if name == "get_time":
            wd = "一二三四五六日"[int(time.strftime("%w")) - 1 if time.strftime("%w") != "0" else 6]
            return time.strftime("%Y年%m月%d日 星期") + wd + time.strftime(" %H:%M:%S")

        # ---- 应用 / 窗口
        if name == "open_app":
            q = str(args.get("name", "")).lower().strip()
            best = None
            for a in L.installed_apps(ttl=5):
                hay = (a["_name"] + a["_exec"] + a.get("_generic", "")).lower()
                if q and q in hay:
                    best = a
                    break
            if not best:
                for a in L.installed_apps(ttl=5):
                    if q and any(w and w in (a["_name"] + a["_exec"]).lower() for w in q.split()):
                        best = a
                        break
            if not best:
                return "没有找到名为「%s」的应用" % args.get("name")
            L.spawn("%s >/dev/null 2>&1" % best["_exec"])
            return "已打开 %s" % best["_name"]
        if name == "open_path":
            p = os.path.expanduser(str(args.get("path", "~")))
            if not os.path.exists(p):
                return "路径不存在：%s" % p
            subprocess.Popen(["xdg-open", p], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return "已请求打开 %s" % p
        if name == "window_list":
            out = L.run("wmctrl -l 2>/dev/null")
            return out or "当前没有窗口"
        if name == "window_control":
            title = str(args.get("title", ""))
            action = str(args.get("action", "focus"))
            wid = ""
            for line in L.run("wmctrl -l 2>/dev/null").splitlines():
                p4 = line.split(None, 3)
                if len(p4) >= 4 and title.lower() in p4[3].lower():
                    wid = p4[0]
                    break
            if not wid:
                return "没找到标题包含「%s」的窗口" % title
            if action == "close":
                # 与胶囊一致：只请窗口自己关，不在 AI 侧杀进程（v106 定稿）
                L.spawn("wmctrl -i -c " + wid)
                return "已请求关闭「%s」（若应用有未保存内容，可能弹确认）" % title
            if action == "minimize":
                try:
                    dec = str(int(wid, 0))
                    r = subprocess.run(["xdotool", "windowminimize", dec], timeout=8)
                    if r.returncode != 0:
                        raise RuntimeError("xdotool failed")
                except Exception:
                    subprocess.run(["wmctrl", "-i", "-r", wid, "-b", "add,hidden"], timeout=8)
                return "已请求最小化「%s」" % title
            subprocess.run(["wmctrl", "-i", "-r", wid, "-b", "remove,hidden"], timeout=8)
            L.spawn("wmctrl -i -a " + wid)
            return "已请求切到「%s」" % title
        if name == "workspace":
            tgt = str(args.get("target", "next"))
            if tgt not in ("next", "prev") and tgt not in ("1", "2", "3", "4"):
                return "工作区只支持 1-4 / next / prev"
            subprocess.Popen(["avery-ws", tgt])
            return "已请求切换工作区 %s" % tgt

        # ---- 文件
        if name == "list_dir":
            p = os.path.expanduser(str(args.get("path", "~")))
            items = []
            for it in sorted(os.listdir(p))[:80]:
                full = os.path.join(p, it)
                items.append(it + ("/" if os.path.isdir(full) else ""))
            return "%s（%d 项）：\n%s" % (p, len(items), "  ".join(items))
        if name == "read_file":
            p = os.path.expanduser(str(args.get("path", "")))
            with open(p, "r", encoding="utf-8", errors="replace") as f:
                return f.read(6000)
        if name == "write_file":
            p = os.path.expanduser(str(args.get("path", "")))
            os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
            mode = "a" if args.get("append") else "w"
            with open(p, mode, encoding="utf-8") as f:
                f.write(str(args.get("content", "")))
            return "已写入 %s（%d 字）" % (p, len(str(args.get("content", ""))))
        if name == "search_files":
            q = str(args.get("query", ""))
            idx = "/run/avery/index.txt"
            if os.path.exists(idx):
                hits = []
                with open(idx, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        if q.lower() in line.lower():
                            hits.append(line.strip())
                            if len(hits) >= 30:
                                break
                return "匹配 %d 条：\n%s" % (len(hits), "\n".join(hits))
            # 关键词来自模型，拼进 shell 就是注入口子（v106 修）：走参数、不做 shell 展开
            try:
                r = subprocess.run(["find", os.path.expanduser("~"), "/etc", "/opt",
                                    "-maxdepth", "4", "-iname", "*%s*" % q],
                                   capture_output=True, text=True, timeout=30)
                return "\n".join((r.stdout or "").splitlines()[:30]) or "没有找到匹配文件"
            except Exception as e:
                return "查找失败：%s" % e
        if name == "trash_path":
            p = os.path.expanduser(str(args.get("path", "")))
            if not os.path.exists(p):
                return "路径不存在：%s" % p
            # 路径里有单引号时旧的 replace("'","") 会把路径改错甚至删错（v106 修）
            r = subprocess.run(["gio", "trash", "--", p], capture_output=True,
                               text=True, timeout=20)
            if r.returncode != 0:
                return "执行失败：回收站操作未成功：%s" % (r.stderr or r.stdout)[-300:]
            return "已移到回收站：%s" % p

        # ---- 执行
        if name in ("run_command", "run_background") and not cfg.get("allow_shell", False):
            # 设置里那个"允许执行命令"开关以前只存不用，等于摆设（v106 修）
            return "已阻止：设置里「允许 AI 执行终端命令」是关闭状态（默认关闭），需要你在 设置 → AveryAI 里手动打开"
        if name == "run_command":
            try:
                out = subprocess.run(str(args.get("command", "")), shell=True, capture_output=True,
                                     text=True, timeout=int(args.get("timeout", 90)),
                                     cwd=os.path.expanduser("~"))
                return ("退出码 %d\nstdout:\n%s\nstderr:\n%s" %
                        (out.returncode, out.stdout[-3000:], out.stderr[-800:]))
            except subprocess.TimeoutExpired:
                return "执行超时（>%ss）" % args.get("timeout", 90)
        if name == "run_background":
            cmd = str(args.get("command", ""))
            log = os.path.expanduser("~/.cache/avery-bg-%s.log" % time.strftime("%Y%m%d-%H%M%S"))
            os.makedirs(os.path.dirname(log), exist_ok=True)
            with open(log, "ab") as lf:
                p = subprocess.Popen(["/bin/bash", "-lc", cmd], cwd=os.path.expanduser("~"),
                                     stdout=lf, stderr=subprocess.STDOUT, start_new_session=True)
            return "已在后台启动 PID %d：%s（日志 %s）" % (p.pid, cmd[:80], log)
        if name == "install_package":
            pk = str(args.get("packages", "")).strip()
            if not pk:
                return "没有指定要安装的包"
            # 包名来自模型，直接拼进 shell 就是命令注入口子（v106 修）：逐个别名校验
            names = [x for x in re.split(r"[\s,]+", pk) if x]
            bad = [x for x in names if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9+.\-]{0,80}", x)]
            if bad or not names:
                return "包名不合法：" + " ".join(bad[:5])
            out = subprocess.run(["sudo", "-n", "apt-get", "install", "-y", "--no-install-recommends"] + names,
                                 capture_output=True, text=True, timeout=600)
            tail = (out.stdout or "")[-800:] + (out.stderr or "")[-400:]
            return "退出码 %d\n%s" % (out.returncode, tail)

        # ---- 屏幕 / 输入
        if name == "screenshot":
            pics = (L.run("xdg-user-dir PICTURES 2>/dev/null") or "").strip() \
                   or os.path.expanduser("~/Pictures")
            os.makedirs(pics, exist_ok=True)
            before = set(os.listdir(pics))
            # xfce4-screenshooter 的 -s 是「保存目录」，不是文件路径，文件名由它自己生成；
            # 旧版把完整文件路径当目录传，工具生成不了目标文件，永远报"截图失败"（v109 修）
            try:
                r = subprocess.run(["xfce4-screenshooter", "-f", "-s", pics],
                                   capture_output=True, text=True, timeout=20)
            except Exception as e:
                return "截图失败：%s" % e
            found = ""
            for _ in range(20):
                try:
                    new = [f for f in os.listdir(pics)
                           if f not in before and f.lower().endswith((".png", ".jpg", ".jpeg"))
                           and os.path.getsize(os.path.join(pics, f)) > 1024]
                except OSError:
                    new = []
                if new:
                    new.sort(key=lambda f: os.path.getmtime(os.path.join(pics, f)))
                    found = os.path.join(pics, new[-1])
                    break
                time.sleep(0.1)
            if found:
                return "截图已保存：%s" % found
            return "截图失败：没有生成文件（退出码 %d，%s）" % (
                r.returncode, (r.stderr or r.stdout or '')[:200])
        if name == "mouse_click":
            if not cfg.get("allow_mouse", True):
                return "用户关闭了鼠标接管权限"
            x, y = int(args.get("x", 0)), int(args.get("y", 0))
            num = {"left": 1, "middle": 2, "right": 3}.get(str(args.get("button", "left")), 1)
            L.run("xdotool mousemove %d %d click --repeat %d --delay 120 %d" %
                  (x, y, 2 if args.get("double") else 1, num), 8)
            return "已点击 (%d, %d)%s" % (x, y, "（双击）" if args.get("double") else "")
        if name == "mouse_move":
            L.run("xdotool mousemove %d %d" % (int(args.get("x", 0)), int(args.get("y", 0))), 8)
            return "鼠标已移到 (%s, %s)" % (args.get("x"), args.get("y"))
        if name == "mouse_drag":
            x1, y1 = int(args.get("x1", 0)), int(args.get("y1", 0))
            x2, y2 = int(args.get("x2", 0)), int(args.get("y2", 0))
            L.run("xdotool mousemove %d %d mousedown 1 mousemove %d %d mouseup 1" %
                  (x1, y1, x2, y2), 8)
            return "已从 (%d,%d) 拖到 (%d,%d)" % (x1, y1, x2, y2)
        if name == "mouse_scroll":
            n = int(args.get("amount", 3))
            btn = 4 if n > 0 else 5
            L.run("xdotool click --repeat %d --delay 60 %d" % (abs(n), btn), 8)
            return "已滚动 %d 格" % n
        if name == "key_press":
            keys = str(args.get("keys", "")).strip()
            if not keys:
                return "缺少按键"
            # 模型回来的字符串直接拼进 shell 就是命令注入口子（v106 修）：白名单 + 单引号
            if not re.fullmatch(r"[A-Za-z0-9+_\-]{1,60}", keys.replace(" ", "+")):
                return "按键名不合法（只允许字母、数字、+ - _ 和空格）"
            L.run("xdotool key --clearmodifiers '%s'" % keys.replace(" ", "+"), 8)
            return "已发送按键 %s" % keys
        if name == "type_text":
            if not cfg.get("allow_typing", True):
                return "用户关闭了自动输入权限"
            txt = str(args.get("text", ""))
            # 单引号要按 shell 规则转义，原来的 replace("'","") 会把用户文本改掉（v106 修）
            safe = txt.replace("'", "'\\''")
            L.run("xdotool type --delay 30 -- '%s'" % safe, 20)
            return "已输入 %d 个字符" % len(txt)
        if name == "clipboard_get":
            return L.run("xclip -selection clipboard -o 2>/dev/null") or "（剪贴板为空）"
        if name == "clipboard_set":
            try:
                p = subprocess.Popen(["xclip", "-selection", "clipboard"], stdin=subprocess.PIPE)
                p.communicate(str(args.get("text", "")).encode())
                return "已写入剪贴板"
            except Exception as e:
                return "写入失败：%s" % e
        if name == "notify":
            subprocess.Popen(["notify-send", "Avery AI", str(args.get("text", ""))[:120]])
            return "已请求发送通知"

        # ---- 系统设置
        if name == "volume":
            act = str(args.get("action", "get"))
            if act == "set":
                v = max(0, min(150, int(args.get("value", 50))))
                L.run("pactl set-sink-volume @DEFAULT_SINK@ %d%%" % v, 8)
                cur = L.run("pactl get-sink-volume @DEFAULT_SINK@ 2>/dev/null | head -1")
                return ("音量已设为 %d%%" % v) if cur.strip() else "设置音量失败（没有音频服务）"
            if act == "mute":
                L.run("pactl set-sink-mute @DEFAULT_SINK@ 1")
                return "已静音"
            if act == "unmute":
                L.run("pactl set-sink-mute @DEFAULT_SINK@ 0")
                return "已取消静音"
            return L.run("pactl get-sink-volume @DEFAULT_SINK@ 2>/dev/null | head -1") or "读取失败"
        if name == "brightness":
            act = str(args.get("action", "get"))
            out = L.run("xrandr | grep ' connected' | head -1 | cut -d' ' -f1")
            if not out:
                return "没有检测到显示器"
            if act == "set":
                v = max(10, min(100, int(args.get("value", 80))))
                L.run("xrandr --output %s --brightness %.2f" % (out, v / 100.0), 8)
                cur = L.run("xrandr --verbose 2>/dev/null | grep -A1 '^%s connected' | grep -m1 Brightness" % out)
                return ("亮度已设为 %d%%（%s）" % (v, out)) if cur.strip() else \
                       "亮度设置失败：显示器 %s 不支持软件调光" % out
            return "当前显示器：%s（可用 set 设置 10-100）" % out
        if name == "wifi":
            act = str(args.get("action", "status"))
            if act == "list":
                return L.run("nmcli -f SSID,SIGNAL,SECURITY dev wifi list 2>/dev/null | head -20")
            if act == "connect":
                ssid = str(args.get("ssid", ""))
                pwd = str(args.get("password", ""))
                if not ssid:
                    return "缺少 Wi-Fi 名称"
                cmd = ["nmcli", "dev", "wifi", "connect", ssid]
                if pwd:
                    cmd += ["password", pwd]
                try:
                    r = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
                    return "退出码 %d\n%s" % (r.returncode, (r.stdout + r.stderr)[-1200:])
                except Exception as e:
                    return "执行失败：%s" % e
            return (L.run("nmcli -t -f ACTIVE,SSID,SIGNAL dev wifi 2>/dev/null | grep '^yes'")
                    or L.run("nmcli general status 2>/dev/null"))
        if name == "bluetooth":
            act = str(args.get("action", "status"))
            if act in ("on", "off"):
                if act == "on":
                    L.run("rfkill unblock bluetooth 2>/dev/null", 8)
                L.run("bluetoothctl power %s 2>/dev/null" % act, 15)
                st = L.run("bluetoothctl show 2>/dev/null | grep -m1 Powered")
                if "yes" in (st or "").lower():
                    return "蓝牙已开启"
                if "no" in (st or "").lower():
                    return "蓝牙已关闭"
                return "蓝牙状态未知或不可用（没有 bluetoothctl 输出）"
            if act == "scan":
                L.run("timeout 8 bluetoothctl --timeout 6 scan on 2>/dev/null", 12)
                return L.run("bluetoothctl devices 2>/dev/null") or "没有发现设备"
            if act == "devices":
                return L.run("bluetoothctl devices 2>/dev/null") or "没有已配对设备"
            return L.run("bluetoothctl show 2>/dev/null | head -12") or "蓝牙不可用"
        if name == "power_info":
            up = L.run("upower -i $(upower -e 2>/dev/null | grep -m1 BAT) 2>/dev/null")
            if not up:
                return "没有电池（台式机或虚拟机，使用外接电源）"
            return up
        if name == "open_url":
            u = str(args.get("url", ""))
            if not u.startswith(("http://", "https://")):
                u = "https://" + u
            if not cfg.get("allow_browser", True):
                return "用户关闭了浏览器接管权限"
            for opener in (["firefox", u], ["xdg-open", u]):
                try:
                    subprocess.Popen(opener, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return "已用 %s 打开 %s" % (opener[0], u)
                except FileNotFoundError:
                    continue
                except Exception as e:
                    return "打开失败：%s" % e
            return "打开失败：系统里没有可用的浏览器（firefox / xdg-open 都缺）"
        if name == "web_fetch":
            u = str(args.get("url", ""))
            if not u.startswith(("http://", "https://")):
                return "web_fetch 只允许 http/https，不读取本地文件或其他协议"
            req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
            raw, _ = L.open_url(req, timeout=20)
            html = raw.decode("utf-8", "ignore")
            html = re.sub(r"(?is)<(script|style).*?</\1>", " ", html)
            txt = re.sub(r"<[^>]+>", " ", html)
            txt = _html.unescape(re.sub(r"\s+", " ", txt))
            return txt[:4000]
        if name == "web_search":
            return self.web_search(str(args.get("query", "")))
        if name == "open_settings":
            pg = str(args.get("page", "system")).strip() or "system"
            allowed = set("wlan bt network link desktop display sound notify system apps tools health access storage power touchpad bio privacy user ai".split())
            if pg not in allowed:
                return "未知设置页：%s" % pg
            subprocess.Popen(["avery-settings", "--page", pg])
            return "已请求打开设置：%s" % pg
        if name == "organize_folder":
            p = os.path.expanduser(str(args.get("path", "~")))
            subprocess.Popen(["avery-organize", "--path", p])
            return "已请求打开整理窗口，你确认后才会移动文件"
        return "未知工具 %s" % name

    def web_search(self, q):
        try:
            url = "https://www.bing.com/search?q=" + urllib.parse.quote(q) + "&setlang=zh-CN"
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                              "(KHTML, like Gecko) Chrome/120 Safari/537.36",
                "Accept-Language": "zh-CN,zh;q=0.9"})
            raw, _ = L.open_url(req, timeout=15)
            html = raw.decode("utf-8", "ignore")
            out = []
            for it in re.findall(r'<li class="b_algo".*?</li>', html, re.S)[:5]:
                m = re.search(r"<h2>(.*?)</h2>", it, re.S)
                title = re.sub(r"<[^>]+>", "", m.group(1)).strip() if m else ""
                u = re.search(r'href="(http[^"]+)"', it)
                sn = re.search(r"<p[^>]*>(.*?)</p>", it, re.S)
                snip = re.sub(r"<[^>]+>", "", sn.group(1)).strip() if sn else ""
                if title:
                    out.append("- %s | %s | %s" % (title, u.group(1) if u else "", snip[:200]))
            if not out:
                req2 = urllib.request.Request(
                    "https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(q),
                    headers={"User-Agent": "Mozilla/5.0"})
                raw2, _ = L.open_url(req2, timeout=15)
                h2 = raw2.decode("utf-8", "ignore")
                for m in re.finditer(r'result__a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', h2, re.S):
                    ttl = re.sub(r"<[^>]+>", "", m.group(2)).strip()
                    if ttl:
                        out.append("- %s | %s" % (ttl, m.group(1)))
                out = out[:5]
            return "\n".join(out) if out else "（没有检索到结果）"
        except Exception as e:
            return "（联网检索失败：%s）" % str(e)[:100]


def main():
    quick = "--quick" in sys.argv
    App(quick=quick)
    Gtk.main()


if __name__ == "__main__":
    main()
