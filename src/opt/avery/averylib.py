#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
#
"""openAveryOS 7 公共模块 v6
- 配置读写（含 AI 完整配置）
- 中英文案
- 桌面项解析（带缓存）
- 图标缓存
- 系统信息（网络/电量/负载，直接读内核文件，不 spawn 进程）
- 审计日志（AI 执行的每个动作都留痕）
"""
import os, json, subprocess, glob, time, socket

CFG_DIR = os.path.expanduser("~/.config/avery")
DATA_DIR = os.path.expanduser("~/.local/share/avery")
AUDIT = os.path.join(DATA_DIR, "audit.log")

# ---------------------------------------------------------------- 配置
def cfg_path(name):
    os.makedirs(CFG_DIR, exist_ok=True)
    return os.path.join(CFG_DIR, name)

def load_json(name, default=None):
    p = cfg_path(name)
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default if default is not None else {}

def save_json(name, obj, secret=False):
    p = cfg_path(name)
    # tmp 带上 pid：dock 常驻进程与设置面板两个进程会写同一份 dock.json，
    # 固定 .tmp 名会让两边交错写坏 JSON（load 回退 {} → 用户固定的应用被清空）。
    tmp = p + ".%d.tmp" % os.getpid()
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)
    try:
        os.chmod(p, 0o600 if secret else 0o644)
    except Exception:
        pass

# ---------------------------------------------------------------- 语言
def ui_lang():
    return load_json("ui.json", {}).get("lang", "zh")

def set_ui_lang(code):
    d = load_json("ui.json", {})
    d["lang"] = code
    save_json("ui.json", d)

