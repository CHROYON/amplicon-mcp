#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""install 子命令与全部客户端落点回归测试（仅使用临时目录）。"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from amplicon_mcp import config_gen, installer


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = self.tmp.name
        self.scripts = os.path.join(self.base, "plugin", "scripts")
        os.makedirs(self.scripts)
        with open(os.path.join(self.scripts, "pipeline.py"), "w", encoding="utf-8") as fh:
            fh.write("# synthetic\n")
        self.roots = os.path.join(self.base, "data")
        os.makedirs(self.roots)
        self.env = {"AMPLICON_SCRIPTS_DIR": "", "AMPLICON_MCP_ROOTS": ""}

    def tearDown(self):
        self.tmp.cleanup()

    def test_detect_scripts_dir_and_roots(self):
        env = dict(self.env, AMPLICON_SCRIPTS_DIR=self.scripts)
        self.assertEqual(installer.detect_scripts_dir(env=env, home=self.base), self.scripts)
        self.assertEqual(installer.resolve_roots(self.roots, env=env), self.roots)
        with self.assertRaises(installer.InstallError):
            installer.detect_scripts_dir(explicit=self.base, env=self.env, home=self.base)
        with self.assertRaises(installer.InstallError):
            installer.resolve_roots("<允许的数据根目录>", env=self.env)
        with self.assertRaises(installer.InstallError):
            installer.resolve_roots(os.path.join(self.base, "missing"), env=self.env)

    def test_render_json_keeps_other_servers(self):
        old = json.dumps({"mcpServers": {"other": {"command": "x"}}})
        out = installer.render_json(old, self.scripts, self.roots)
        data = json.loads(out)
        self.assertEqual(data["mcpServers"]["other"]["command"], "x")
        self.assertEqual(data["mcpServers"]["amplicon"]["env"][installer.ENV_ROOTS], self.roots)

    def test_render_toml_keeps_other_sections(self):
        old = '[mcp_servers.other]\ncommand = "x"\n\n[mcp_servers.amplicon]\ncommand = "old"\n'
        out = installer.render_toml(old, self.scripts, self.roots)
        self.assertIn("[mcp_servers.other]", out)
        self.assertNotIn('command = "old"', out)
        self.assertIn(installer.ENV_ROOTS, out)
        try:
            import tomllib
        except ImportError:
            pass
        else:
            parsed = tomllib.loads(out)
            self.assertEqual(parsed["mcp_servers"]["amplicon"]["env"][installer.ENV_SCRIPTS],
                             self.scripts)

    def test_render_yaml_keeps_other_entries(self):
        old = ('- insert:\n    - id: mcp-other\n      name: other\n'
               '- insert:\n    - id: mcp-amplicon\n      name: old\n')
        out = installer.render_yaml(old, self.scripts, self.roots)
        self.assertIn("id: mcp-other", out)
        self.assertEqual(out.count("id: mcp-amplicon"), 1)
        self.assertIn(installer.ENV_SCRIPTS, out)

    def test_all_writable_clients_and_doubao(self):
        env = dict(self.env)
        for c in installer.CLIENT_ORDER:
            path = os.path.join(self.base, "cfg", c, "target.json")
            res = installer.install_client(
                c, self.scripts, self.roots, home=self.base, cwd=self.base,
                env=env, config=path)
            self.assertEqual(res["client"], c)
            if c == "doubao":
                self.assertEqual(res["action"], "manual")
                self.assertIn("serve-http", res["content"])
                self.assertNotIn(config_gen.TOKEN, res["content"])
            else:
                self.assertEqual(res["action"], "written")
                self.assertTrue(os.path.isfile(path))
                with open(path, encoding="utf-8") as fh:
                    body = fh.read()
                if config_gen.CLIENTS[c][0] == "json":
                    env = json.loads(body)["mcpServers"]["amplicon"]["env"]
                    self.assertEqual(env[installer.ENV_SCRIPTS], self.scripts)
                    self.assertEqual(env[installer.ENV_ROOTS], self.roots)
                else:
                    self.assertIn(self.scripts, body)
                    self.assertIn(self.roots, body)

    def test_backup_and_dry_run(self):
        path = os.path.join(self.base, "existing.json")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write('{"mcpServers": {"keep": {"command": "old"}}}\n')
        res = installer.install_client("claude", self.scripts, self.roots,
                                       config=path, dry_run=True)
        self.assertEqual(res["action"], "dry-run")
        with open(path, encoding="utf-8") as fh:
            self.assertIn('"keep"', fh.read())
        self.assertFalse(os.path.isfile(path + ".bak"))

        res = installer.install_client("claude", self.scripts, self.roots, config=path)
        self.assertEqual(res["action"], "written")
        self.assertTrue(os.path.isfile(path + ".bak"))
        with open(path + ".bak", encoding="utf-8") as fh:
            self.assertIn('"keep"', fh.read())

    def test_main_all_dry_run(self):
        old_scripts = os.environ.get(installer.ENV_SCRIPTS)
        old_roots = os.environ.get(installer.ENV_ROOTS)
        old_dsh = os.environ.get("DSH_HOME")
        os.environ[installer.ENV_SCRIPTS] = self.scripts
        os.environ[installer.ENV_ROOTS] = self.roots
        os.environ["DSH_HOME"] = self.base
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                rc = installer.main(["--client", "all", "--roots", self.roots, "--dry-run"])
            self.assertEqual(rc, 0)
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                self.assertEqual(installer.main(["--client", "all", "--config", self.roots]), 1)
        finally:
            for key, val in ((installer.ENV_SCRIPTS, old_scripts),
                             (installer.ENV_ROOTS, old_roots),
                             ("DSH_HOME", old_dsh)):
                if val is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = val

    def test_absolute_uvx_and_utf8_env(self):
        uvx = r"C:\demo\uv\Scripts\uvx.exe"
        j = json.loads(installer.render_json("", self.scripts, self.roots, uvx=uvx))
        entry = j["mcpServers"]["amplicon"]
        self.assertEqual(entry["command"], uvx)
        self.assertEqual(entry["env"]["PYTHONUTF8"], "1")
        self.assertEqual(entry["env"]["PYTHONIOENCODING"], "utf-8")

        toml_out = installer.render_toml("", self.scripts, self.roots, uvx=uvx)
        yml_out = installer.render_yaml("", self.scripts, self.roots, uvx=uvx)
        try:
            import tomllib
        except ImportError:
            self.assertIn("'" + uvx + "'", toml_out)
        else:
            parsed = tomllib.loads(toml_out)
            self.assertEqual(parsed["mcp_servers"]["amplicon"]["command"], uvx)
            self.assertEqual(parsed["mcp_servers"]["amplicon"]["env"]["PYTHONUTF8"], "1")
        self.assertIn("command: " + uvx, yml_out)
        self.assertIn("PYTHONUTF8: '1'", yml_out)
        self.assertIn("PYTHONIOENCODING: 'utf-8'", yml_out)

    def test_cli_dispatch(self):
        from amplicon_mcp import cli
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            with self.assertRaises(SystemExit) as ctx:
                cli.main(["install", "--help"])
        self.assertEqual(ctx.exception.code, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
