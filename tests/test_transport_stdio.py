#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""stdio 传输测试：真实子进程 + 内存管道。不联网。

python tests/test_transport_stdio.py
"""
import io
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from amplicon_mcp import transport as T  # noqa: E402


def lines(*objs):
    return "".join(json.dumps(o, ensure_ascii=False) + "\n" for o in objs)


class StdioInProcessTest(unittest.TestCase):
    def test_handshake_and_tools(self):
        fin = io.StringIO(lines(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                        "clientInfo": {"name": "t", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        ))
        fout, ferr = io.StringIO(), io.StringIO()
        rc = T.serve_stdio(fin, fout, ferr)
        self.assertEqual(rc, 0)
        out = [json.loads(l) for l in fout.getvalue().splitlines() if l.strip()]
        self.assertEqual(len(out), 2)          # 通知不产生响应
        self.assertEqual(out[0]["id"], 1)
        self.assertIn("serverInfo", out[0]["result"])
        self.assertEqual(out[1]["id"], 2)
        self.assertTrue(out[1]["result"]["tools"])

    def test_blank_lines_ignored(self):
        fin = io.StringIO("\n\n" + lines({"jsonrpc": "2.0", "id": 1,
                                          "method": "ping"}) + "\n")
        fout, ferr = io.StringIO(), io.StringIO()
        T.serve_stdio(fin, fout, ferr)
        out = [json.loads(l) for l in fout.getvalue().splitlines() if l.strip()]
        self.assertEqual(len(out), 1)

    def test_parse_error_reported(self):
        fin = io.StringIO("{not json\n")
        fout, ferr = io.StringIO(), io.StringIO()
        T.serve_stdio(fin, fout, ferr)
        out = json.loads(fout.getvalue().strip())
        self.assertEqual(out["error"]["code"], -32700)


class StdioSubprocessTest(unittest.TestCase):
    """真实子进程：验证 console 入口与 python -m 两种拉起方式。"""

    def _probe(self, cmd):
        msg = lines(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                        "clientInfo": {"name": "probe", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        )
        p = subprocess.run(cmd, input=msg, capture_output=True, text=True,
                           encoding="utf-8", cwd=ROOT, timeout=60, shell=False)
        self.assertEqual(p.returncode, 0, p.stderr[-500:])
        out = [json.loads(l) for l in p.stdout.splitlines() if l.strip()]
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0]["result"]["serverInfo"]["name"],
                         "amplicon-variant-mcp")
        names = {t["name"] for t in out[1]["result"]["tools"]}
        self.assertIn("plan_focus", names)
        self.assertIn("run_focus_report", names)
        self.assertIn("get_report_summary", names)

    def test_python_m_module(self):
        self._probe([sys.executable, "-m", "amplicon_mcp", "serve"])

    def test_python_m_no_subcommand(self):
        self._probe([sys.executable, "-m", "amplicon_mcp"])

    def test_cli_entry_via_cli_module(self):
        self._probe([sys.executable, "-c",
                     "from amplicon_mcp.cli import main; raise SystemExit(main(['serve']))"])


class HttpGuardTest(unittest.TestCase):
    """只测启动前的拒绝逻辑，不真正监听端口。"""

    def test_reject_public_host(self):
        err = io.StringIO()
        rc = T.serve_http(host="0.0.0.0", port=8799, token="x", stderr=err)
        self.assertEqual(rc, 2)
        self.assertIn("loopback", err.getvalue())

    def test_reject_missing_token(self):
        err = io.StringIO()
        rc = T.serve_http(host="127.0.0.1", port=8799, token="", stderr=err)
        self.assertEqual(rc, 2)
        self.assertIn("AMPLICON_MCP_TOKEN", err.getvalue())

    def test_token_compare(self):
        tok = "abc123"
        self.assertTrue(T._token_ok({"X-Amplicon-Key": tok}, tok))
        self.assertTrue(T._token_ok({"Authorization": "Bearer " + tok}, tok))
        self.assertFalse(T._token_ok({"X-Amplicon-Key": "abc124"}, tok))
        self.assertFalse(T._token_ok({"X-Amplicon-Key": "abc12"}, tok))
        self.assertFalse(T._token_ok({}, tok))
        self.assertFalse(T._token_ok({"X-Amplicon-Key": tok}, ""))


if __name__ == "__main__":
    unittest.main(verbosity=2)