T = {
 "zh": {
  "settings": "Avery 设置", "display": "显示", "appearance": "外观", "language": "语言",
  "network": "网络与蓝牙", "ai": "AI 助手", "security": "安全", "perf": "性能", "about": "关于",
  "resolution": "分辨率", "scale": "界面缩放", "apply": "应用", "save": "保存",
  "lang_hint": "切换语言会同时修改系统语言（菜单、对话框）。重新登录后完全生效。",
  "chinese": "中文（简体）", "english": "English",
  "wired": "有线网络", "wifi": "无线网络", "bt": "蓝牙", "scan": "刷新", "connect": "连接",
  "no_wifi": "未检测到无线网卡。虚拟机需要直通一个 USB 无线网卡才能使用 Wi-Fi。",
  "no_bt": "未检测到蓝牙适配器。虚拟机需要直通一个 USB 蓝牙适配器。",
  "bt_on": "蓝牙已开启", "bt_off": "蓝牙已关闭", "bt_power": "开关蓝牙",
  "ai_enable": "启用 AI 助手", "ai_base": "接口地址", "ai_key": "API Key", "ai_model": "模型",
  "ai_test": "测试连接", "ai_temp": "温度", "ai_tokens": "最大回复长度", "ai_timeout": "超时(秒)",
  "ai_hint": "兼容 OpenAI 协议的接口都可以：地址通常以 /v1 结尾。保存后任务栏才出现 AI 入口；不配置就是普通系统。",
  "ai_saved": "已保存", "ai_ok": "连接成功", "ai_fail": "连接失败",
  "firewall": "防火墙", "firewall_on": "已开启", "firewall_off": "已关闭", "fw_apply": "切换",
  "compositing": "窗口特效（合成器）", "reindex": "重建文件索引", "reindex_done": "已完成",
  "about_txt": "openAveryOS 7 24.04 · 以 AI 为核心的桌面系统（Ubuntu 24.04 LTS 内核）",
  "search": "搜索", "apps": "应用", "close": "关闭", "ok": "确定", "cancel": "取消",
  "ai_chat": "AI 助手", "send": "发送", "web": "联网", "think": "深思",
  "ai_need_cfg": "还没有配置 AI。请到 设置 → AI 助手 里填写接口地址和 API Key。",
  "placeholder": "问我任何问题，或让我帮你操作电脑…", "thinking": "思考中…",
  "confirm_run": "AI 请求执行以下操作，是否允许？", "copied": "已复制",
  "taskmgr": "任务管理器", "lock": "锁屏", "logout": "注销", "reboot": "重启", "shutdown": "关机",
  "power": "电源与系统", "always_show": "固定显示任务栏", "autohide": "自动隐藏任务栏",
  "new_chat": "新对话", "copy": "复制", "paste": "粘贴", "show_key": "显示",
  "organize": "智能整理", "need_key": "请先填写 API Key",
 },
 "en": {
  "settings": "Avery Settings", "display": "Display", "appearance": "Appearance", "language": "Language",
  "network": "Network & Bluetooth", "ai": "AI Assistant", "security": "Security", "perf": "Performance",
  "about": "About", "resolution": "Resolution", "scale": "UI scale", "apply": "Apply", "save": "Save",
  "lang_hint": "Switching also changes the system language. Re-login for full effect.",
  "chinese": "中文（简体）", "english": "English",
  "wired": "Wired", "wifi": "Wi-Fi", "bt": "Bluetooth", "scan": "Refresh", "connect": "Connect",
  "no_wifi": "No wireless adapter. A VM needs a USB Wi-Fi adapter passed through.",
  "no_bt": "No Bluetooth adapter. A VM needs a USB Bluetooth dongle.",
  "bt_on": "Bluetooth on", "bt_off": "Bluetooth off", "bt_power": "Toggle",
  "ai_enable": "Enable AI assistant", "ai_base": "Endpoint", "ai_key": "API Key", "ai_model": "Model",
  "ai_test": "Test", "ai_temp": "Temperature", "ai_tokens": "Max tokens", "ai_timeout": "Timeout (s)",
  "ai_hint": "Any OpenAI-compatible endpoint works (usually ends with /v1). AI entries appear only after saving a key.",
  "ai_saved": "Saved", "ai_ok": "Connected", "ai_fail": "Failed",
  "firewall": "Firewall", "firewall_on": "enabled", "firewall_off": "disabled", "fw_apply": "Toggle",
  "compositing": "Compositor effects", "reindex": "Rebuild index", "reindex_done": "Done",
  "about_txt": "openAveryOS 7 24.04 · an AI-centric desktop (Ubuntu 24.04 LTS base)",
  "search": "Search", "apps": "Apps", "close": "Close", "ok": "OK", "cancel": "Cancel",
  "ai_chat": "AI Assistant", "send": "Send", "web": "Web", "think": "Think",
  "ai_need_cfg": "AI is not configured. Open Settings → AI Assistant and fill in the endpoint and API key.",
  "placeholder": "Ask me anything, or let me drive this computer…", "thinking": "Thinking…",
  "confirm_run": "The AI wants to do the following. Allow?", "copied": "Copied",
  "taskmgr": "Task Manager", "lock": "Lock screen", "logout": "Log out", "reboot": "Restart", "shutdown": "Shut down",
  "power": "Power & system", "always_show": "Always show dock", "autohide": "Auto-hide dock",
  "new_chat": "New chat", "copy": "Copy", "paste": "Paste", "show_key": "Show",
  "organize": "Smart tidy", "need_key": "API key required",
 },
}

def t(key):
    return T.get(ui_lang(), T["zh"]).get(key, key)

# ---------------------------------------------------------------- 架构
_ARCH_TABLE = {
    "x86_64": ("x86_64", "amd64", 64, "x86", "x86_64（64 位 Intel/AMD）"),
    "amd64": ("x86_64", "amd64", 64, "x86", "x86_64（64 位 Intel/AMD）"),
    "aarch64": ("aarch64", "arm64", 64, "arm", "ARM64（aarch64）"),
    "arm64": ("aarch64", "arm64", 64, "arm", "ARM64（aarch64）"),
    "i386": ("x86", "i386", 32, "x86", "x86（32 位）"),
    "i686": ("x86", "i386", 32, "x86", "x86（32 位）"),
    "armv7l": ("armhf", "armhf", 32, "arm", "ARM（32 位 armhf）"),
    "armv6l": ("armhf", "armhf", 32, "arm", "ARM（32 位 armhf）"),
}


