#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MCP 协议层与三件套端到端测试（纯合成夹具，不联网）。

python tests/test_protocol.py

需要 AMPLICON_SCRIPTS_DIR 指向已安装插件的 scripts 目录才会跑分析类用例；
未配置时相关用例自动 skip，协议结构用例仍全部执行。
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from amplicon_mcp import protocol as P, safety as S, runner  # noqa: E402
import make_fixture  # noqa: E402


def rpc(method, params=None, rid=1):
    return P.handle_message(json.dumps(
        {"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}}))


def call(name, args):
    r = rpc("tools/call", {"name": name, "arguments": args})
    return r["result"]


def payload(res):
    return json.loads(res["content"][0]["text"])


class ProtocolShapeTest(unittest.TestCase):
    def test_initialize(self):
        r = rpc("initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                               "clientInfo": {"name": "t", "version": "1"}})
        res = r["result"]
        self.assertEqual(res["protocolVersion"], "2024-11-05")
        self.assertEqual(res["serverInfo"]["name"], P.SERVER_NAME)
        for k in ("tools", "resources", "prompts"):
            self.assertIn(k, res["capabilities"])
        self.assertIn("count", res["instructions"])

    def test_initialized_notification_returns_none(self):
        self.assertIsNone(P.handle_message(json.dumps(
            {"jsonrpc": "2.0", "method": "notifications/initialized"})))

    def test_tools_list_schema(self):
        tools = rpc("tools/list")["result"]["tools"]
        names = {t["name"] for t in tools}
        for need in ("plan_focus", "run_focus_report", "get_report_summary",
                     "get_job_status", "get_capabilities"):
            self.assertIn(need, names)
        for t in tools:
            self.assertEqual(t["inputSchema"]["type"], "object")
            self.assertIn("properties", t["inputSchema"])
            # 口径必须写进 description：部分客户端不桥接 Prompts
            if t["name"] in ("plan_focus", "run_focus_report", "get_report_summary"):
                self.assertIn("depth", t["description"])

    def test_prompts_and_resources(self):
        ps = {p["name"] for p in rpc("prompts/list")["result"]["prompts"]}
        self.assertIn("amplicon_focus_workflow", ps)
        rs = {r["uri"] for r in rpc("resources/list")["result"]["resources"]}
        self.assertIn("amplicon://docs/metrics", rs)
        txt = rpc("resources/read", {"uri": "amplicon://docs/metrics"})
        self.assertIn("count", txt["result"]["contents"][0]["text"])
        pr = rpc("prompts/get", {"name": "amplicon_metric_definition"})
        self.assertIn("0.1%", pr["result"]["messages"][0]["content"]["text"])

    def test_error_codes(self):
        self.assertEqual(rpc("no_such_method")["error"]["code"], -32601)
        self.assertEqual(P.handle_message("{bad json")["error"]["code"], -32700)
        self.assertEqual(rpc("resources/read", {"uri": "amplicon://nope"})
                         ["error"]["code"], -32002)

        # 日志/命令/异常出口脱敏，且子进程不继承网关令牌
        fake = os.path.join(tempfile.gettempdir(), "private_dir", "sample_x.txt")
        secret = "local-test-secret-0123456789"
        old = os.environ.get(S.ENV_TOKEN)
        os.environ[S.ENV_TOKEN] = secret
        try:
            red = S.redact_text("读取 %s 失败，token=%s，联系 a@b.com"
                                % (fake, secret))
            self.assertNotIn(fake, red)
            self.assertNotIn(secret, red)
            self.assertNotIn("a@b.com", red)
            self.assertIn("<SECRET>", red)
            self.assertNotIn(S.ENV_TOKEN, runner._child_env())

            shown = runner._display_cmd(["python.exe", "pipeline.py", fake])
            self.assertNotIn(fake, " ".join(shown))

            with runner._LOCK:
                runner._JOBS["_redact_probe"] = {
                    "job_id": "_redact_probe", "state": "succeeded",
                    "started_at": 0.0, "finished_at": 1.0, "returncode": 0,
                    "log": "opened " + fake, "meta": {},
                    "cmd_display": shown,
                }
            try:
                st = runner.get_job_status("_redact_probe")
                self.assertNotIn(fake, st["log_tail"])
                self.assertNotIn(fake, " ".join(st["cmd_display"]))
            finally:
                with runner._LOCK:
                    runner._JOBS.pop("_redact_probe", None)
        finally:
            if old is None:
                os.environ.pop(S.ENV_TOKEN, None)
            else:
                os.environ[S.ENV_TOKEN] = old

    def test_batch(self):
        out = P.handle_message(json.dumps([
            {"jsonrpc": "2.0", "id": 1, "method": "ping"},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}]))
        self.assertEqual(len(out), 2)

    def test_unknown_tool_is_error_result(self):
        r = call("nope", {})
        self.assertTrue(r["isError"])

    def test_path_escape_rejected_via_tool(self):
        r = call("get_report_summary", {"outdir": tempfile.gettempdir()})
        self.assertTrue(r["isError"])


class EndToEndTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sd = os.environ.get(S.ENV_SCRIPTS, "")
        if not cls.sd or not os.path.isfile(os.path.join(cls.sd, "pipeline.py")):
            raise unittest.SkipTest(
                "未配置 %s，跳过分析类用例" % S.ENV_SCRIPTS)
        cls.root = tempfile.mkdtemp(prefix="amp_e2e_")
        cls.info = make_fixture.build(cls.root)
        cls._old_roots = os.environ.get(S.ENV_ROOTS)
        os.environ[S.ENV_ROOTS] = cls.root

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "root", None):
            shutil.rmtree(cls.root, ignore_errors=True)
        if getattr(cls, "_old_roots", None) is None:
            os.environ.pop(S.ENV_ROOTS, None)
        else:
            os.environ[S.ENV_ROOTS] = cls._old_roots

    def test_full_chain_single_pos(self):
        res, ref = self.info["result"], self.info["ref"]
        plan = payload(call("plan_focus", {"result": res, "ref": ref, "pos": "799"}))
        self.assertEqual(plan["region"]["start"], 778)
        self.assertEqual(plan["region"]["end"], 820)
        self.assertEqual(plan["region"]["n_sites"], 43)
        self.assertFalse(plan["multi_sections"])
        self.assertEqual(plan["n_samples"], 3)

        st = payload(call("run_focus_report",
                          {"result": res, "ref": ref, "pos": "799", "wait": True}))
        self.assertEqual(st["state"], "succeeded", st.get("log_tail", "")[-800:])
        self.assertEqual(st["returncode"], 0)

        jid = st["job_id"]
        again = payload(call("get_job_status", {"job_id": jid}))
        self.assertEqual(again["state"], "succeeded")

        outdir = os.path.join(res, "focus")
        s = payload(call("get_report_summary", {"outdir": outdir}))
        self.assertEqual(s["n_html"], 4)      # 3 样本 + index
        self.assertEqual(s["n_tsv"], 3)
        self.assertEqual(len(s["mapping_stats"]), 3)
        self.assertTrue(s["top_nonref_sites"])
        self.assertIn("depth", s["metric_definition"])
        # 报告作为 resource 可读
        uris = {r["uri"] for r in rpc("resources/list")["result"]["resources"]}
        self.assertIn("amplicon://report/" + jid, uris)
        rr = rpc("resources/read", {"uri": "amplicon://report/" + jid})
        self.assertIn("<html", rr["result"]["contents"][0]["text"].lower())

    def test_multi_cluster_sections(self):
        res, ref = self.info["result"], self.info["ref"]
        out = os.path.join(self.root, "result", "focus_multi")
        plan = payload(call("plan_focus",
                            {"result": res, "ref": ref, "pos": "799,653"}))
        self.assertTrue(plan["multi_sections"])
        self.assertEqual(len(plan["clusters"]), 2)
        st = payload(call("run_focus_report",
                          {"result": res, "ref": ref, "pos": "799,653",
                           "outdir": out, "wait": True}))
        self.assertEqual(st["state"], "succeeded", st.get("log_tail", "")[-800:])
        s = payload(call("get_report_summary", {"outdir": out}))
        self.assertEqual(s["n_html"], 10)     # 3×(c1+c2+并集) + index
        self.assertEqual(s["n_tsv"], 9)

    def test_explicit_region_no_sections(self):
        res, ref = self.info["result"], self.info["ref"]
        plan = payload(call("plan_focus", {"result": res, "ref": ref,
                                           "pos": "799,653",
                                           "start": 600, "end": 900}))
        self.assertTrue(plan["region"]["explicit"])
        self.assertFalse(plan["multi_sections"])
        self.assertEqual(plan["region"]["n_sites"], 301)

    def test_pos_out_of_ref_rejected(self):
        r = call("plan_focus", {"result": self.info["result"],
                                "ref": self.info["ref"], "pos": "99999"})
        self.assertTrue(r["isError"])

    def test_capabilities(self):
        cap = payload(call("get_capabilities", {}))
        self.assertTrue(cap["scripts_dir_configured"])
        self.assertTrue(cap["roots_configured"])
        self.assertTrue(cap["modules"])


if __name__ == "__main__":
    unittest.main(verbosity=2)