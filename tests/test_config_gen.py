#!/usr/bin/env python3
"""config_gen golden 测试：python tests/test_config_gen.py [--update-goldens]"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from amplicon_mcp import config_gen as cg

GOLDEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "goldens")
UPDATE = "--update-goldens" in sys.argv
CLIENTS, TRANSPORTS = list(cg.CLIENTS), ("stdio", "http")


def body_of(text):
    return text.split("\n\n", 1)[1].split("# 通用提示", 1)[0].strip()


class GoldenTest(unittest.TestCase):
    def test_golden_14(self):
        for c in CLIENTS:
            for t in TRANSPORTS:
                with self.subTest(client=c, transport=t):
                    text = cg.build(c, t)
                    p = os.path.join(GOLDEN, f"{c}.{t}.txt")
                    if UPDATE:
                        os.makedirs(GOLDEN, exist_ok=True)
                        with open(p, "w", encoding="utf-8", newline="\n") as fh:
                            fh.write(text)
                    self.assertTrue(os.path.exists(p), f"缺 golden，先跑 --update-goldens: {p}")
                    with open(p, encoding="utf-8") as fh:
                        self.assertEqual(text, fh.read())

    def test_no_public_bind_or_plaintext_token(self):
        # 只检查配置正文；通用提示里会出现「禁止 0.0.0.0」字样，属说明文字
        for c in CLIENTS:
            for t in TRANSPORTS:
                s = body_of(cg.build(c, t))
                self.assertNotIn("0.0.0.0", s)
                self.assertNotIn("Bearer ", s)

    def test_json_clients_parseable(self):
        for c, (fmt, _) in cg.CLIENTS.items():
            if fmt != "json":
                continue
            for t in TRANSPORTS:
                with self.subTest(client=c, transport=t):
                    self.assertIn("amplicon", json.loads(body_of(cg.build(c, t)))["mcpServers"])

    def test_codex_toml(self):
        try:
            import tomllib
        except ImportError:
            self.skipTest("需要 Python 3.11+ 的 tomllib")
        for t in TRANSPORTS:
            b = body_of(cg.build("codex", t))
            self.assertIn("amplicon", tomllib.loads(b)["mcp_servers"])
            self.assertNotIn("${", b)          # Codex 不展开 ${VAR}
        # stdio 不需要网关令牌；HTTP 通过 bearer_token_env_var 引用环境变量名
        self.assertNotIn("AMPLICON_MCP_TOKEN", body_of(cg.build("codex", "stdio")))
        self.assertIn('bearer_token_env_var = "AMPLICON_MCP_TOKEN"',
                      body_of(cg.build("codex", "http")))
        self.assertNotIn("codex mcp add", cg.build("codex", "http"))

    def test_dsh_servername_stable(self):
        for t in TRANSPORTS:
            self.assertIn("serverName: amplicon", cg.build("dsh", t))

    def test_doubao_http_form_fields(self):
        s = cg.build("doubao", "http")
        for k in ("传输类型       : HTTP", "自定义 Headers", "前置命令", "echo"):
            self.assertIn(k, s)

    def test_stdio_has_no_url(self):
        for c in ("claude", "cursor", "cline", "workbuddy", "codex", "dsh"):
            b = body_of(cg.build(c, "stdio"))
            self.assertNotIn("url", b, c)
            # 两项 env 均为 server 端必需，缺任一项核心工具不可用
            self.assertIn("AMPLICON_SCRIPTS_DIR", b, c)
            self.assertIn("AMPLICON_MCP_ROOTS", b, c)

    def test_http_uses_loopback(self):
        for c in CLIENTS:
            self.assertIn("127.0.0.1", cg.build(c, "http"), c)

    def test_detect_uvx_absolute_and_fallback(self):
        import stat
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            exe = os.path.join(d, "uvx.exe" if os.name == "nt" else "uvx")
            with open(exe, "w", encoding="utf-8") as fh:
                fh.write("# synthetic\n")
            os.chmod(exe, os.stat(exe).st_mode | stat.S_IXUSR)
            self.assertEqual(os.path.normcase(cg.detect_uvx(env={"PATH": d})),
                             os.path.normcase(os.path.abspath(exe)))
        self.assertEqual(cg.detect_uvx(env={"PATH": ""}), cg.UVX[0])

    def test_build_with_absolute_uvx_and_utf8(self):
        uvx = r"C:\demo\uv\Scripts\uvx.exe"
        j = json.loads(body_of(cg.build("claude", "stdio", uvx=uvx)))
        self.assertEqual(j["mcpServers"]["amplicon"]["command"], uvx)
        self.assertEqual(j["mcpServers"]["amplicon"]["env"]["PYTHONUTF8"], "1")
        self.assertEqual(j["mcpServers"]["amplicon"]["env"]["PYTHONIOENCODING"], "utf-8")
        try:
            import tomllib
        except ImportError:
            pass
        else:
            t = tomllib.loads(body_of(cg.build("codex", "stdio", uvx=uvx)))
            self.assertEqual(t["mcp_servers"]["amplicon"]["command"], uvx)
            self.assertEqual(t["mcp_servers"]["amplicon"]["env"]["PYTHONUTF8"], "1")
        y = body_of(cg.build("dsh", "stdio", uvx=uvx))
        self.assertIn("command: " + uvx, y)
        self.assertIn("PYTHONUTF8: '1'", y)
        self.assertIn("PYTHONIOENCODING: 'utf-8'", y)


if __name__ == "__main__":
    if UPDATE:
        sys.argv.remove("--update-goldens")
    unittest.main(verbosity=2)