def arch_info():
    """运行时检测 CPU 架构并给出能力判断（x86/x64/ARM 自动适配的基础）。"""
    import platform
    m = (platform.machine() or "").lower()
    arch, deb, bits, family, label = _ARCH_TABLE.get(
        m, (m or "unknown", m or "unknown", 0, "unknown", m or "未知架构"))
    return {
        "machine": m, "arch": arch, "deb": deb, "bits": bits,
        "family": family, "label": label,
        "supported": arch in ("x86_64", "aarch64"),
        "wine": arch == "x86_64",          # Wine 兼容层目前仅 x86_64
        "waydroid": arch in ("x86_64", "aarch64"),
    }


# ---------------------------------------------------------------- 进程
def run(cmd, timeout=8):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True,
                              timeout=timeout).stdout.strip()
    except Exception:
        return ""

def spawn(cmd):
    try:
        subprocess.Popen(cmd, shell=True, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    except Exception:
        return False

def single_instance(name):
    """简单单实例锁：同名进程已存在则返回 False"""
    r = run("pgrep -f -c 'avery-%s.py'" % name)
    try:
        return int(r) <= 1
    except Exception:
        return True

# ---------------------------------------------------------------- 桌面项
# 上游 .desktop 没带中文翻译时兜底用（键 = desktop 文件名去掉 .desktop）
ZH_EXTRA = {
    "filezilla": "FileZilla 传输",
    "htop": "系统监视器 htop",
    "gdebi": "deb 安装器",
    "gparted": "磁盘分区",
    "org.gnome.diskutility": "磁盘工具",
    "org.gnome.epiphany": "网页浏览器 Web",
    "org.gnome.shotwell": "照片管理",
    "org.gnome.fileroller": "压缩包管理",
    "org.gnome.evince": "文档查看器",
    "org.inkscape.inkscape": "Inkscape 矢量绘图",
    "org.xfce.mousepad": "文本编辑器",
    "geany": "Geany 代码编辑器",
    "thunar": "文件管理器",
    "org.xfce.ristretto": "图片查看器",
    "vlc": "VLC 播放器",
    "synaptic": "软件包管理",
    "display-im6.q16": "ImageMagick 图像处理",
    "system-config-printer": "打印机设置",
    "blueman-manager": "蓝牙管理器",
    "blueman-adapters": "蓝牙适配器",
    "pavucontrol": "音量控制",
    "nm-connection-editor": "网络连接编辑",
    "org.gnome.zenity": "对话框工具",
    "gtk3-demo": "GTK 示例",
    "python3.12": "Python 环境",
    "xfburn": "光盘刻录",
    "xfce4-screenshooter": "截图工具",
    "org.gnome.chess": "国际象棋",
    "xfce4-appfinder": "应用查找",
    "xfce4-terminal": "终端",
    "xfce4-settings-manager": "设置管理器",
    "xfce4-taskmanager": "任务管理器",
    "xfce4-power-manager-settings": "电源管理",
    "xfce4-display-settings": "显示设置",
    "xfce4-keyboard-settings": "键盘设置",
    "xfce4-mouse-settings": "鼠标与触控板",
    "xfce4-notifyd-config": "通知设置",
    "light-locker-settings": "锁屏设置",
    "im-config": "输入法配置",
    "gcr-viewer": "证书查看器",
    "org.gnome.disk-image-mounter": "挂载磁盘镜像",
    "gnome-disk-image-writer": "写入磁盘镜像",
    "transmission-gtk": "BT 下载",
    "audacious": "音乐播放器",
    "x11vnc": "远程桌面服务",
    "ibus-setup": "输入法设置",
    "fcitx5-configtool": "输入法配置",
    "org.fcitx.fcitx5-config-qt": "输入法配置",
}

_appcache = {"t": 0, "apps": []}

def parse_desktop(path):
    d = {}
    lang = "zh_CN" if ui_lang() == "zh" else "en"
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if line.startswith("[") and line != "[Desktop Entry]":
                    break
                if "=" in line:
                    k, v = line.split("=", 1)
                    if k in ("Name", "Name[zh_CN]", "Name[en]", "Exec", "Icon", "NoDisplay",
                             "Terminal", "Type", "Categories", "Comment", "Comment[zh_CN]", "Hidden",
                             "GenericName", "GenericName[zh_CN]", "Keywords"):
                        d[k] = v
    except Exception:
        return None
    if d.get("Type") != "Application" or \
       str(d.get("NoDisplay", "")).lower() == "true" or \
       str(d.get("Hidden", "")).lower() == "true":
        return None
    # 之前这里拿 "zh_CN" 去和 "zh" 比，永远不相等，所以界面一直是英文名。
    base = os.path.basename(path).replace(".desktop", "").lower()
    zh = d.get("Name[zh_CN]") if ui_lang() == "zh" else None
    name = zh or (ZH_EXTRA.get(base) if ui_lang() == "zh" else None) or d.get("Name")
    d["_name"] = name or d.get("Name", "")
    d["_generic"] = (d.get("GenericName[zh_CN]") if lang == "zh_CN" else d.get("GenericName")) or ""
    ex = d.get("Exec", "")
    # desktop 规范里 %% 代表字面量 %：先替换成哨兵，否则会被下面当成占位符破坏（v109 修）
    ex = ex.replace("%%", "\x00PCT\x00")
    # 之前只清 %f %F %u %U，%i %c %k 之类会当参数留下来，应用启动报错（v106 修）
    for junk in ("%f", "%F", "%u", "%U", "%d", "%D", "%n", "%N", "%i", "%c", "%k",
                 "%v", "%m"):
        ex = ex.replace(junk, "")
    ex = ex.replace("\x00PCT\x00", "%")
    ex = " ".join(ex.split())
    d["_exec"] = ex.strip()
    d["_path"] = path
    return d if d["_exec"] else None

def installed_apps(ttl=60):
    if _appcache["apps"] and time.time() - _appcache["t"] < ttl:
        return _appcache["apps"]
    out, seen = [], set()
    # 用户目录优先：同 id 的自定义 .desktop 应当覆盖系统那份（v106 修）
    paths = sorted(glob.glob(os.path.expanduser("~/.local/share/applications/*.desktop"))) + \
            sorted(glob.glob("/usr/share/applications/*.desktop"))
    for p in paths:
        # 按 desktop 文件 id 去重，不再按显示名去重（同名不同应用会被误删一个）
        key = os.path.basename(p).lower()
        if key in seen:
            continue
        d = parse_desktop(p)
        if d:
            seen.add(key)
            out.append(d)
    _appcache["apps"], _appcache["t"] = out, time.time()
    return out

# ---------------------------------------------------------------- AI 配置
AI_DEFAULTS = {
    "enabled": True, "base": "https://api.openai.com/v1", "key": "", "model": "gpt-4o-mini",
    "temperature": 0.4, "max_tokens": 1200, "timeout": 90,
    "org": "", "headers": "",
    "web_default": False, "think_default": False,
    "allow_shell": False,   # 用户拍板：默认关闭，需在设置里显式开启
    "allow_browser": True, "allow_typing": True,
    "allow_mouse": True, "auto_approve": False, "stream": True,
    "permission": "smart", "max_rounds": 10,
}

def ai_config():
    """返回完整配置；key 为空 → 视为未配置（系统保持普通模式）"""
    c = dict(AI_DEFAULTS)
    c.update(load_json("ai.json", {}))
    return c

def ai_ready():
    c = ai_config()
    return bool(c.get("key", "").strip()) and c.get("enabled", True)

# ---------------------------------------------------------------- HTTP（带证书回退）
_SSL_CTX = {}

def _ctx(verify=True):
    import ssl
    if verify not in _SSL_CTX:
        if verify:
            _SSL_CTX[verify] = ssl.create_default_context()
        else:
            c = ssl.create_default_context()
            c.check_hostname = False
            c.verify_mode = ssl.CERT_NONE
            _SSL_CTX[verify] = c
    return _SSL_CTX[verify]

def open_url(req, timeout=30):
    """正常校验 TLS。只有用户显式设置 AVERY_ALLOW_INSECURE_TLS=1 才允许降级。

    不能在证书校验失败后自动带 Authorization 重试：这会把 API Key 交给中间人。
    """
    import urllib.request, urllib.error, ssl
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ctx(True)) as r:
            return r.read(), ""
    except urllib.error.URLError as e:
        reason = getattr(e, "reason", e)
        cert_error = isinstance(reason, ssl.SSLError) or "CERTIFICATE_VERIFY_FAILED" in str(reason)
        if cert_error and os.environ.get("AVERY_ALLOW_INSECURE_TLS") == "1":
            with urllib.request.urlopen(req, timeout=timeout, context=_ctx(False)) as r:
                return r.read(), "ssl-relaxed"
        raise

