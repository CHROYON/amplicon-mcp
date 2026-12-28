#!/usr/bin/env python3
"""amplicon-mcp 命令行入口。"""
import sys

from . import config_gen


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "print-config":
        return config_gen.main(argv[1:])
    if argv and argv[0] == "serve-http":
        print("[!] serve-http 将在 M1 提供（本地 loopback 网关）")
        return 2
    print("用法: amplicon-mcp print-config [--list|--client NAME|--transport stdio|http|--out FILE]")
    print("      amplicon-mcp serve-http   (M1)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
