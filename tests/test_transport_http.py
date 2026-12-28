#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""HTTP 网关回归：真实 loopback 服务器（随机端口）+ urllib 客户端。

只绑定 127.0.0.1，测试后关闭服务器。合成夹具，无真实数据。

python tests/test_transport_http.py
"""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from amplicon_mcp import safety, transport as T  # noqa: E402

TOKEN = "synthetic-test-token"


def rpc(base, method, params=None, rid=1, token=TOKEN, header="X-Amplicon-Key"):
    headers = {"Content-Type": "application/json"}
    if token is not None:
        if header == "bearer":
            headers["Authorization"] = "Bearer " + token
        else:
            headers["X-Amplicon-Key"] = token
    body = json.dumps({"jsonrpc": "2.0", "id": rid, "method": method,
                       "params": params or {}}).encode()
    r = urllib.request.Request(base + "/mcp", data=body, headers=headers)
    try:
        with urllib.request.urlopen(r, timeout=120) as f:
            raw = f.read()
            return f.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read()
        return e.code, (json.loads(raw) if raw else {})


def call_tool(base, name, args, rid=1, token=TOKEN, header="X-Amplicon-Key"):
    s, resp = rpc(base, "tools/call", {"name": name, "arguments": args},
                  rid, token, header)
    assert s == 200, (s, resp)
    return resp["result"]


class HttpGatewayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx_root = tempfile.mkdtemp(prefix="http_fx_")
        import make_fixture
        cls.fx = make_fixture.build(cls.fx_root)
        cls._old_env = {k: os.environ.get(k)
                        for k in (safety.ENV_ROOTS, safety.ENV_SCRIPTS, safety.ENV_TOKEN)}
        os.environ[safety.ENV_ROOTS] = cls.fx_root
        os.environ[safety.ENV_TOKEN] = TOKEN
        # scripts 目录未配置时，分析用例 skip（与 test_protocol 同策略）
        from http.server import ThreadingHTTPServer
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), T.make_handler(TOKEN))
        cls.base = "http://127.0.0.1:%d" % cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        for k, v in cls._old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        import shutil
        shutil.rmtree(cls.fx_root, ignore_errors=True)

    # ---- 鉴权与路由 ----

    def test_health(self):
        with urllib.request.urlopen(self.base + "/health", timeout=10) as f:
            d = json.load(f)
        self.assertTrue(d["ok"])

    def test_missing_token_401(self):
        s, _ = rpc(self.base, "ping", token=None)
        self.assertEqual(s, 401)

    def test_wrong_token_401(self):
        s, _ = rpc(self.base, "ping", token="wrong-token-xx")
        self.assertEqual(s, 401)

    def test_key_and_bearer_channels(self):
        for header in ("X-Amplicon-Key", "bearer"):
            s, resp = rpc(self.base, "ping", header=header)
            self.assertEqual(s, 200)
            self.assertEqual(resp["id"], 1)

    def test_get_mcp_405_and_404(self):
        for path, code in (("/mcp", 405), ("/nope", 404)):
            r = urllib.request.Request(self.base + path,
                                       headers={"X-Amplicon-Key": TOKEN})
            try:
                urllib.request.urlopen(r, timeout=10)
                self.fail("应当 %d" % code)
            except urllib.error.HTTPError as e:
                self.assertEqual(e.code, code)

    def test_empty_body_400(self):
        r = urllib.request.Request(self.base + "/mcp", data=b"",
                                   headers={"X-Amplicon-Key": TOKEN})
        try:
            urllib.request.urlopen(r, timeout=10)
            self.fail("应当 400")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 400)

    # ---- 协议 ----

    def test_initialize_and_tools_list(self):
        s, resp = rpc(self.base, "initialize",
                      {"protocolVersion": "2024-11-05", "capabilities": {},
                       "clientInfo": {"name": "http-test", "version": "1"}})
        self.assertEqual(s, 200)
        self.assertIn("serverInfo", resp["result"])
        s, resp = rpc(self.base, "tools/list", rid=2)
        names = [t["name"] for t in resp["result"]["tools"]]
        for need in ("plan_focus", "run_focus_report", "get_report_summary"):
            self.assertIn(need, names)

    def test_escape_rejected_over_http(self):
        res = call_tool(self.base, "get_report_summary",
                        {"outdir": tempfile.gettempdir()})
        # tempdir 本身不在白名单（白名单是 fx_root 子目录树）
        self.assertTrue(res["isError"])

    # ---- 端到端（需要 AMPLICON_SCRIPTS_DIR；plan_focus 也复用核心 cluster_positions） ----

    @unittest.skipUnless(os.environ.get(safety.ENV_SCRIPTS),
                         "未配置 AMPLICON_SCRIPTS_DIR，跳过分析用例")
    def test_plan_focus(self):
        res = call_tool(self.base, "plan_focus",
                        {"result": self.fx["result"], "ref": self.fx["ref"],
                         "pos": "799"})
        self.assertFalse(res["isError"])
        d = json.loads(res["content"][0]["text"])
        self.assertEqual(d["region"]["start"], 778)
        self.assertEqual(d["region"]["end"], 820)

    @unittest.skipUnless(os.environ.get(safety.ENV_SCRIPTS),
                         "未配置 AMPLICON_SCRIPTS_DIR，跳过分析用例")
    def test_run_focus_report_sync(self):
        res = call_tool(self.base, "run_focus_report",
                        {"result": self.fx["result"], "ref": self.fx["ref"],
                         "pos": "799", "wait": True,
                         "outdir": os.path.join(self.fx_root, "result", "focus_http_t")})
        self.assertFalse(res["isError"], res["content"][0]["text"])
        d = json.loads(res["content"][0]["text"])
        self.assertEqual(d["state"], "succeeded", d.get("log_tail", ""))
        self.assertEqual(d["returncode"], 0)
        s = call_tool(self.base, "get_report_summary",
                      {"outdir": os.path.join(self.fx_root, "result", "focus_http_t")}, 2)
        d2 = json.loads(s["content"][0]["text"])
        self.assertGreaterEqual(d2["n_html"], 4)

    @unittest.skipUnless(os.environ.get(safety.ENV_SCRIPTS),
                         "未配置 AMPLICON_SCRIPTS_DIR，跳过分析用例")
    def test_run_focus_report_async_job(self):
        import time
        res = call_tool(self.base, "run_focus_report",
                        {"result": self.fx["result"], "ref": self.fx["ref"],
                         "pos": "799", "wait": False,
                         "outdir": os.path.join(self.fx_root, "result", "focus_async_t")})
        d = json.loads(res["content"][0]["text"])
        jid = d["job_id"]
        for _ in range(120):
            st = call_tool(self.base, "get_job_status", {"job_id": jid}, 2)
            d2 = json.loads(st["content"][0]["text"])
            if d2["state"] != "running":
                break
            time.sleep(0.5)
        self.assertEqual(d2["state"], "succeeded", d2.get("log_tail", ""))


if __name__ == "__main__":
    unittest.main(verbosity=2)