# ---------------------------------------------------------------- 系统信息
def net_state():
    """返回 (类型, 名称)；直接读 /sys，不启动进程"""
    try:
        for dev in os.listdir("/sys/class/net"):
            if dev == "lo":
                continue
            try:
                with open("/sys/class/net/%s/operstate" % dev) as f:
                    st = f.read().strip()
            except Exception:
                continue
            if st not in ("up", "unknown"):
                continue
            if dev.startswith(("wl", "wlan")):
                return ("wifi", dev)
            return ("wired", dev)
    except Exception:
        pass
    return ("none", "")

def battery():
    try:
        for p in glob.glob("/sys/class/power_supply/BAT*"):
            with open(os.path.join(p, "capacity")) as f:
                return int(f.read().strip())
    except Exception:
        pass
    return None

def loadavg():
    try:
        return os.getloadavg()[0]
    except Exception:
        return 0.0

def hostname():
    return socket.gethostname()

# ---------------------------------------------------------------- 审计
def audit(action, detail, ok=True):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(AUDIT, "a", encoding="utf-8") as f:
            f.write("%s\t%s\t%s\t%s\n" % (
                time.strftime("%Y-%m-%d %H:%M:%S"), "OK" if ok else "FAIL", action,
                (detail or "").replace("\n", " ")[:400]))
        os.chmod(AUDIT, 0o600)
    except Exception:
        pass

