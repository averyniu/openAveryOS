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
_lang_cache = {"key": None, "lang": "zh"}

def ui_lang():
    # 按文件 mtime/size/ino 缓存：胶囊每 2 秒 tick 会多次查语言，不必每次都读盘；
    # 设置面板改完语言后缓存自动失效。必须带 st_ino：en/zh 的 ui.json 字节数相同，
    # 连续两次写入可能落在同一 mtime 刻度（文件系统时间戳粒度有限），
    # 只靠 (mtime, size) 会键碰撞返回旧语言；save_json 走 tmp+replace，ino 必变。
    p = os.path.join(CFG_DIR, "ui.json")
    try:
        st = os.stat(p)
        key = (st.st_mtime_ns, st.st_size, st.st_ino)
    except OSError:
        key = None
    if key != _lang_cache["key"]:
        _lang_cache["key"] = key
        _lang_cache["lang"] = load_json("ui.json", {}).get("lang", "zh")
    return _lang_cache["lang"]

def set_ui_lang(code):
    d = load_json("ui.json", {})
    d["lang"] = code
    save_json("ui.json", d)

def lang_chosen():
    """用户是否明确选过语言（首次开机语言选择页据此决定是否出现）。"""
    return "lang" in load_json("ui.json", {})

def apply_locale(code):
    """把系统区域也切到对应语言（/etc/default/locale + /etc/environment）。
    走 avery-root 白名单入口；失败不阻塞界面语言切换（界面文案由 ui.json 决定）。"""
    loc = "zh_CN.UTF-8" if code == "zh" else "en_US.UTF-8"
    try:
        subprocess.run(["sudo", "-n", "/usr/local/bin/avery-root", "set-locale", loc],
                       capture_output=True, timeout=20)
    except Exception:
        pass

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

