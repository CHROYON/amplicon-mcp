#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""两种传输：stdio 与本地 loopback HTTP。零第三方依赖。

stdio  ：客户端拉起进程，按行读写 JSON-RPC（MCP stdio 约定：一行一条消息）。
http   ：只绑 127.0.0.1 / localhost / ::1；POST /mcp 收 JSON-RPC，
         需 X-Amplicon-Key 或 Authorization: Bearer 校验；GET /health 探活。
         禁止 0.0.0.0 与公网绑定，禁止无 token 启动。
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import protocol, safety

MAX_BODY = 4 * 1024 * 1024        # 单条消息上限 4 MiB
HEALTH_PATH = "/health"
MCP_PATH = "/mcp"


# ---------- stdio ----------

def serve_stdio(stdin=None, stdout=None, stderr=None):
    fin = stdin or sys.stdin
    fout = stdout or sys.stdout
    ferr = stderr or sys.stderr
    print("[amplicon-mcp] stdio 就绪；协议 %s" % protocol.PROTOCOL_VERSION, file=ferr)
    for line in fin:
        line = line.strip()
        if not line:
            continue
        resp = protocol.handle_message(line)
        if resp is None:
            continue
        fout.write(json.dumps(resp, ensure_ascii=False) + "\n")
        fout.flush()
    return 0


# ---------- loopback HTTP ----------

def _token_ok(headers, token):
    got = headers.get("X-Amplicon-Key") or ""
    if not got:
        auth = headers.get("Authorization") or ""
        if auth.lower().startswith("bearer "):
            got = auth[7:].strip()
    if not got or not token:
        return False
    # 定长比较，避免时序侧信道
    if len(got) != len(token):
        return False
    diff = 0
    for a, b in zip(got, token):
        diff |= ord(a) ^ ord(b)
    return diff == 0


def make_handler(token):
    class Handler(BaseHTTPRequestHandler):
        server_version = "amplicon-mcp"
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):       # 静默，避免把请求内容写进日志
            pass

        def _send(self, code, payload, ctype="application/json"):
            body = (json.dumps(payload, ensure_ascii=False).encode("utf-8")
                    if ctype == "application/json" else payload.encode("utf-8"))
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path.split("?")[0] == HEALTH_PATH:
                self._send(200, {"ok": True, "server": protocol.SERVER_NAME,
                                 "protocol": protocol.PROTOCOL_VERSION})
                return
            if self.path.split("?")[0] == MCP_PATH:
                # 未协商 SSE 流；明确告知用 POST，避免客户端误判
                self._send(405, {"error": "use POST for JSON-RPC on /mcp"})
                return
            self._send(404, {"error": "not found"})

        def do_POST(self):
            if self.path.split("?")[0] != MCP_PATH:
                self._send(404, {"error": "not found"})
                return
            if not _token_ok(self.headers, token):
                self._send(401, {"error": "missing or invalid token"})
                return
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                n = 0
            if n <= 0:
                self._send(400, {"error": "empty body"})
                return
            if n > MAX_BODY:
                self._send(413, {"error": "body too large"})
                return
            raw = self.rfile.read(n).decode("utf-8", "replace")
            resp = protocol.handle_message(raw)
            if resp is None:
                self.send_response(202)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self._send(200, resp)

        def do_DELETE(self):
            self._send(405, {"error": "session delete not supported"})

    return Handler


def serve_http(host="127.0.0.1", port=8765, token=None, stderr=None):
    ferr = stderr or sys.stderr
    if not safety.bind_host_ok(host):
        print("[x] 只允许绑定 loopback（127.0.0.1 / localhost / ::1），拒绝 %s" % host,
              file=ferr)
        return 2
    tok = token if token is not None else os.environ.get(safety.ENV_TOKEN, "")
    if not tok or not str(tok).strip():
        print("[x] 未设置 %s，拒绝启动无鉴权的 HTTP 网关" % safety.ENV_TOKEN, file=ferr)
        return 2
    tok = str(tok).strip()
    try:
        roots = safety.parse_roots()
    except safety.SafetyError as exc:
        print("[x] %s" % exc, file=ferr)
        return 2
    if not roots:
        print("[x] 未配置 %s，拒绝启动" % safety.ENV_ROOTS, file=ferr)
        return 2

    httpd = ThreadingHTTPServer((host, port), make_handler(tok))
    print("[amplicon-mcp] HTTP 网关 http://%s:%d%s（仅本机）" % (host, port, MCP_PATH),
          file=ferr)
    print("[amplicon-mcp] 探活 GET %s；鉴权头 X-Amplicon-Key 或 Bearer" % HEALTH_PATH,
          file=ferr)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0