# ---------------------------------------------------------------- 图标
_pix = {}
AVERY_ICON_DIR = "/usr/share/icons/avery"


def icon_pix(name, size):
    key = (name, size)
    if key in _pix:
        return _pix[key]
    px = None
    # 绝对路径，或 Avery 自有图标名（avery / avery-ai / avery-settings ...）
    path = None
    if name and name.startswith("/") and os.path.exists(name):
        path = name
    elif name and name.startswith("avery"):
        cand = os.path.join(AVERY_ICON_DIR, name + ".png")
        if os.path.exists(cand):
            path = cand
    if path:
        try:
            from gi.repository import GdkPixbuf
            px = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, size, size, True)
            _pix[key] = px
            return px
        except Exception:
            px = None
    try:
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
        theme = Gtk.IconTheme.get_default()
        # 新版 Adwaita / Papirus 把不少老图标名改成了纯符号版（只有 *-symbolic），
        # 直接查原名会命中不到 → 再按「原名 + -symbolic」试一次（v112）。
        cands = [name] + ([name + "-symbolic"] if name and not name.startswith("/")
                          and not name.startswith("avery") else [])
        for cn in cands:
            if cn and theme.has_icon(cn):
                px = theme.load_icon(cn, size, Gtk.IconLookupFlags.FORCE_SIZE)
                if px:
                    break
        if not px:
            for fb in ("application-x-executable", "system-run"):
                if theme.has_icon(fb):
                    px = theme.load_icon(fb, size, Gtk.IconLookupFlags.FORCE_SIZE)
                    break
    except Exception:
        px = None
    _pix[key] = px
    return px

def ws_state():
    """返回 (当前工作区索引0起, 总数)；拿不到就 (0,1)。"""
    try:
        cur = int(run("xdotool get_desktop 2>/dev/null", 3).strip() or 0)
    except Exception:
        cur = 0
    try:
        n = int(run("xdotool get_num_desktops 2>/dev/null", 3).strip() or 1)
    except Exception:
        n = 1
    n = max(1, min(n, 12))
    return max(0, min(cur, n - 1)), n