# ---------------------------------------------------------------- 界面文案翻译（7.3.5 首次开机语言选择）
# 中文是源语言：代码里保留中文原文，tr() 在英文环境下查表替换。
# 只收「显示给用户」的文案；注释、shell 命令、AI 工具原始输出不在表内。
ZH2EN = {
 # 通用按钮 / 状态
 "关闭": "Close", "打开": "Open", "应用": "Apply", "保存": "Save", "确定": "OK",
 "取消": "Cancel", "选择": "Select", "刷新": "Refresh", "扫描": "Scan", "停止": "Stop",
 "卸载": "Uninstall", "配对": "Pair", "粘贴": "Paste", "隐藏": "Hide", "启用": "Enable",
 "激活": "Active", "分析": "Analyze", "执行": "Run", "开始": "Start", "重试": "Retry",
 "跳过": "Skip", "退出": "Quit", "复制": "Copy", "发送": "Send", "已复制": "Copied",
 "已开启": "On", "已关闭": "Off", "已启用": "Enabled", "未启用": "Not enabled",
 "已安装": "Installed", "未安装": "Not installed", "已保存": "Saved", "已设置": "Set",
 "未设置": "Not set", "未知": "Unknown", "运行中": "Running", "未运行": "Not running",
 "未检测到": "Not detected", "无": "None", "有": "Yes", "（无）": "(none)",
 "虚拟机": "Virtual machine", "笔记本": "Laptop", "台式机": "Desktop",
 "语言": "Language", "设置": "Settings", "中文（简体）": "Chinese (Simplified)", "英文": "English",
 # 设置中心：导航与页面
 "Avery 设置": "Avery Settings", "<b>设置</b>": "<b>Settings</b>", "暂无记录": "No records yet",
 "无线网络连接（NetworkManager）": "Wireless networks (NetworkManager)",
 "无线开关": "Wi-Fi switch", "关掉后不扫描、不连接，省电。": "Off: no scanning or connecting; saves power.",
 "可用网络": "Available networks", "密码（开放网络可留空）": "Password (leave empty for open networks)",
 "重新扫描": "Rescan",
 "虚拟机里没有无线网卡是正常的；需要时把 USB 无线网卡直通给虚拟机即可。":
   "VMs normally have no Wi-Fi adapter; pass through a USB Wi-Fi adapter when needed.",
 "未检测到无线网卡（当前直连网络为有线 / 虚拟网卡）。":
   "No wireless adapter detected (current connection is wired / virtual NIC).",
 "无线网卡：": "Wireless adapter: ", "开放": "Open", "连接成功：": "Connected: ", "结果：": "Result: ",
 "蓝牙适配器、配对与已连接设备（BlueZ）": "Bluetooth adapter, pairing & connected devices (BlueZ)",
 "未检测到蓝牙适配器。": "No Bluetooth adapter detected.",
 "虚拟机需要直通 USB 蓝牙适配器。": "A VM needs a USB Bluetooth dongle passed through.",
 "请确认硬件是否带蓝牙。": "Check whether the hardware has Bluetooth.",
 "蓝牙开关": "Bluetooth switch", "扫描附近设备": "Scan nearby devices",
 "已配对设备：\n": "Paired devices:\n", "蓝牙已%s": "Bluetooth %s",
 "已发送配对请求": "Pairing request sent",
 "有线 / 虚拟网卡状态、主机名与代理": "Wired / virtual NIC status, hostname & proxy",
 "连接状态": "Connection status", "主机名": "Hostname",
 "主机名只允许字母、数字、点和连字符；改完立即生效。":
   "Hostname may contain letters, digits, dots and hyphens; applied immediately.",
 "代理": "Proxy", "当前环境变量：HTTP_PROXY=%s": "Current environment: HTTP_PROXY=%s",
 "如需代理，可在「AI 助手」里给接口单独配置请求头，":
   "For a proxy, configure per-endpoint headers in AI Assistant,",
 "或在 ~/.xprofile 里写 export HTTPS_PROXY=…": "or add export HTTPS_PROXY=… to ~/.xprofile.",
 "USB：未发现设备": "USB: no devices found", "== 移动存储 / 外接盘 ==": "== Removable storage / external drives ==",
 "== 打印机 ==": "== Printers ==", "未添加打印机": "No printers added",
 "== 摄像头 / 采集 ==": "== Cameras / capture ==", "== 蓝牙 ==": "== Bluetooth ==",
 "无已配对设备": "No paired devices", "== 串口 / 其他 ==": "== Serial / other ==",
 "没有 IPv4 地址": "No IPv4 address", "\n网关：": "\nGateway: ", "主机名：": "Hostname: ",
 "手机 / 平板与这台电脑互通：用开源 KDE Connect 做通知同步与文件互传，":
   "Phone / tablet integration: notification sync and file transfer via open-source KDE Connect,",
 "另附一个零依赖的局域网文件共享。": "plus a zero-dependency LAN file share.",
 "KDE Connect（开源，GPL）": "KDE Connect (open source, GPL)",
 "已安装。手机端装同名 App，同一 Wi-Fi 下即可发现本机。":
   "Installed. Install the same app on your phone; it discovers this PC on the same Wi-Fi.",
 " 台设备已配对": " device(s) paired", "打开 KDE Connect 设置": "Open KDE Connect settings",
 "未安装。点下面按钮会调用系统包管理器安装（需要联网，约 30–60MB）。":
   "Not installed. The button below installs it via the system package manager (online, ~30–60 MB).",
 "安装 KDE Connect": "Install KDE Connect",
 "局域网文件共享（本机临时 HTTP）": "LAN file share (temporary local HTTP)",
 "未开启": "Off", "在 ~/共享 上开启（端口 8899）": "Share ~/共享 (port 8899)",
 "同一局域网的手机/电脑用浏览器打开上面显示的地址即可下载文件；":
   "Devices on the same LAN can open the address above in a browser to download files;",
 "只在本机网段可见，防火墙默认拦截外网。": "visible only on the local subnet; the firewall blocks external access.",
 "已连接的外接设备（实时探测）": "Connected external devices (live detection)",
 "正在读取…": "Reading…", "打开文件管理器看外接盘": "Open file manager for external drives",
 "任何 USB 设备（U 盘、移动硬盘、打印机、摄像头、串口线、采集卡、":
   "Any USB device (flash drive, portable disk, printer, camera, serial cable, capture card,",
 "手机、网卡、蓝牙适配器）插上就会出现在这里，不用重启。":
   "phone, NIC, Bluetooth dongle) appears here when plugged in — no reboot needed.",
 "正在安装 KDE Connect，请稍候…": "Installing KDE Connect, please wait…",
 "安装结束：": "Install finished: ", "文件共享已在运行": "File share already running",
 "~/共享": "~/共享", "共享启动失败：端口 8899 可能被占用": "Share failed to start: port 8899 may be in use",
 "已开启：http://%s:8899/  （目录 ~/共享）": "Sharing: http://%s:8899/  (folder ~/共享)",
 "本机IP": "local IP",
 "文件共享已开启；局域网内知道地址的人可读取共享目录":
   "File share is on; anyone on the LAN who knows the address can read the shared folder",
 "共享启动失败：%s": "Share failed to start: %s",
 "运行中：http://%s:8899/  （目录 ~/共享）": "Running: http://%s:8899/  (folder ~/共享)",
 "壁纸、主题、图标与桌面图标开关": "Wallpaper, theme, icons & desktop icon switches",
 "壁纸": "Wallpaper", "应用壁纸": "Apply wallpaper", "主题与图标": "Theme & icons",
 "界面主题": "UI theme", "图标主题": "Icon theme",
 "第三方开源软件（Blender、GIMP、Firefox 等）保留它们自己的图标；":
   "Third-party open-source apps (Blender, GIMP, Firefox, …) keep their own icons;",
 "只有 Avery 系统自带组件用自绘图标。": "only built-in Avery components use our own icons.",
 "应用主题": "Apply theme", "桌面图标": "Desktop icons", "回收站": "Trash",
 "文件系统": "File system", "主文件夹": "Home folder", "工具箱": "Toolbox", "系统设置": "System settings",
 "桌面图标由自研桌面层绘制，改动立即生效；":
   "Desktop icons are drawn by our desktop layer; changes apply immediately;",
 "关掉只是不显示，不会删除任何文件。": "turning them off only hides them — no files are deleted.",
 "壁纸应用失败：%s": "Failed to apply wallpaper: %s", "主题已应用": "Theme applied",
 "主题写入失败，请检查 xfconf 服务": "Failed to write theme; check the xfconf service",
 "✓ 已显示 ": "✓ Shown ", "✓ 已隐藏 ": "✓ Hidden ",
 "✗ 桌面图标设置写入失败：%s": "✗ Failed to write desktop icon setting: %s",
 "分辨率、刷新率、界面缩放与屏幕亮度": "Resolution, refresh rate, UI scaling & brightness",
 "显示器": "Monitor", "分辨率（%s）": "Resolution (%s)", "刷新率": "Refresh rate",
 "界面缩放": "UI scale", "亮度（软件调光）": "Brightness (software dimming)",
 "分辨率与缩放作用于整机；亮度用 xrandr 软件调光，":
   "Resolution and scaling apply system-wide; brightness uses xrandr software dimming —",
 "不支持的显卡上滑块无效属正常。": "the slider has no effect on unsupported GPUs.",
 "图形加速（合成器 / 垂直同步）": "Graphics acceleration (compositor / VSync)",
 "窗口合成（阴影、圆角、过渡动画）": "Window compositing (shadows, rounded corners, transitions)",
 "垂直同步（减少撕裂，低端显卡可关）": "VSync (reduces tearing; can be off on low-end GPUs)",
 "当前渲染器：%s": "Current renderer: %s", "未知（未装 glxinfo）": "unknown (glxinfo not installed)",
 "合成器状态：%s · Xorg 驱动：%s": "Compositor: %s · Xorg driver: %s",
 "恢复默认显示（xrandr --auto）": "Restore default display (xrandr --auto)",
 "窗口合成已%s": "Window compositing %s", "合成设置写入失败": "Failed to write compositor setting",
 "垂直同步已%s": "VSync %s", "垂直同步写入失败": "Failed to write VSync setting",
 "分辨率变更后重建刷新率候选项，并默认选当前/最高那档。":
   "After a resolution change, refresh-rate options are rebuilt; current/highest is selected.",
 "已恢复默认显示设置": "Default display settings restored",
 "该分辨率不支持 %s Hz，已改用支持的最高刷新率":
   "This resolution does not support %s Hz; using the highest supported rate",
 "显示设置已应用": "Display settings applied",
 "部分显示设置未应用；请检查分辨率/刷新率组合":
   "Some display settings were not applied; check the resolution/refresh-rate combination",
 "输出设备与音量（PulseAudio / PipeWire）": "Output devices & volume (PulseAudio / PipeWire)",
 "输出": "Output", "输出设备": "Output device", "音量": "Volume", "应用音量": "Apply volume",
 "静音 / 取消静音": "Mute / unmute", "测试音": "Test sound",
 "虚拟机默认用虚拟声卡；宿主机有声音输出时才能在客户机里听到。":
   "VMs use a virtual sound card; you hear audio only if the host outputs sound.",
 "输入（麦克风 / 采集卡 / 耳机麦）": "Input (microphone / capture card / headset mic)",
 "未检测到输入设备": "No input device detected", "输入设备": "Input device",
 "麦克风音量": "Microphone volume", "录音 3 秒测试": "Record 3-second test",
 "检测到的采集设备：": "Detected capture devices: ",
 " 个声卡输入 · 录到的文件保存在 ~/录音 下，可直接播放确认。":
   " sound-card input(s) · recordings are saved under ~/录音 and can be played back.",
 "笔记本内置麦、USB 麦克风、带麦耳机、采集卡插上后刷新本页即可看到。":
   "Built-in mics, USB microphones, headsets and capture cards appear here after refresh.",
 "麦克风音量 %d%%": "Microphone volume %d%%", "已切换麦克风静音状态": "Microphone mute toggled",
 "~/录音": "~/录音", "测试-%H%M%S.wav": "test-%H%M%S.wav", "已录音：%s": "Recorded: %s",
 "没录到声音：检查输入设备是否被静音或未接入":
   "No audio captured: check whether the input is muted or unplugged",
 "音量 %d%%": "Volume %d%%", "已切换静音状态": "Mute toggled",
 "已播放测试音（听不到请看输出设备是否是虚拟声卡）":
   "Test sound played (if silent, check whether the output is a virtual sound card)",
 "通知横幅、免打扰与任务栏（胶囊）行为": "Notification banners, Do Not Disturb & dock (capsule) behavior",
 "通知": "Notifications", "免打扰": "Do Not Disturb",
 "打开后所有通知静默进历史，不弹横幅。": "When on, notifications go silently to history — no banners.",
 "发一条测试通知": "Send a test notification", "打开通知历史": "Open notification history",
 "通知服务：%s": "Notification service: %s", "任务栏（胶囊）": "Dock (capsule)",
 "固定显示（不自动隐藏）": "Always show (no auto-hide)", "胶囊大小": "Capsule size",
 "应用并重启任务栏": "Apply & restart dock",
 "胶囊右侧固定有一个 Avery AI 入口；未配置 Key 时它是灰的，":
   "The capsule always has an Avery AI entry on the right; it is greyed out until a key is set —",
 "点一下会跳到 AI 设置。": "clicking it opens AI settings.",
 "免打扰设置写入失败": "Failed to write Do Not Disturb setting",
 "还没有通知历史": "No notification history yet",
 "杀掉胶囊并由守护脚本重新拉起（守护不存在就先起守护）":
   "Restart the capsule via the guard script (starts the guard first if needed)",
 "任务栏已重启": "Dock restarted",
 "本机检测结果：%s · %s %s": "Detected: %s · %s %s", "设备规格": "Device specifications",
 "机型": "Model", "处理器": "Processor", "线程 / 内存": "Threads / memory",
 "%s 线程 · %s MB（可用 %s MB）": "%s threads · %s MB (%s MB available)",
 "显卡": "Graphics", "电池": "Battery", "有（%s）": "Yes (%s)",
 "无（台式机 / 虚拟机，插电运行）": "No (desktop / VM, on AC power)",
 "系统版本": "System version", "%s · 内核 %s · %s": "%s · kernel %s · %s",
 "复制系统信息": "Copy system info", "重新检测": "Re-detect", "打开此电脑": "Open This PC",
 "时间与日期": "Time & date", "自动同步网络时间（NTP）": "Sync network time automatically (NTP)",
 "开启后由 systemd-timesyncd 向时间服务器校时。": "When on, systemd-timesyncd syncs with time servers.",
 "时区": "Time zone", "应用时区": "Apply time zone", "系统信息": "System info",
 "软件包": "Packages", "会话": "Session",
 "开源许可：桌面环境与系统组件使用开源软件（GPL 等自由软件许可）；":
   "Licensing: the desktop environment and system components use open-source software (GPL etc.);",
 "Avery 自有组件（胶囊任务栏、本地工具箱、设置中心、AI 助手、":
   "Avery's own components (capsule dock, local toolbox, settings center, AI assistant,",
 "系统图标）为自研原创实现。第三方程序保留各自图标与许可，未做改写。":
   "system icons) are original implementations. Third-party apps keep their icons and licenses.",
 "现在：%Y年%m月%d日 %H:%M:%S（%A）": "Now: %Y-%m-%d %H:%M:%S (%A)",
 "已同步：%s": "Synchronized: %s", "系统信息已复制到剪贴板": "System info copied to clipboard",
 "已重新检测：%s": "Re-detected: %s", "时区：": "Time zone: ",
 "已安装的图形程序；可打开或卸载（卸载走系统包管理器）":
   "Installed graphical apps; open or uninstall (via the system package manager)",
 "搜索应用…": "Search apps…",
 "找不到「%s」对应的软件包，请用软件中心卸载":
   "No package found for “%s”; uninstall it from the software center",
 "卸载 %s？": "Uninstall %s?",
 "将卸载 %s。系统会先模拟依赖，可能移除桌面核心组件时拒绝。":
   "%s will be uninstalled. Dependencies are simulated first; removal of core desktop components is refused.",
 "卸载完成：": "Uninstall finished: ", "卸载被拒绝或失败：": "Uninstall refused or failed: ",
 "卸载失败：%s": "Uninstall failed: %s",
 "白板、壁纸、加速、清理、卸载都在这里；安装与更新会联网，卸载不等同可逆。":
   "Whiteboard, wallpaper, boost, cleanup and uninstall live here; install/update go online, uninstall is not reversible.",
 "加速引擎 · 疾风 Gale": "Boost engine · Gale", "状态未知": "Status unknown",
 "打开加速面板": "Open boost panel", "一键清理": "One-click cleanup",
 "白板（教学 / 开会）": "Whiteboard (teaching / meetings)",
 "多页画布、画笔 / 荧光笔 / 橡皮、导出 PNG 与 PDF，支持全屏演示。":
   "Multi-page canvas, pen / highlighter / eraser, PNG & PDF export, fullscreen presentation.",
 "打开白板": "Open whiteboard", "壁纸与锁屏": "Wallpaper & lock screen",
 "桌面壁纸和锁屏壁纸可以分别设置，支持任意本地图片。":
   "Desktop and lock-screen wallpapers can be set separately; any local image works.",
 "设置壁纸": "Set wallpaper", "输入法与词库": "Input method & dictionaries",
 "候选词数量、模糊音、云拼音开关，以及行业词库一键导入（本地词库，不联网）。":
   "Candidate count, fuzzy pinyin, cloud pinyin, and one-click industry dictionaries (local, offline).",
 "打开输入法设置": "Open input method settings", "软件卸载": "App uninstall",
 "只列出你自己装的软件，系统组件自动过滤，卸载前二次确认。":
   "Lists only apps you installed; system components are filtered out; double confirmation before uninstall.",
 "卸载软件": "Uninstall apps", "应用工坊（AI 写软件）": "App Forge (AI writes apps)",
 "用一句话描述需求，Avery AI 直接生成一个可运行的专属小程序，":
   "Describe what you need in one sentence; Avery AI generates a runnable mini-app,",
 "自动生成中文应用图标；没配 AI 也可以用内置模板。":
   "with an app icon; built-in templates work without AI.",
 "打开应用工坊": "Open App Forge", "我的应用目录": "My apps folder", "~/应用": "~/应用",
 "权限与快捷键": "Permissions & shortcuts",
 "软件权限在「隐私和安全」里统一管理；Super 组合键可以随时查。":
   "App permissions are managed under Privacy & security; Super shortcuts can be looked up anytime.",
 "权限中心": "Permission center", "快捷键速查": "Shortcut reference",
 "系统更新（补丁包）": "System update (patch packages)",
 "openAveryOS 7 用补丁包升级，不必重装：sudo avery-patch apply 补丁文件。":
   "openAveryOS 7 upgrades via patch packages — no reinstall: sudo avery-patch apply <patch>.",
 "本机屏幕使用时长（纯本地统计，不上传）": "Screen time on this device (local only, never uploaded)",
 "今天": "Today",
 "统计方式：每 30 秒采样鼠标与活动窗口；连续 10 分钟无输入按空闲处理。":
   "Method: samples mouse & active window every 30 s; 10 min without input counts as idle.",
 "最近 7 天": "Last 7 days", "提醒": "Reminders", "开启使用提醒": "Enable usage reminders",
 "连续使用超过设定时长时，用系统通知提醒休息。":
   "When continuous use exceeds the limit, a notification suggests a break.",
 "提醒阈值（分钟）": "Reminder threshold (minutes)", "0 分钟": "0 min",
 "还没有数据": "No data yet",
 "字体、对比度、鼠标指针与屏幕阅读": "Font, contrast, mouse pointer & screen reading",
 "显示": "Display", "字体大小（%）": "Font size (%)", "应用字体大小": "Apply font size",
 "高对比度主题": "High-contrast theme", "鼠标与键盘": "Mouse & keyboard",
 "指针大小": "Pointer size", "应用指针大小": "Apply pointer size",
 "键盘辅助功能（系统真实设置）": "Keyboard accessibility (real system settings)",
 "粘滞键、慢速键、弹跳键在 XFCE 辅助功能面板中设置；这里不再放假开关。":
   "Sticky / slow / bounce keys are configured in the XFCE accessibility panel; no fake switches here.",
 "屏幕阅读 / 屏幕键盘": "Screen reader / on-screen keyboard",
 "屏幕阅读器（Orca）：%s": "Screen reader (Orca): %s",
 "已安装，点下面启动": "installed — launch below", "启动 Orca": "Launch Orca", "安装 Orca": "Install Orca",
 "打开屏幕键盘": "Open on-screen keyboard", "安装屏幕键盘": "Install on-screen keyboard",
 "正在安装 %s…": "Installing %s…", "%s 安装完成": "%s installed", "%s 安装失败：%s": "%s install failed: %s",
 "字体已调整到 %d%%": "Font size set to %d%%", "字体设置写入失败": "Failed to write font setting",
 "主题：": "Theme: ", "主题写入失败": "Failed to write theme",
 "指针大小 %d": "Pointer size %d", "指针大小写入失败": "Failed to write pointer size",
 "分区占用、清理与空间分析": "Partition usage, cleanup & space analysis",
 "分区": "Partition", "%s / %s 已用（%s）": "%s / %s used (%s)", "清理": "Cleanup",
 "会清理：APT 缓存、systemd 日志（保留 32MB）、":
   "Cleans: APT cache, systemd journal (keeps 32 MB),",
 "/tmp 中未被进程占用的临时文件（Avery 自己的文件、X11/ICE socket 除外）。":
   "unused temp files in /tmp (Avery's own files and X11/ICE sockets are kept).",
 "不会动你的文档、回收站和已装软件。": "Your documents, trash and installed apps are never touched.",
 "清空回收站": "Empty trash", "主目录大文件 / 大目录（Top 10）": "Large files / folders in home (Top 10)",
 "释放约 %d MB。": "Freed about %d MB.", "清理未完成。": "Cleanup incomplete.",
 "清理完成，释放约 %d MB": "Cleanup done, freed about %d MB", "清理失败：": "Cleanup failed: ",
 "清空回收站？": "Empty trash?", "此操作不可撤销。": "This cannot be undone.",
 "回收站已清空": "Trash emptied", "部分文件未能删除，请检查占用":
   "Some files could not be deleted; check whether they are in use",
 "扫描中…": "Scanning…", "没有读到": "Nothing read",
 "有电池时显示电量与省电；没有电池就只保留屏幕与休眠策略":
   "With a battery: charge & power saving; without: only screen & sleep policies",
 "电池 %s": "Battery %s", "状态：%s · 型号：%s": "Status: %s · model: %s",
 "省电与合盖": "Power saving & lid close",
 "配置低亮度 / 合盖动作（XFCE 电源管理）": "Configure low brightness / lid action (XFCE power manager)",
 "没有检测到电池": "No battery detected",
 "本机是 %s，没有电池供电，所以电量、省电模式这类项目不存在——":
   "This is a %s without battery power, so charge / power-saving items do not exist —",
 "这里不放灰色无效开关。": "no greyed-out fake switches here.",
 "电源状态": "Power status", "外接供电（AC）": "AC power",
 "屏幕与休眠": "Screen & sleep",
 "配置关屏 / 休眠 / 自动锁屏（系统真实设置）": "Configure screen off / sleep / auto-lock (real system settings)",
 "这些策略由 xfce4-power-manager 与 light-locker 执行；":
   "These policies are enforced by xfce4-power-manager and light-locker;",
 "在虚拟机里关闭屏幕不影响宿主机。": "turning off the screen in a VM does not affect the host.",
 "只在检测到触控板硬件时出现": "Shown only when touchpad hardware is detected",
 "设备": "Device", "检测到：": "Detected: ", "轻点即点击": "Tap to click",
 "双指滚动": "Two-finger scrolling", "打字时禁用触控板": "Disable touchpad while typing",
 "指针速度": "Pointer speed", "应用速度": "Apply speed", "已设置 %s": "Set %s",
 "指纹、登录密码与锁屏": "Fingerprint, login password & lock screen",
 "指纹": "Fingerprint",
 "检测到指纹设备；可安装 fprintd 后在本页登记指纹。":
   "Fingerprint device detected; install fprintd to enroll fingerprints here.",
 "安装 fprintd": "Install fprintd",
 "没有检测到指纹硬件（虚拟机通常也没有），因此不显示指纹登记入口。":
   "No fingerprint hardware detected (VMs usually have none), so enrollment is hidden.",
 "登录密码": "Login password", "当前用户": "Current user",
 "新密码": "New password", "再输一次": "Repeat password", "修改密码": "Change password",
 "密码只通过标准输入交给 chpasswd，不会写进日志或命令行。":
   "The password is passed to chpasswd via stdin only — never logged or put on the command line.",
 "锁屏": "Lock screen", "配置空闲自动锁屏（light-locker 设置）":
   "Configure idle auto-lock (light-locker settings)",
 "立即锁屏": "Lock now",
 "会话锁由 light-locker 执行并走 PAM 校验；": "Session locking is done by light-locker with PAM;",
 "它挡得住 X 会话，不是自绘图片。": "it really locks the X session — not a drawn picture.",
 "锁屏回真实结果：没设密码或没有 locker 时不能说\"已锁定\"。":
   "Lock reports real results: without a password or locker it never claims “locked”.",
 "锁屏失败：%s": "Lock failed: %s", "已锁定": "Locked",
 "没有可用的锁屏服务；未锁定。请安装 light-locker":
   "No lock service available; not locked. Install light-locker",
 "已请求锁屏，但未检测到锁屏窗口": "Lock requested, but no lock window detected",
 "密码至少 6 位": "Password must be at least 6 characters",
 "两次输入不一致": "Passwords do not match",
 "密码已修改；密码状态与自动登录已同步": "Password changed; password state & auto-login synced",
 "密码未修改": "Password not changed",
 "防火墙、应用隔离、设备权限与审计": "Firewall, app isolation, device permissions & audit",
 "防火墙": "Firewall", "启用防火墙（默认拒绝入站）": "Enable firewall (deny incoming by default)",
 "当前：%s": "Current: %s", "应用隔离": "App isolation", "安全更新": "Security updates",
 "设备权限": "Device permissions", "摄像头": "Camera",
 "（检测到 /dev/video*；是否可访问取决于程序权限）":
   "(/dev/video* detected; access depends on app permissions)",
 "麦克风": "Microphone", "已接入 PulseAudio": "Connected via PulseAudio",
 "定位": "Location", "未启用（系统不上报位置）": "Off (the system does not report location)",
 "遥测": "Telemetry",
 "Avery 自带组件不主动上传使用统计；使用云端 AI 时，对话按请求发送给所配置服务":
   "Built-in Avery components never upload usage stats; with cloud AI, chats are sent to the configured service per request",
 "应用权限": "App permissions",
 "这里显示已接入 Avery 授权组件的调用记录与自愿授权状态。":
   "Shows call records and voluntary grants for apps integrated with Avery authorization.",
 "它不是第三方应用强制沙箱；普通 Linux 软件仍由系统用户权限和 AppArmor 等机制约束。":
   "This is not a forced sandbox; regular Linux apps are still confined by user permissions and AppArmor.",
 "暂无应用申请过权限": "No app has requested permissions yet",
 "打开权限中心": "Open permission center", "重置全部授权": "Reset all grants",
 "审计": "Audit",
 "AI 执行的每条命令、每次文件操作都写入 ~/.local/share/avery/audit.log，":
   "Every AI command and file operation is logged to ~/.local/share/avery/audit.log,",
 "可在任务管理器里查看。": "viewable in Task Manager.",
 "查看审计日志": "View audit log", "查看登录记录": "View login records",
 "最近登录记录": "Recent login records",
 "已重置全部应用授权，下次使用会重新询问": "All app grants reset; you will be asked again next time",
 "重置失败：%s": "Reset failed: %s", "防火墙：": "Firewall: ",
 "账户、头像与自动登录": "Account, avatar & auto-login", "当前账户": "Current account",
 "用户名": "Username", "主目录": "Home directory", "用户组": "Groups",
 "其他账户": "Other accounts", "头像": "Avatar", "当前头像：%s": "Current avatar: %s",
 "默认（A 字标）": "default (A logo)", "从图片设置头像（选择文件）": "Set avatar from image (choose file)",
 "登录": "Login", "开机自动登录到 %s": "Auto-login at boot as %s",
 "自动登录会跳过密码输入；共用电脑建议关闭。":
   "Auto-login skips the password; turn it off on shared computers.",
 "修改密码…": "Change password…", "选择头像图片": "Choose avatar image",
 "图片": "Images", "头像已更新": "Avatar updated", "设置失败：%s": "Setting failed: %s",
 "接入任意 OpenAI 兼容接口；Key 只存在本机，权限 0600":
   "Any OpenAI-compatible endpoint; the key stays on this device, mode 0600",
 "接口": "Endpoint",
 "https://api.openai.com/v1 或 https://api.deepseek.com/v1":
   "https://api.openai.com/v1 or https://api.deepseek.com/v1",
 "接口地址": "Endpoint URL", "可选：组织 / 项目 ID（org-…）": "Optional: org / project ID (org-…)",
 "组织 / 项目": "Org / project",
 "可选：额外请求头 JSON，如 {\"api-key\":\"…\"}": "Optional: extra headers JSON, e.g. {\"api-key\":\"…\"}",
 "额外请求头": "Extra headers", "模型": "Model", "温度": "Temperature",
 "最大回复长度": "Max reply length", "超时（秒）": "Timeout (s)", "测试连接": "Test connection",
 "工作方式": "Working mode", "严格：每步都要我确认": "Strict: confirm every step",
 "智能：只确认有风险的动作（推荐）": "Smart: confirm risky actions only (recommended)",
 "自动：全部自动执行，仅拦高危命令": "Auto: run everything, block only high-risk commands",
 "确认策略": "Confirmation policy", "流式输出（边生成边显示）": "Streaming output (show while generating)",
 "最多连续工具轮数": "Max consecutive tool rounds",
 "AI 会自己拆步骤：查硬件 → 开应用 → 点界面 → 汇总结果，":
   "AI breaks tasks into steps: inspect hardware → open apps → click UI → summarize;",
 "最多连续执行这么多轮，防止绕圈。": "this caps consecutive rounds to prevent loops.",
 "能力开关": "Capability switches",
 "允许 AI 执行终端命令（默认关闭）": "Allow AI to run terminal commands (off by default)",
 "允许联网搜索": "Allow web search", "允许接管浏览器": "Allow browser control",
 "允许模拟鼠标点击 / 按键": "Allow simulated mouse clicks / keys",
 "允许 AI 自动输入文字": "Allow AI to type text",
 "自动执行命令（不再逐条弹确认）": "Auto-run commands (no per-command confirmation)",
 "AI 能调用的底层能力：系统信息、设备清单、工作区切换、":
   "Low-level capabilities available to AI: system info, device list, workspace switching,",
 "窗口控制（聚焦/最小化/关闭）、打开应用、文件整理、命令执行（带确认）。":
   "window control (focus/minimize/close), launching apps, file tidying, command execution (with confirmation).",
 "直接输入或点「粘贴」；Key 保存在 ~/.config/avery/ai.json（仅本人可读）":
   "Type directly or click Paste; the key is stored in ~/.config/avery/ai.json (owner-readable only)",
 "已粘贴 %d 个字符": "Pasted %d characters", "剪贴板是空的": "Clipboard is empty",
 "粘贴失败：%s": "Paste failed: %s",
 "请填写接口地址，例如 https://api.openai.com/v1":
   "Fill in the endpoint URL, e.g. https://api.openai.com/v1",
 "已保存（%s · %s）": "Saved (%s · %s)", "先填 API Key 再测试": "Fill in the API key before testing",
 "测试中…": "Testing…", "只回复两个字：正常": "Reply with exactly: OK",
 "✅ 连接成功 · %.1f 秒 · 模型回复「%s」· 用量 %s%s":
   "✅ Connected · %.1f s · model replied “%s” · usage %s%s",
 "（跳过证书校验）": " (certificate check skipped)", "❌ 失败：%s": "❌ Failed: %s",
 # 语言页（7.3.5 新增）
 "系统语言": "System language",
 "选择界面与系统区域语言。切换后新打开的窗口立即生效；":
   "Choose the interface and system locale language. New windows switch immediately;",
 "胶囊与已打开的程序在重新登录后完全生效。":
   "the capsule and already-open apps fully switch after re-login.",
 "简体中文界面，系统区域 zh_CN.UTF-8": "Simplified Chinese interface, locale zh_CN.UTF-8",
 "English interface, locale en_US.UTF-8": "English interface, locale en_US.UTF-8",
 "切换语言": "Switch language",
 "已切换到%s，重新登录后完全生效": "Switched to %s; full effect after re-login",
 "当前语言：%s": "Current language: %s",
 # 胶囊 / 启动器 / 缩略图
 "搜索应用或文件…   （输入即搜，Esc 关闭）": "Search apps or files…   (type to search, Esc to close)",
 "↑↓←→ 选择 · Enter 打开 · Esc 关闭": "↑↓←→ select · Enter open · Esc close",
 "回车：在文件里搜索「%s」 · Esc 关闭": "Enter: search files for “%s” · Esc close",
 "在文件里搜索「%s」": "Search files for “%s”",
 "找到 %d 项 · Enter 打开 · Esc 关闭": "%d item(s) found · Enter open · Esc close",
 "共 %d 个应用 · 输入文字可搜索应用和文件 · Esc 关闭":
   "%d apps · type to search apps and files · Esc close",
 "（%s）": " (%s)", "关闭窗口": "Close window", "最小化": "Minimize",
 "启动器 / Launcher": "Launcher", "Avery 启动器": "Avery Launcher",
 "控制中心 · 免打扰/护眼/深色/录屏/截屏/计算器（Ctrl+Alt+C）":
   "Control Center · DND / eye care / dark / record / screenshot / calculator (Ctrl+Alt+C)",
 "快捷菜单 · 消息/输入法/音量/电池/任务中心/截屏/录屏（Ctrl+Alt+Q）":
   "Quick Menu · messages / IME / volume / battery / tasks / screenshot / record (Ctrl+Alt+Q)",
 "工作空间：左键下一个 · 右键选择（Ctrl+Alt+←/→）":
   "Workspaces: left-click next · right-click pick (Ctrl+Alt+←/→)",
 "（已就绪 · Ctrl+Alt+A）": " (ready · Ctrl+Alt+A)",
 "AI 未配置 · 点击填写 API 地址与 Key": "AI not configured · click to set endpoint & key",
 "工作区 %d": "Workspace %d", "工作空间管理（设置）": "Workspace settings",
 "有线": "Wired", "离线": "Offline", "网络：%s %s": "Network: %s %s",
 "还有 %d 个窗口 · 点开看全部（可滑动）": "%d more window(s) · click to see all (scrollable)",
 "全部窗口（%d）": "All windows (%d)", "✕ 收起": "✕ Collapse", "切换": "Switch",
 "还原窗口": "Restore window", "最小化到胶囊": "Minimize to capsule",
 "激活到当前工作区": "Move to current workspace",
 "彻底结束进程（打开任务管理器）": "Kill process (open Task Manager)",
 "固定到胶囊（右键可取消）": "Pin to capsule (right-click to unpin)",
 "窗": "Win", "搜索应用和文件…": "Search apps and files…",
 "↑↓ 选择 · Enter 打开 · Esc 关闭": "↑↓ select · Enter open · Esc close",
 "应用（无匹配）": "Apps (no match)", "文件": "Files",
 "没有匹配的文件（索引可能还没建好）": "No matching files (the index may still be building)",
 "找到 %d 个应用 / %d 个文件 · Enter 打开 · Esc 关闭":
   "%d app(s) / %d file(s) found · Enter open · Esc close",
 "显示 %d 个应用 · 输入文字可同时搜应用和文件":
   "Showing %d apps · type to search apps and files together",
 # 快捷菜单
 "Avery 快捷菜单": "Avery Quick Menu", "快捷菜单": "Quick Menu",
 "输入法": "Input method", "声音": "Sound", "静音": "Mute", "任务中心": "Task center",
 "消息 ▾": "Messages ▾", "消息 ▴": "Messages ▴", "截屏": "Screenshot", "录屏": "Record screen",
 "停止录屏": "Stop recording",
 "Ctrl+Alt+Q 或点胶囊上的总菜单按钮收起": "Ctrl+Alt+Q or the capsule menu button closes this",
 "未装 fcitx5": "fcitx5 not installed", "中文": "Chinese",
 "没有打开的窗口": "No open windows", "最近 %d 条": "%d recent", "暂无消息记录": "No messages yet",
 "截图失败": "Screenshot failed", "无法创建图片目录：%s": "Cannot create Pictures folder: %s",
 "系统里没有可用的截图工具（import / scrot / maim / xfce4-screenshooter）":
   "No screenshot tool available (import / scrot / maim / xfce4-screenshooter)",
 "截图工具返回 %s": "Screenshot tool returned %s", "已截图": "Screenshot taken",
 "保存到 ~/图片": "Saved to ~/图片", "15 秒内没有生成截图文件": "No screenshot file appeared within 15 s",
 "录屏没起来": "Recording failed to start",
 "请查看同目录的 .log；常见原因是 ffmpeg/x11grab 不可用":
   "See the .log next to the file; usually ffmpeg/x11grab is unavailable",
 "录屏已开始": "Recording started", "录屏已结束": "Recording finished",
 "文件在 ~/视频": "File is in ~/视频", "视频已保存到 ~/视频": "Video saved to ~/视频",
 # 控制中心
 "Avery 控制中心": "Avery Control Center", "控制中心": "Control Center",
 "计时器": "Timer", "多少分钟？（1-180）": "How many minutes? (1–180)",
 "计时器已开始": "Timer started", "%d 分钟后提醒你": "Reminder in %d minute(s)",
 "时间到": "Time is up", "%d 分钟计时结束": "%d-minute timer finished",
 "文件保存在 视频 目录": "File saved in the Videos folder",
 "ffmpeg 启动失败，检查 x11grab / 分辨率": "ffmpeg failed to start; check x11grab / resolution",
 "录屏中": "Recording", "再点一次「录屏」结束（文件在 视频 目录）":
   "Click Record again to stop (file in the Videos folder)",
 "没有无线网卡": "No Wi-Fi adapter",
 "本机没有 Wi-Fi 设备，个人热点需要无线网卡": "This device has no Wi-Fi hardware; hotspot needs one",
 "热点没关掉": "Hotspot still on",
 "连接 %s 仍在运行，可到设置里手动断开": "Connection %s is still up; disconnect it in Settings",
 "已关闭热点": "Hotspot off", "无线已恢复为普通模式": "Wi-Fi back to normal mode",
 "热点已开启": "Hotspot on", "SSID: %s\n密码: %s": "SSID: %s\nPassword: %s",
 "热点没起来": "Hotspot failed to start", "nmcli 启动失败": "nmcli failed",
 "正在开启个人热点": "Starting personal hotspot",
 "截图工具启动失败：%s": "Screenshot tool failed to launch: %s",
 "区域截图完成": "Region screenshot done", "截图完成": "Screenshot done",
 "没有生成截图": "No screenshot produced",
 "如果是区域截图，可能是取消了选择；否则请检查截图工具":
   "For region capture the selection may have been cancelled; otherwise check the tool",
 "位置信息": "Location", "飞行模式": "Airplane mode", "无线投屏": "Wireless display",
 "无线投屏：本版未实现": "Wireless display: not implemented in this release",
 "只做了入口检测。要做需要 Miracast/Chromecast 接收端与网络发现，":
   "Only entry detection exists. Real support needs a Miracast/Chromecast receiver and discovery;",
 "已在待办里，暂不承诺可用。": "it is on the roadmap, not promised yet.",
 "省电模式": "Power saver", "护眼模式": "Eye care", "深色模式": "Dark mode",
 "录音机": "Voice recorder", "未找到 Audacity": "Audacity not found",
 "计算器": "Calculator", "未找到 xcalc": "xcalc not found",
 "速记": "Quick note", "未找到 Mousepad": "Mousepad not found",
 "键鼠共享": "Keyboard & mouse sharing",
 "键鼠共享：本版未实现": "Keyboard & mouse sharing: not implemented in this release",
 "设置里还没有配对界面，此入口不做任何连接操作。":
   "There is no pairing UI yet; this entry performs no connection.",
 "区域截屏": "Region screenshot", "个人热点": "Personal hotspot",
 "%s 未生效": "%s did not take effect",
 "系统没有接受这次更改，可能缺少权限或对应服务未运行。":
   "The system did not accept the change — missing permission or the service is not running.",
 "操作失败": "Operation failed",
 "开关 / 工具 · 系统自带开源软件直接打开": "Switches / tools · opens built-in open-source apps directly",
 "快捷键：Ctrl+Alt+C 打开控制中心 · Super+A 启动器":
   "Shortcuts: Ctrl+Alt+C Control Center · Super+A Launcher",
 # OOBE 首启向导
 "欢迎使用 openAveryOS": "Welcome to openAveryOS",
 "第一次启动，先把系统该准备的准备好。大约 10–30 秒，之后每次开机都不再需要。":
   "First boot: getting everything ready. About 10–30 seconds; never needed again.",
 "创建个人目录（应用 / 白板 / 截图）": "Create personal folders (Apps / Whiteboard / Screenshots)",
 "初始化应用权限库": "Initialize app permission store",
 "应用桌面壁纸与锁屏壁纸": "Apply desktop & lock-screen wallpaper",
 "建立字体缓存（首屏文字更快出）": "Build font cache (faster first paint)",
 "建立桌面应用索引（搜索秒出）": "Index desktop apps (instant search)",
 "导入中文行业词库（输入法更准）": "Import Chinese industry dictionaries (better IME)",
 "开启内存自动回收与压缩内存": "Enable memory reclaim & zram compression",
 "注册全局快捷键": "Register global shortcuts",
 "准备中…": "Preparing…", "完成，开始使用吧": "All set — enjoy!", "开始使用": "Get started",
 "%d 项失败，点“重试”补做；下次启动也会继续尝试":
   "%d step(s) failed. Click Retry; we will also retry on next boot.",
 "提示：胶囊左端九宫格＝启动器　Super+A＝Avery AI　Super+W＝白板　":
   "Tips: grid at the capsule's left end = Launcher · Super+A = Avery AI · Super+W = Whiteboard · ",
 "Super+B＝本地工具箱　Ctrl+Shift+Esc＝任务管理器　Super+L＝锁屏":
   "Super+B = Local Toolbox · Ctrl+Shift+Esc = Task Manager · Super+L = Lock screen",
 # 安装器
 "安装 openAveryOS": "Install openAveryOS", "安装到本机硬盘": "Install to internal disk",
 "将把系统镜像写入你选择的磁盘。\n": "The system image will be written to the disk you choose.\n",
 "⚠️ 该磁盘上的**所有数据会被清空**，且不可恢复。\n":
   "⚠️ ALL data on that disk will be erased, irrecoverably.\n",
 "如果是双系统机器，请确认选中的是空盘或你有备份的盘。":
   "On dual-boot machines, make sure you picked an empty disk or one you have backed up.",
 "没有找到安装镜像包（openaveryos.img.gz）。\n请确认是从 openAveryOS 的 ISO 启动的。":
   "Installer image (openaveryos.img.gz) not found.\nMake sure you booted from the openAveryOS ISO.",
 "输入 yes 确认要清空该磁盘": "Type yes to confirm erasing this disk",
 "正在写入：%.2f GB（解压中，百分比无法预先精确计算）":
   "Writing: %.2f GB (decompressing; exact percentage cannot be precomputed)",
 "✓ 写入完成。请拔掉安装盘并重启，系统会从硬盘启动。":
   "✓ Write complete. Remove the install media and reboot; the system will boot from disk.",
 "✗ 写入失败（管道返回 %s）。gunzip 或 dd 任一环节失败都会到这里；目标盘可能已部分写入，请重试。":
   "✗ Write failed (pipeline returned %s). Either gunzip or dd failed; the target may be partially written — retry.",
 "写入失败": "Write failed", "缺少镜像包，无法安装": "Missing image package; cannot install",
 "请先输入 yes 确认": "Type yes to confirm first", "请选择目标磁盘": "Select a target disk",
 "这块盘正在使用中（有分区已挂载），不能作为安装目标":
   "This disk is in use (partitions mounted) and cannot be a target",
 "正在写入 %s …（请勿断电；此操作会整盘覆盖）":
   "Writing %s … (do not power off; this overwrites the whole disk)",
 "正在写盘，不能关闭安装器；请等待完成，避免中途退出失去状态。":
   "Writing in progress — the installer cannot close; wait for completion.",
 "开始安装": "Start installation",
 # 白板
 "纯白": "Plain white", "米黄": "Cream", "浅灰": "Light grey", "黑板": "Blackboard",
 "Avery 白板": "Avery Whiteboard",
 "✏ 画笔": "✏ Pen", "自由书写（鼠标 / 触摸笔）": "Freehand (mouse / stylus)",
 "🖍 荧光笔": "🖍 Highlighter", "半透明高亮，讲重点用": "Translucent highlight for key points",
 "🧽 橡皮": "🧽 Eraser", "擦除笔迹": "Erase strokes", "粗细": "Width",
 "↶ 撤销": "↶ Undo", "撤销上一笔（Ctrl+Z）": "Undo last stroke (Ctrl+Z)",
 "↷ 重做": "↷ Redo", "重做（Ctrl+Y）": "Redo (Ctrl+Y)",
 "🗑 清空本页": "🗑 Clear page", "清空当前页": "Clear current page",
 "⤓ 保存PNG": "⤓ Save PNG", "保存当前页为图片": "Save current page as image",
 "⤓ 导出": "⤓ Export", "导出全部页：PNG + PDF": "Export all pages: PNG + PDF",
 "⛶ 全屏": "⛶ Fullscreen", "全屏演示（F11）": "Fullscreen presentation (F11)",
 "第 1 / 1 页": "Page 1 / 1", "＋ 加页": "+ Add page", "◀ 上一页": "◀ Previous",
 "下一页 ▶": "Next ▶",
 "左键书写 · Ctrl+Z 撤销 · F11 全屏 · 导出可合成 PDF":
   "Left-click to draw · Ctrl+Z undo · F11 fullscreen · export can merge PDF",
 "画笔": "Pen", "荧光笔": "Highlighter", "橡皮": "Eraser",
 "当前工具：%s": "Current tool: %s", "白板绘制异常：%s": "Whiteboard draw error: %s",
 "第 %d / %d 页": "Page %d / %d", "画布尚未显示": "Canvas not shown yet",
 "缺少 cairo 绑定，无法导出（请安装 python3-cairo）":
   "cairo bindings missing; cannot export (install python3-cairo)",
 "保存当前页": "Save current page", "白板-%s.png": "whiteboard-%s.png",
 "已保存：%s": "Saved: %s", "保存失败：%s": "Save failed: %s",
 "~/白板导出-%s": "~/whiteboard-export-%s", "导出失败：%s": "Export failed: %s",
 "已导出：%s （PNG+PDF）": "Exported: %s (PNG+PDF)",
 "已导出 PNG：%s（PDF 合成不可用：%s）": "Exported PNG: %s (PDF merge unavailable: %s)",
 # 此电脑 / 外接设备
 "此电脑": "This PC", "<b>设备和驱动器</b>": "<b>Devices & drives</b>",
 "<b>设备规格</b>": "<b>Device specifications</b>", "电脑": "Computer",
 "文件系统（/）": "File system (/)", "已用 %s / 共 %s · 可用 %s": "%s used / %s total · %s free",
 "没有读到分区信息": "No partition info read", "线程数": "Threads", "内存": "Memory",
 "%d MB 中可用 %d MB": "%d MB available of %d MB", "无线 + 有线": "Wi-Fi + wired",
 "未联网": "Not connected", "有（": "Yes (", "无（外接电源）": "No (AC power)",
 "内置": "Built-in", "%s · 内核 %s": "%s · kernel %s", "屏幕": "Screen",
 "外接设备…": "External devices…",
 "USB、移动硬盘、打印机、摄像头、蓝牙、串口——插上才显示，可多个":
   "USB, portable disks, printers, cameras, Bluetooth, serial — shown when plugged in, multiple supported",
 "打开设置": "Open settings", "硬件体检": "Hardware check",
 "注：设备规格只列内置硬件；外接设备请点「外接设备…」。":
   "Note: specs list built-in hardware only; for external devices click “External devices…”.",
 "无法打开 %s": "Cannot open %s",
 "系统里没有文件管理器（thunar / xdg-open），请安装或手动进入该目录。":
   "No file manager (thunar / xdg-open); install one or open the folder manually.",
 "外接设备": "External devices",
 "USB / 移动存储 / 打印机 / 摄像头 / 蓝牙 / 串口 —— 实时探测，支持多个同时接入":
   "USB / storage / printers / cameras / Bluetooth / serial — live detection, multiple at once",
 "打开 /media": "Open /media", "== USB 设备 ==\n": "== USB devices ==\n",
 "未发现": "None found", "== 移动存储 / 外接分区（可多个） ==": "== Removable storage / external partitions ==",
 "未挂载": "Not mounted", "  [可移动]": "  [removable]",
 "  未检测到外接存储": "  No external storage detected",
 "  未添加打印机": "  No printers added", "== 摄像头 / 视频采集 ==": "== Cameras / video capture ==",
 "  未检测到": "  None detected", "  无已配对设备": "  No paired devices",
 "== 串口 / 调试线 ==": "== Serial / debug cables ==", "  无": "  None",
 # 智能整理
 "Avery 智能整理": "Avery Smart Tidy", "目录：": "Folder: ",
 "移动到": "Move to", "理由": "Reason", "应用整理": "Apply tidy",
 "撤销上一次整理": "Undo last tidy",
 "这个路径不是一个可读目录：%s": "This path is not a readable folder: %s",
 "没有读写权限：%s（整理需要能创建子目录并移动文件）":
   "No read/write permission: %s (tidying needs to create subfolders and move files)",
 "这个目录里没有可整理的文件。": "No files to tidy in this folder.",
 "正在让 %s 分析 %d 个文件…": "Asking %s to analyze %d file(s)…",
 "未配置 AI，使用内置规则整理（按文件类型）。共 %d 个文件。":
   "AI not configured; using built-in rules (by file type). %d file(s).",
 "AI 分析失败（%s），已回退到内置规则。": "AI analysis failed (%s); fell back to built-in rules.",
 "AI 给出 %d 条整理建议，确认后点「应用整理」。":
   "AI proposed %d move(s); review and click Apply tidy.",
 "没有需要移动的文件。": "No files need moving.", "移动失败：%s": "Move failed: %s",
 "没有文件被移动；请检查目录权限或文件是否已被移走。":
   "No files moved; check folder permissions or whether files were already moved.",
 "%s → %d 个文件": "%s → %d file(s)", "已整理 %d 个文件。": "Tidied %d file(s).",
 "其中 %d 个因目标同名已自动加编号（如 -2）并入。":
   "%d were auto-numbered (e.g. -2) due to name clashes.",
 "有 %d 个同名文件连编号都满了，未移动（%s）。":
   "%d same-name file(s) exhausted numbering and were not moved (%s).",
 "有 %d 个文件在分析后已不存在（%s）。": "%d file(s) disappeared after analysis (%s).",
 "记录：%s": "Record: %s", "没有可撤销的整理记录。": "No tidy record to undo.",
 "（已被移走）": "(already moved)", "（原位置已有同名文件）": "(same-name file already at origin)",
 "已撤销 %d 个文件的移动。": "Undid moves of %d file(s).",
 "未撤销 %d 个：%s": "%d not undone: %s", "%d 个文件": "%d file(s)",
 "撤销失败：%s": "Undo failed: %s", "~/下载": "~/下载",
 "文档": "Documents", "音频": "Audio", "压缩包": "Archives", "安装包": "Installers",
 "代码": "Code", "扩展名 %s": "Extension %s", "其他": "Other", "无匹配类型": "No matching type",
 # AI 助手界面
 "新对话": "New chat", "会话保存在本机": "Chats stay on this device",
 "删除这个会话": "Delete this chat", "严格确认": "Strict confirm", "智能确认": "Smart confirm",
 "自动执行": "Auto-run", "AI 动手前的确认策略": "Confirmation policy before AI acts",
 "AI 设置：接口、Key、模型、权限": "AI settings: endpoint, key, model, permissions",
 "整理下载文件夹": "Tidy my Downloads", "看看这台电脑配置": "Show this PC's specs",
 "清理缓存腾空间": "Clean caches to free space", "装个截图工具": "Install a screenshot tool",
 "现在几点了": "What time is it",
 "Enter 发送 · Shift+Enter 换行": "Enter to send · Shift+Enter for newline",
 "新对话开始。想让我做什么？\n比如：「把窗口都整理一下」「看看磁盘还剩多少」":
   "New chat. What shall I do?\nE.g. “tidy up the windows” or “how much disk is left”",
 "「打开设置里的蓝牙」「帮我在火狐搜今天的新闻」。":
   "“open Bluetooth settings”, “search today's news in Firefox”.",
 "这个会话还没有内容。直接说要做什么就行，比如「看看这台电脑配置」。":
   "This chat is empty. Just say what to do, e.g. “show this PC's specs”.",
 "你": "You", "复制失败：%s": "Copy failed: %s", "● 正在执行 ": "● Running ",
 "还没配置接口。点 ⚙ → AI 助手 填写 Base URL / API Key / 模型名。":
   "No endpoint configured. Click ⚙ → AI Assistant and fill in Base URL / API key / model.",
 "思考中…": "Thinking…", "正在停止…": "Stopping…", "已停止": "Stopped",
 "（模型没有返回内容）": "(the model returned nothing)",
 "（模型重复要求同一个动作，已中止以防死循环）":
   "(the model repeated the same action; aborted to prevent a loop)",
 "已中止": "Aborted", "用户已停止": "Stopped by user", "用户拒绝": "Denied by user",
 "已阻止": "Blocked", "执行失败": "Execution failed", "未知工具": "Unknown tool",
 "（工具调用达到上限 %d 轮，先停在这里，你可以让我继续）":
   "(tool rounds hit the %d-round cap; paused here — ask me to continue)",
 "达到轮数上限": "Round cap reached", "工具执行异常：%s": "Tool error: %s",
 "工具超时": "Tool timed out", "失败": "Failed", "拒绝": "Deny", "允许": "Allow",
 "已阻止：这条命令可能破坏系统。如确需执行请自己在终端运行。":
   "Blocked: this command could damage the system. Run it yourself in a terminal if truly needed.",
 "允许 AI 执行这条命令？": "Allow AI to run this command?",
 "允许 AI 后台执行？": "Allow AI to run in background?",
 "允许 AI 安装软件包？": "Allow AI to install packages?",
 "允许 AI 写入文件？": "Allow AI to write files?",
 "允许 AI 把文件移到回收站？": "Allow AI to move files to trash?",
 "允许结束这个进程？": "Allow killing this process?",
 "允许 AI 输入文字？": "Allow AI to type text?",
 "允许创建目录？": "Allow creating folders?",
 "允许以管理员权限执行？": "Allow running with admin privileges?",
 "允许 AI 执行 %s？": "Allow AI to run %s?",
 "用户拒绝了这个操作": "The user denied this operation",
 "执行失败：%s": "Execution failed: %s", "（已完成，没有输出）": "(done, no output)",
 "已阻止：用户关闭了自动鼠标权限": "Blocked: mouse control permission is off",
 # 本地工具箱
 "本地工具箱": "Local Toolbox", "<b>本地工具箱</b>": "<b>Local Toolbox</b>",
 "所有操作都在这台电脑本地执行": "Everything runs locally on this computer",
 "办公": "Office", "影音": "Media", "图形": "Graphics", "开发": "Dev",
 "系统工具": "System tools", "没有读到已安装的应用": "No installed apps read",
 "共 %d 个应用 · 图标和名称都保留各自开源项目的原样，没有改写":
   "%d apps · icons and names kept as each open-source project ships them",
 "选择文件": "Choose file", "选择文件（可多选）": "Choose files (multiple)",
 "选择文件夹": "Choose folder", "未选择": "Nothing selected",
 "打开密码": "Open password", "口令": "Passphrase", "前缀": "Prefix",
 "宽度px": "Width px", "水印文字": "Watermark text", "Avery 内部资料": "Avery internal",
 "目标格式": "Target format", "间隔秒": "Interval (s)",
 "全部文件": "All files", "已选 %d 个文件": "%d file(s) selected",
 "请先选择": "Select first", "文件夹": "Folder", "请先选择文件": "Select files first",
 "PDF 合并至少需要选择 2 个文件": "PDF merge needs at least 2 files",
 "参数不完整：%s": "Incomplete parameters: %s", "执行中…": "Running…",
 "✔ 完成（%.1fs）\n": "✔ Done (%.1f s)\n", "✘ 失败 rc=%s（%.1fs）\n": "✘ Failed rc=%s (%.1f s)\n",
 "办公与文档": "Office & documents",
 "合同、报告、表格、演示——企业日常最高频的一类操作":
   "Contracts, reports, spreadsheets, slides — the most frequent daily office tasks",
 "文档转 PDF": "Documents to PDF",
 "Word / Excel / PPT / ODT 一次性转成 PDF，原目录输出":
   "Convert Word / Excel / PPT / ODT to PDF in one go, output beside the originals",
 "PDF 合并": "Merge PDFs", "选多个 PDF，按选择顺序合成一个文件":
   "Pick several PDFs; merged into one in selection order",
 "PDF 加密": "Encrypt PDF",
 "给 PDF 加打开密码（AES-256），适合合同、病历、卷宗":
   "Add an open password (AES-256) — for contracts, records, case files",
 "PDF 拆页": "Split PDF pages",
 "每个页面导出为单独 PDF，便于单页归档/送审":
   "Export each page as its own PDF for archiving / review",
 "批量重命名": "Batch rename",
 "按“前缀-序号”重排目录内文件，避免人工一个个改":
   "Rename files as prefix-number; no manual one-by-one edits",
 "教育课堂": "Education",
 "备课、上课、录课、布置作业需要的轻量工具":
   "Lightweight tools for lesson prep, teaching, recording and homework",
 "全屏截图": "Full screenshot",
 "立即截取整屏，存到图片目录，方便做课件":
   "Capture the whole screen now into Pictures — handy for courseware",
 "录制屏幕": "Record screen",
 "录 30 秒整屏视频（MP4），讲题、演示、答疑都能用":
   "Record 30 s of the screen (MP4) for explanations, demos, Q&A",
 "生成讲义模板": "Handout template",
 "一键生成带标题、要点、作业栏的 Markdown 讲义":
   "One click: a Markdown handout with title, key points and homework sections",
 "设计创意": "Design",
 "做图前后的批量处理，省掉几百次手工点击":
   "Batch processing around image work — saves hundreds of manual clicks",
 "图片批量转格式": "Batch image convert",
 "整个目录统一转 PNG / JPG / WEBP": "Convert a whole folder to PNG / JPG / WEBP",
 "批量缩放": "Batch resize",
 "按宽度等比缩放（做网页图、电商主图常用）":
   "Scale proportionally by width (web images, store listings)",
 "批量加水印": "Batch watermark",
 "右下角加文字水印，内部资料、样品图防外流":
   "Text watermark bottom-right; protects internal / sample images",
 "安装字体": "Install fonts",
 "把 .ttf/.otf 装进系统字体目录，设计/排版立即可用":
   "Install .ttf/.otf into the font folder; usable immediately",
 "开发工程": "Development",
 "写代码、拉仓库、查端口，环境一把配好":
   "Code, repos, ports — set up the environment in one place",
 "生成 SSH 密钥": "Generate SSH key",
 "ed25519 密钥对，用于 Git 平台与服务器登录":
   "ed25519 key pair for Git platforms and server login",
 "目录纳入 Git": "Git init folder",
 "初始化仓库并做第一次提交（本地，不联网）":
   "Initialize a repo and make the first commit (local, offline)",
 "端口占用": "Port usage",
 "列出本机监听端口与对应进程，排查“端口被占”":
   "List listening ports and owning processes — debug “port in use”",
 "生成项目骨架": "Project scaffold",
 "建目录 + README + 入口文件，开工不用从空文件夹开始":
   "Folder + README + entry file — start working, not from an empty folder",
 "影音媒体": "Audio & video",
 "转码、提取、抽帧，自媒体和会议记录都用得上":
   "Transcode, extract, frame-grab — for creators and meeting notes",
 "视频转 MP4": "Video to MP4",
 "统一成 H.264 + AAC 的 MP4，兼容性最好":
   "Normalize to H.264 + AAC MP4 — best compatibility",
 "提取音频": "Extract audio",
 "从视频里抽出 MP3，做播客、听写、会议纪要":
   "Pull MP3 from video for podcasts, dictation, minutes",
 "视频抽帧": "Video frames",
 "每 N 秒存一张图，做封面、课件、字幕校对":
   "Save one frame every N seconds — covers, courseware, subtitle checks",
 "压缩到 720p": "Compress to 720p",
 "体积大降、清晰度够用，适合发群、上传平台":
   "Much smaller, still clear — good for chats and uploads",
 "公共事务": "Public affairs",
 "政务、法务、医疗这类“要留痕、要归档”的场景":
   "Government, legal, medical — scenarios that need traces and archives",
 "文档归档整理": "Archive documents",
 "按文件类型自动分目录，并生成 manifest 索引表":
   "Auto-sort by file type and build a manifest index",
 "文件指纹清单": "File fingerprint list",
 "对目录内每个文件算 SHA256，做证据固化与防篡改":
   "SHA256 every file — evidence fixing and tamper detection",
 "文件清单报表": "File inventory report",
 "输出名称/大小/时间的 CSV，交给同事或上级查阅":
   "CSV of name / size / time for colleagues or managers",
 "制造硬件": "Manufacturing",
 "车间、产线、维修台：看设备、看串口、看温度、打测试页":
   "Workshop, line, repair bench: devices, serial ports, temperatures, test page",
 "外设清单": "Peripheral list",
 "USB 与 PCI 设备一览，判断设备有没有被系统认到":
   "USB & PCI overview — check whether the system sees the device",
 "串口设备": "Serial devices",
 "列出 /dev/ttyUSB*、ttyACM*，烧录、调试、接仪表都用它":
   "List /dev/ttyUSB*, ttyACM* — flashing, debugging, instruments",
 "摄像头检查": "Camera check",
 "列出摄像头与支持的分辨率，远程巡检、视频会议前先看":
   "List cameras and supported resolutions — before remote inspection / calls",
 "打印测试页": "Print test page",
 "打印机联调：发一页带主机名与时间的测试页":
   "Printer commissioning: a test page with hostname and time",
 "温度与风扇": "Temperature & fans",
 "读主板与 CPU 温度传感器，判断散热是否正常":
   "Read board / CPU sensors — check cooling health",
 "财务数据": "Finance",
 "台账、报表、对账：小工具替代手工 Excel 操作":
   "Ledgers, reports, reconciliation — small tools instead of manual Excel",
 "CSV 汇总统计": "CSV summary stats",
 "每列的求和、均值、最大值、空值数，对账第一步":
   "Sum / mean / max / blanks per column — first step of reconciliation",
 "表格转 CSV": "Spreadsheet to CSV",
 "Excel / ODS 转 CSV，便于脚本批处理与入库":
   "Excel / ODS to CSV for scripting and import",
 "CSV 去重排序": "CSV dedupe & sort",
 "去掉重复行并排序，导出干净数据": "Drop duplicate rows and sort — clean data out",
 "安全隐私": "Security & privacy",
 "加密、脱敏、防火墙：把“别外泄”落到操作上":
   "Encryption, redaction, firewall — turning “don't leak” into actions",
 "文件加密": "Encrypt file",
 "对称加密（口令），发给别人前先加一层":
   "Symmetric encryption (passphrase) — add a layer before sharing",
 "文件解密": "Decrypt file", "用口令解开 .gpg 文件": "Unlock a .gpg file with the passphrase",
 "去除图片元数据": "Strip image metadata",
 "清掉 GPS、机身、时间等 EXIF，发图前脱敏":
   "Remove GPS / device / time EXIF — redact before posting",
 "防火墙状态": "Firewall status",
 "看入站规则是放行还是拒绝，公网机器必查":
   "Check whether inbound is allowed or denied — a must on public machines",
 "系统维护": "Maintenance",
 "体检、清理、备份、更新——主力机长期稳定的底盘":
   "Health check, cleanup, backup, update — the base of a stable daily driver",
 "系统体检": "System health check",
 "CPU/内存/磁盘/负载/温度/更新数，一屏看完":
   "CPU / memory / disk / load / temperature / updates on one screen",
 "清理缓存": "Clean caches",
 "清 APT 缓存、缩略图缓存、回收站，安全不删文档":
   "APT cache, thumbnail cache, trash — documents are never deleted",
 "备份我的资料": "Back up my files",
 "打包桌面/文档/图片/视频到家目录，出 tar.gz":
   "Pack Desktop / Documents / Pictures / Videos into a tar.gz in home",
 "磁盘健康": "Disk health",
 "读 SMART 自检结果，提前发现硬盘要坏":
   "Read SMART self-test results — catch a failing disk early",
 "检查更新": "Check updates",
 "列出可升级的包数量（真正升级请到设置→系统）":
   "Count upgradable packages (to upgrade: Settings → System)",
 "Avery 自带工具": "Avery built-in tools",
 "系统自研的一整套工具：白板、应用工坊、权限中心、加速、清理、壁纸、输入法、卸载、补丁":
   "Our own toolset: whiteboard, App Forge, permissions, boost, cleanup, wallpaper, IME, uninstall, patches",
 "多页画布 · 画笔/荧光笔/橡皮 · 导出 PNG 与 PDF · F11 全屏":
   "Multi-page canvas · pen/highlighter/eraser · PNG & PDF export · F11 fullscreen",
 "说一句话，让 Avery AI 给你生成一个专属小程序，自动做成应用图标":
   "One sentence and Avery AI builds you a mini-app with its own icon",
 "查看 / 撤销每个软件对摄像头、麦克风、文件、网络的授权":
   "View / revoke each app's camera, mic, file and network grants",
 "三档性能模式，一键提速并释放内存":
   "Three performance modes; one click to speed up and free memory",
 "包缓存 / 缓存 / 日志 / 回收站 / 内存，只清可再生成的临时数据（不可还原）":
   "Package cache / caches / logs / trash / memory — only regenerable temp data (not recoverable)",
 "桌面壁纸与锁屏壁纸分别设置，支持任意本地图片":
   "Desktop and lock-screen wallpapers set separately; any local image",
 "输入法设置": "Input method settings",
 "候选词数量、模糊音、云拼音、行业词库导入":
   "Candidate count, fuzzy pinyin, cloud pinyin, industry dictionaries",
 "只列出自己装的软件，系统组件自动过滤，卸载前二次确认":
   "Only your own apps; system components filtered; double confirmation",
 "补丁升级": "Patch upgrade",
 "查看已装补丁与可用补丁，不需要重装系统":
   "See installed and available patches — no reinstall needed",
 "Super 组合键一览，随时可以打印或截图保存":
   "All Super shortcuts — print or screenshot anytime",
 "开源软件": "Open-source apps",
 "已安装的开源软件按用途分组，点图标直接启动（图标与名称保留原作者版本）":
   "Installed open-source apps grouped by purpose; click to launch (original icons & names)",
# —— 7.3.5 补齐：整串拼接文案与导航词复用（settings 全覆盖）——
"讲义标题": "Handout title",
"邮箱或备注": "Email or note",
"项目名": "Project name",
"请先选择文件夹": "Please select a folder first",
"执行超时（%ss）": "Timed out (%ss)",
"项目名不合法：只允许中文、字母、数字、下划线、点和短横线": "Invalid project name: only Chinese characters, letters, digits, underscore, dot and hyphen are allowed",
"字体": "Fonts",
"表格": "Spreadsheets",
"（%d）": " (%d)",
"**还没配置接口。** 点右上角 ⚙ → AI 助手，填上 Base URL、API Key 和模型名即可。\n支持任何 OpenAI 兼容服务（官方、DeepSeek、通义、Kimi、本地 vLLM / Ollama 都能用）。": "**No endpoint configured yet.** Click ⚙ (top right) → AI Assistant and fill in Base URL, API Key and model name.\nAny OpenAI-compatible service works (official, DeepSeek, Tongyi, Kimi, local vLLM / Ollama).",
"新对话开始。想让我做什么？\n比如：「把窗口都整理一下」「看看磁盘还剩多少」「打开设置里的蓝牙」「帮我在火狐搜今天的新闻」。": "New chat. What shall I do?\nE.g. “tidy up the windows”, “how much disk is left”, “open Bluetooth in Settings”, “search today's news in Firefox”.",
"**请求失败**：%s\n\n排查顺序：\n1. 设置里 Base URL 是否以 `/v1` 结尾\n2. API Key 是否有效、额度是否够\n3. 模型名是否存在于该服务\n4. 本机能否联网（可让我执行 `net_info` 看网络）": "**Request failed**: %s\n\nTroubleshooting order:\n1. Does the Base URL in Settings end with `/v1`?\n2. Is the API Key valid and does it have quota?\n3. Does the model name exist on that service?\n4. Is this machine online? (ask me to run `net_info`)",
"视频": "Videos",
"；": "; ",
"设备和驱动器": "Devices & drives",
"%s · %s %s": "%s · %s %s",
"%s %s%% %s": "%s %s%% %s",
"白板导出-%s": "whiteboard-export-%s",
"将把系统镜像写入你选择的磁盘。\n⚠️ 该磁盘上的**所有数据会被清空**，且不可恢复。\n如果是双系统机器，请确认选中的是空盘或你有备份的盘。": "The system image will be written to the disk you choose.\n⚠️ ALL data on that disk will be erased, irrecoverably.\nOn dual-boot machines, make sure you picked an empty disk or one you have backed up.",
"只做了入口检测。要做需要 Miracast/Chromecast 接收端与网络发现，已在待办里，暂不承诺可用。": "Only entry detection exists. Real support needs a Miracast/Chromecast receiver and discovery; it is on the roadmap, not promised yet.",
"SSID: %s": "SSID: %s",
"%s  %s%%  %s": "%s  %s%%  %s",
"%s · %s": "%s · %s",
"%s %s%%": "%s %s%%",
"❌ HTTP %s %s\n%s": "❌ HTTP %s %s\n%s",
"、": ", ",
"NTP：": "NTP: ",
"这里显示已接入 Avery 授权组件的调用记录与自愿授权状态。它不是第三方应用强制沙箱；普通 Linux 软件仍由系统用户权限和 AppArmor 等机制约束。": "Shows call records and voluntary grants for apps integrated with Avery authorization. This is not a forced sandbox; regular Linux apps are still confined by user permissions and AppArmor.",
"如需代理，可在「AI 助手」里给接口单独配置请求头，或在 ~/.xprofile 里写 export HTTPS_PROXY=…": "For a proxy, configure per-endpoint headers in AI Assistant, or add export HTTPS_PROXY=… to ~/.xprofile.",
"AI 能调用的底层能力：系统信息、设备清单、工作区切换、窗口控制（聚焦/最小化/关闭）、打开应用、文件整理、命令执行（带确认）。": "Low-level capabilities available to AI: system info, device list, workspace switching, window control (focus/minimize/close), launching apps, file tidying, command execution (with confirmation).",
"AI 执行的每条命令、每次文件操作都写入 ~/.local/share/avery/audit.log，可在任务管理器里查看。": "Every AI command and file operation is logged to ~/.local/share/avery/audit.log, viewable in Task Manager.",
"第三方开源软件（Blender、GIMP、Firefox 等）保留它们自己的图标；只有 Avery 系统自带组件用自绘图标。": "Third-party open-source apps (Blender, GIMP, Firefox, …) keep their own icons; only built-in Avery components use our own icons.",
"任何 USB 设备（U 盘、移动硬盘、打印机、摄像头、串口线、采集卡、手机、网卡、蓝牙适配器）插上就会出现在这里，不用重启。": "Any USB device (flash drive, portable disk, printer, camera, serial cable, capture card, phone, NIC, Bluetooth dongle) appears here when plugged in — no reboot needed.",
"用一句话描述需求，Avery AI 直接生成一个可运行的专属小程序，自动生成中文应用图标；没配 AI 也可以用内置模板。": "Describe what you need in one sentence; Avery AI generates a runnable mini-app, with an app icon; built-in templates work without AI.",
"这些策略由 xfce4-power-manager 与 light-locker 执行；在虚拟机里关闭屏幕不影响宿主机。": "These policies are enforced by xfce4-power-manager and light-locker; turning off the screen in a VM does not affect the host.",
"手机 / 平板与这台电脑互通：用开源 KDE Connect 做通知同步与文件互传，另附一个零依赖的局域网文件共享。": "Phone / tablet integration: notification sync and file transfer via open-source KDE Connect, plus a zero-dependency LAN file share.",
"同一局域网的手机/电脑用浏览器打开上面显示的地址即可下载文件；只在本机网段可见，防火墙默认拦截外网。": "Devices on the same LAN can open the address above in a browser to download files; visible only on the local subnet; the firewall blocks external access.",
"胶囊右侧固定有一个 Avery AI 入口；未配置 Key 时它是灰的，点一下会跳到 AI 设置。": "The capsule always has an Avery AI entry on the right; it is greyed out until a key is set — clicking it opens AI settings.",
"AI 会自己拆步骤：查硬件 → 开应用 → 点界面 → 汇总结果，最多连续执行这么多轮，防止绕圈。": "AI breaks tasks into steps: inspect hardware → open apps → click UI → summarize; this caps consecutive rounds to prevent loops.",
"会话锁由 light-locker 执行并走 PAM 校验；它挡得住 X 会话，不是自绘图片。": "Session locking is done by light-locker with PAM; it really locks the X session — not a drawn picture.",
"选择界面与系统区域语言。切换后新打开的窗口立即生效；胶囊与已打开的程序在重新登录后完全生效。": "Choose the interface and system locale language. New windows switch immediately; the capsule and already-open apps fully switch after re-login.",
"分辨率与缩放作用于整机；亮度用 xrandr 软件调光，不支持的显卡上滑块无效属正常。": "Resolution and scaling apply system-wide; brightness uses xrandr software dimming — the slider has no effect on unsupported GPUs.",
"本机是 %s，没有电池供电，所以电量、省电模式这类项目不存在——这里不放灰色无效开关。": "This is a %s without battery power, so charge / power-saving items do not exist — no greyed-out fake switches here.",
"桌面图标由自研桌面层绘制，改动立即生效；关掉只是不显示，不会删除任何文件。": "Desktop icons are drawn by our desktop layer; changes apply immediately; turning them off only hides them — no files are deleted.",
"会清理：APT 缓存、systemd 日志（保留 32MB）、/tmp 中未被进程占用的临时文件（Avery 自己的文件、X11/ICE socket 除外）。不会动你的文档、回收站和已装软件。": "Cleans: APT cache, systemd journal (keeps 32 MB), unused temp files in /tmp (Avery's own files and X11/ICE sockets are kept). Your documents, trash and installed apps are never touched.",
"开源许可：桌面环境与系统组件使用开源软件（GPL 等自由软件许可）；Avery 自有组件（胶囊任务栏、本地工具箱、设置中心、AI 助手、系统图标）为自研原创实现。第三方程序保留各自图标与许可，未做改写。": "Licensing: the desktop environment and system components use open-source software (GPL etc.); Avery's own components (capsule dock, local toolbox, settings center, AI assistant, system icons) are original implementations. Third-party apps keep their icons and licenses.",
"连接": "Connect",
"蓝牙": "Bluetooth",
"网络": "Network",
"系统": "System",
"用户": "Users",
"存储": "Storage",
"触控板": "Touchpad",
"辅助功能": "Accessibility",
"隐私和安全": "Privacy & security",
"显示和亮度": "Display & brightness",
"电源和电池": "Power & battery",
"AI 助手": "AI Assistant",
"工具与优化": "Tools & optimization",
"多设备协同": "Multi-device",
"健康使用设备": "Digital wellbeing",
"桌面和个性化": "Desktop & personalization",
"通知和状态栏": "Notifications & status bar",
"生物识别和密码": "Biometrics & password",
"Avery 通知": "Avery notification",
"这是一条测试通知：收到说明通知服务正常。": "This is a test notification — receiving it means the notification service works.",
}

def tr(s):
    """界面文案翻译：中文为源语言，英文环境查 ZH2EN；未收录的原样返回。"""
    if ui_lang() == "en":
        return ZH2EN.get(s, s)
    return s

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
