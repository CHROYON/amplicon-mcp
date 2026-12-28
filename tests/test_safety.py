#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""safety 路径白名单与参数校验测试。零第三方依赖，纯合成临时目录。

python tests/test_safety.py
"""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from amplicon_mcp import safety as S


class PathTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="amp_safety_")
        self.data = os.path.join(self.root, "data")
        os.makedirs(self.data)
        self.f = os.path.join(self.data, "s.coverage.tsv")
        with open(self.f, "w", encoding="utf-8") as fh:
            fh.write("pos\tref\n")
        self.outside = tempfile.mkdtemp(prefix="amp_outside_")
        self.roots = S.parse_roots(self.root)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)
        shutil.rmtree(self.outside, ignore_errors=True)

    def test_allow_inside(self):
        self.assertTrue(os.path.isfile(S.resolve_path(self.f, self.roots)))

    def test_reject_traversal(self):
        with self.assertRaises(S.SafetyError):
            S.resolve_path(os.path.join(self.data, "..", "..", "x"), self.roots)

    def test_reject_outside(self):
        with self.assertRaises(S.SafetyError):
            S.resolve_path(self.outside, self.roots)

    def test_reject_unc(self):
        for p in (r"\\host\share\x", "//host/share/x", r"\\?\C:\x"):
            with self.subTest(p=p), self.assertRaises(S.SafetyError):
                S.resolve_path(p, self.roots)

    def test_fail_closed_without_roots(self):
        with self.assertRaises(S.SafetyError):
            S.resolve_path(self.f, [])

    def test_prefix_not_confused(self):
        # <root>data 不应因前缀相同而被 <root>data2 放行
        sibling = self.root + "_sibling"
        os.makedirs(sibling, exist_ok=True)
        try:
            with self.assertRaises(S.SafetyError):
                S.resolve_path(sibling, self.roots)
        finally:
            shutil.rmtree(sibling, ignore_errors=True)

    def test_symlink_escape(self):
        link = os.path.join(self.data, "escape")
        try:
            os.symlink(self.outside, link, target_is_directory=True)
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("当前环境不支持创建软链")
        with self.assertRaises(S.SafetyError):
            S.resolve_path(link, self.roots)

    def test_kind_check(self):
        with self.assertRaises(S.SafetyError):
            S.resolve_path(self.data, self.roots, kind="file")
        with self.assertRaises(S.SafetyError):
            S.resolve_path(self.f, self.roots, kind="dir")

    def test_missing_path(self):
        with self.assertRaises(S.SafetyError):
            S.resolve_path(os.path.join(self.data, "nope.tsv"), self.roots)
        # must_exist=False 时允许尚不存在的输出目录
        p = S.resolve_path(os.path.join(self.data, "newout"), self.roots,
                           must_exist=False)
        self.assertTrue(p.startswith(os.path.normcase(self.root)))

    def test_readable_suffix_and_deny(self):
        ok = S.resolve_readable(self.f, self.roots)
        self.assertTrue(ok.endswith(".tsv"))
        bad = os.path.join(self.data, "x.bin")
        with open(bad, "w") as fh:
            fh.write("x")
        with self.assertRaises(S.SafetyError):
            S.resolve_readable(bad, self.roots)
        sig = os.path.join(self.data, ".privacy_signatures.json")
        with open(sig, "w") as fh:
            fh.write("{}")
        with self.assertRaises(S.SafetyError):
            S.resolve_readable(sig, self.roots)

    def test_roots_multi_separator(self):
        rs = S.parse_roots(self.root + os.pathsep + self.outside)
        self.assertEqual(len(rs), 2)
        self.assertTrue(os.path.isdir(S.resolve_path(self.outside, rs)))

    def test_roots_reject_traversal(self):
        with self.assertRaises(S.SafetyError):
            S.parse_roots(os.path.join(self.root, ".."))


class ParamTest(unittest.TestCase):
    def test_pos_forms(self):
        self.assertEqual(S.validate_pos("799"), [799])
        self.assertEqual(S.validate_pos("799,818"), [799, 818])
        self.assertEqual(S.validate_pos("795-797,818"), [795, 796, 797, 818])
        self.assertEqual(S.validate_pos("818,799,799"), [799, 818])

    def test_pos_reject(self):
        for bad in ("", "0", "abc", "5-1", "1-99999", "799;rm", "-3",
                    "799 && echo", "799|cat"):
            with self.subTest(bad=bad), self.assertRaises(S.SafetyError):
                S.validate_pos(bad)

    def test_int_bounds(self):
        self.assertEqual(S.validate_pad(21), 21)
        for bad in (0, -1, 99999):
            with self.assertRaises(S.SafetyError):
                S.validate_pad(bad)
        self.assertEqual(S.validate_cluster_gap(0), 0)
        with self.assertRaises(S.SafetyError):
            S.validate_threads(0)
        with self.assertRaises(S.SafetyError):
            S.validate_threads(999)

    def test_platform(self):
        self.assertEqual(S.validate_platform("Illumina"), "illumina")
        with self.assertRaises(S.SafetyError):
            S.validate_platform("unknown")

    def test_qc(self):
        self.assertEqual(S.validate_qc("min_len=150,mapq=20"),
                         "min_len=150,mapq=20")
        for bad in ("", "min_len", "min_len=150;rm -rf /", "a=$(x)", "a=b"):
            with self.subTest(bad=bad), self.assertRaises(S.SafetyError):
                S.validate_qc(bad)

    def test_bind_host(self):
        for h in ("127.0.0.1", "localhost", "::1"):
            self.assertTrue(S.bind_host_ok(h), h)
        for h in ("0.0.0.0", "192.168.1.5", "example.com", ""):
            self.assertFalse(S.bind_host_ok(h), h)


class ScriptsDirTest(unittest.TestCase):
    def test_missing_env(self):
        with self.assertRaises(S.SafetyError):
            S.resolve_scripts_dir("")

    def test_requires_pipeline(self):
        d = tempfile.mkdtemp(prefix="amp_sd_")
        try:
            with self.assertRaises(S.SafetyError):
                S.resolve_scripts_dir(d)
            with open(os.path.join(d, "pipeline.py"), "w") as fh:
                fh.write("# stub\n")
            self.assertTrue(os.path.isdir(S.resolve_scripts_dir(d)))
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_reject_traversal(self):
        with self.assertRaises(S.SafetyError):
            S.resolve_scripts_dir(os.path.join("x", "..", "y"))


if __name__ == "__main__":
    unittest.main(verbosity=2)