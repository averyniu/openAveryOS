# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
"""openAveryOS 本地 AI 网关（OpenAI 兼容）。

作用：
1. 任何 OpenAI 兼容客户端（workbuddy、Cherry Studio、Chatbox、Continue、Cline、
   LangChain、openai-python SDK…）只要把 base_url 指向
       http://127.0.0.1:8765/v1
   api_key 填 `avery-local-api --show-token` 显示的本机令牌。
   默认不允许浏览器跨域访问，避免网页盗用本机模型额度。
2. 提供 /v1/usage 统计：累计请求数、token 数、按模型分组 —— 这就是"额度"的口径。
3. 后端支持三选一（读 ~/.config/avery/ai.json，与 AveryAI 共用配置）：
   - ollama     本地大模型（默认 http://127.0.0.1:11434/v1）
   - ark        火山方舟（豆包）
   - openai     任意 OpenAI 兼容端点

启动：avery-local-api（默认 127.0.0.1:8765，仅本机可访问，不对外网开放）
"""
import json
import os
import threading
import time
import urllib.error
import urllib.request
import hmac
import secrets
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOME = os.path.expanduser("~")
CFG = os.path.join(HOME, ".config", "avery", "ai.json")
TOKEN_FILE = os.path.join(HOME, ".config", "avery", "local-api-token")
USAGE = "/var/lib/avery/usage.json"
USAGE_FALLBACK = os.path.join(HOME, ".cache", "averyai-usage.json")
PORT = int(os.environ.get("AVERY_API_PORT", "8765"))

BACKENDS = {
    "ollama": {"base": "http://127.0.0.1:11434/v1", "model": "qwen2.5:3b", "key": "ollama"},
    "ark": {"base": "https://ark.cn-beijing.volces.com/api/v3", "model": "doubao-seed-1-6", "key": ""},
    "openai": {"base": "https://api.openai.com/v1", "model": "gpt-4o-mini", "key": ""},
}

_lock = threading.Lock()


def local_token():
    """本机客户端令牌。文件仅本人可读；第三方客户端填它，不能再用任意 Key。"""
    os.makedirs(os.path.dirname(TOKEN_FILE), exist_ok=True)
    try:
        token = open(TOKEN_FILE, encoding="utf-8").read().strip()
        if token:
            os.chmod(TOKEN_FILE, 0o600)
            return token
    except FileNotFoundError:
        pass
    except Exception:
        pass  # 权限/编码问题：不中断服务，重发一枚新令牌
    token = secrets.token_urlsafe(32)
    # 旧版用 O_EXCL 新建：文件存在但内容为空/损坏时会 FileExistsError 直接崩掉
    # 整个网关。这里改为原子覆写：令牌文件本来就只有本进程在维护。
    tmp = TOKEN_FILE + ".%d.tmp" % os.getpid()
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(token + "\n")
    os.replace(tmp, TOKEN_FILE)
    os.chmod(TOKEN_FILE, 0o600)
    return token


def cors_origin():
    """默认完全不放 CORS；确需浏览器客户端时由用户显式指定一个 Origin。"""
    return os.environ.get("AVERY_API_CORS_ORIGIN", "").strip()


