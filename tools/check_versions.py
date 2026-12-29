#!/usr/bin/env python3
"""发布前版本号一致性校验（零第三方依赖）。

以 pyproject.toml 的 version 为权威，核对包内 __version__、CHANGELOG 最近版本号与 server.json 版本。
用法：python tools/check_versions.py [仓库根目录]
"""
import json
import os
import re
import sys


def collect(root):
    def p(*parts):
        return os.path.join(root, *parts)

    pyproject = open(p("pyproject.toml"), encoding="utf-8").read()
    m = re.search(r'^version\s*=\s*"([^"]+)"', pyproject, re.M)
    pv = m.group(1) if m else "MISSING"

    init = open(p("amplicon_mcp", "__init__.py"), encoding="utf-8").read()
    m = re.search(r'^__version__\s*=\s*"([^"]+)"', init, re.M)
    iv = m.group(1) if m else "MISSING"

    changelog = open(p("CHANGELOG.md"), encoding="utf-8").read()
    m = re.search(r'^##\s*\[?v?([0-9][^\s\]]*)', changelog, re.M)
    cv = m.group(1) if m else "MISSING"

    versions = {"pyproject.toml": pv, "amplicon_mcp/__init__.py": iv, "CHANGELOG.md": cv}

    sj = p("server.json")
    if os.path.isfile(sj):
        try:
            data = json.load(open(sj, encoding="utf-8"))
            versions["server.json: version"] = data.get("version", "MISSING")
            pkgs = data.get("packages") or []
            versions["server.json: package"] = pkgs[0].get("version", "MISSING") if pkgs else "MISSING"
        except (ValueError, OSError):
            versions["server.json: version"] = "INVALID"
            versions["server.json: package"] = "INVALID"

    return versions


def main(argv=None):
    root = argv[0] if argv else "."
    versions = collect(root)
    base = versions["pyproject.toml"]
    bad = {k: v for k, v in versions.items() if v != base}
    for k, v in versions.items():
        flag = "OK " if v == base else "DIFF"
        print("%-4s %-32s %s" % (flag, k, v))
    if bad:
        print("[x] 版本号不一致，权威版本为 %s" % base)
        return 1
    print("[ok] 版本号一致：%s" % base)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