def load_cfg():
    """读 AveryAI 的配置，兼容多种写法。"""
    try:
        with open(CFG, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception:
        cfg = {}
    provider = (cfg.get("provider") or cfg.get("engine") or cfg.get("preset") or "ollama").lower()
    if "ollama" in provider or "local" in provider:
        provider = "ollama"
    elif "ark" in provider or "doubao" in provider or "volc" in provider:
        provider = "ark"
    else:
        provider = "openai"
    b = dict(BACKENDS[provider])
    b["provider"] = provider
    b["base"] = cfg.get("base_url") or cfg.get("baseUrl") or cfg.get("base") or b["base"]
    b["model"] = cfg.get("model") or b["model"]
    b["key"] = cfg.get("api_key") or cfg.get("apiKey") or cfg.get("key") or b["key"]
    return b


def usage_path():
    d = os.path.dirname(USAGE)
    if os.access(d, os.W_OK) or os.path.isdir(d) and os.access(d, os.W_OK):
        return USAGE
    return USAGE_FALLBACK


_NUM_KEYS = ("requests", "prompt_tokens", "completion_tokens", "total_tokens")


def load_usage():
    p = usage_path()
    u = {"requests": 0, "prompt_tokens": 0, "completion_tokens": 0,
         "total_tokens": 0, "by_model": {}, "since": int(time.time())}
    try:
        with open(p, "r", encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        return u
    # 计数被手工编辑/写坏成非数字时不能让 add_usage 抛 TypeError（会被吞掉，
    # 但那一笔用量就丢了）；统一归一化成 int。
    for k in _NUM_KEYS:
        try:
            u[k] = int(float(d.get(k, 0)))
        except (TypeError, ValueError):
            u[k] = 0
    if isinstance(d.get("by_model"), dict):
        for m, v in d["by_model"].items():
            if isinstance(v, dict):
                u["by_model"][str(m)] = {
                    "requests": _to_int(v.get("requests")),
                    "total_tokens": _to_int(v.get("total_tokens"))}
    if isinstance(d.get("since"), (int, float)):
        u["since"] = int(d["since"])
    return u


def _to_int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return 0


def save_usage(u):
    p = usage_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    try:
        # 原子覆写（与令牌文件同策略）：ThreadingHTTPServer 下请求线程并发计数，
        # 直接 open(p,"w") 断电/崩溃会留下写坏的一半 JSON，下次启动用量清零。
        tmp = p + ".%d.tmp" % os.getpid()
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(u, f, ensure_ascii=False, indent=1)
        os.replace(tmp, p)
    except Exception:
        pass


def add_usage(model, pt, ct):
    with _lock:
        u = load_usage()
        u["requests"] += 1
        u["prompt_tokens"] += pt
        u["completion_tokens"] += ct
        u["total_tokens"] += pt + ct
        m = u.setdefault("by_model", {}).setdefault(
            model, {"requests": 0, "total_tokens": 0})
        m["requests"] += 1
        m["total_tokens"] += pt + ct
        save_usage(u)
        return u


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "openAveryOS-AI/7"

    def log_message(self, fmt, *args):
        pass

    # ---- 工具 ----
    def _cors(self):
        origin = cors_origin()
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Headers", "authorization, content-type, x-api-key")
            self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")

    def _authorized(self):
        auth = self.headers.get("Authorization", "")
        supplied = auth[7:].strip() if auth.startswith("Bearer ") else self.headers.get("X-API-Key", "")
        return bool(supplied) and hmac.compare_digest(supplied, local_token())

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    # ---- 路由 ----
    def do_GET(self):
        path = self.path.split("?")[0].rstrip("/")
        b = load_cfg()
        if path in ("", "/v1", "/health"):
            return self._json({"ok": True, "os": "openAveryOS 7",
                               "provider": b["provider"], "model": b["model"]})
        if path in ("/v1/models", "/v1/usage"):
            if not self._authorized():
                return self._json({"error": {"message": "需要本机 API Key；运行 avery-local-api --show-token 获取"}}, 401)
        if path == "/v1/models":
            return self._json({"object": "list", "data": [
                {"id": b["model"], "object": "model", "owned_by": "openAveryOS"}]})
        if path == "/v1/usage":
            u = load_usage()
            u["provider"] = b["provider"]
            u["model"] = b["model"]
            return self._json(u)
        return self._json({"error": {"message": "not found"}}, 404)

    def do_POST(self):
        path = self.path.split("?")[0].rstrip("/")
        if path not in ("/v1/chat/completions",):
            return self._json({"error": {"message": "not found"}}, 404)
        if not self._authorized():
            return self._json({"error": {"message": "需要本机 API Key；运行 avery-local-api --show-token 获取"}}, 401)
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self._json({"error": {"message": "bad Content-Length"}}, 400)
        if n < 0 or n > 10 * 1024 * 1024:
            return self._json({"error": {"message": "request too large"}}, 413)
        raw = self.rfile.read(n) if n else b"{}"
        try:
            payload = json.loads(raw or b"{}")
        except Exception:
            return self._json({"error": {"message": "bad json"}}, 400)

        b = load_cfg()
        payload["model"] = payload.get("model") or b["model"]
        if b["provider"] == "ark" and b["model"]:
            payload["model"] = b["model"]      # 方舟需要 endpoint id
        url = b["base"].rstrip("/") + "/chat/completions"
        hdr = {"Content-Type": "application/json"}
        if b["key"]:
            hdr["Authorization"] = "Bearer " + b["key"]
        req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=hdr)

        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                data = r.read()
        except urllib.error.HTTPError as e:
            return self._json({"error": {"message": "backend %s: %s"
                                         % (e.code, e.read()[:400].decode(errors="ignore"))}},
                              502)
        except Exception as e:
            return self._json({"error": {"message": "backend unreachable: %s" % e}}, 502)

        # 统计额度
        try:
            obj = json.loads(data)
            u = obj.get("usage") or {}
            add_usage(payload["model"], int(u.get("prompt_tokens") or 0),
                      int(u.get("completion_tokens") or 0))
        except Exception:
            pass

        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self._cors()
        self.end_headers()
        self.wfile.write(data)


def main():
    if "--show-token" in sys.argv:
        print(local_token())
        return
    local_token()  # 服务启动前生成，避免并发首次请求抢建文件。
    b = load_cfg()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    print("openAveryOS AI 网关：http://127.0.0.1:%d/v1  provider=%s model=%s"
          % (PORT, b["provider"], b["model"]), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
