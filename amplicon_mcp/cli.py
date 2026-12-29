#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""amplicon-mcp 命令行入口。

子命令：
  print-config   生成各客户端接入配置
  install        一键写入各客户端配置（自动探测插件 scripts 目录）
  serve          stdio 传输（客户端拉起；无参数时的默认行为）
  serve-http     本地 loopback HTTP 网关
  doctor         环境与核心脚本自检
"""
import argparse
import json
import sys

from . import config_gen


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "print-config":
        return config_gen.main(argv[1:])

    if argv and argv[0] == "install":
        from . import installer
        return installer.main(argv[1:])

    if argv and argv[0] == "doctor":
        from . import runner
        print(json.dumps(runner.get_capabilities(), ensure_ascii=False, indent=2))
        return 0

    if argv and argv[0] == "serve-http":
        from . import transport
        ap = argparse.ArgumentParser(prog="amplicon-mcp serve-http",
                                     description="本地 loopback HTTP 网关")
        ap.add_argument("--host", default="127.0.0.1",
                        help="只允许 127.0.0.1 / localhost / ::1")
        ap.add_argument("--port", type=int, default=8765)
        ap.add_argument("--token", default=None,
                        help="默认读环境变量 AMPLICON_MCP_TOKEN；不建议写在命令行")
        a = ap.parse_args(argv[1:])
        return transport.serve_http(host=a.host, port=a.port, token=a.token)

    if argv and argv[0] == "serve":
        from . import transport
        return transport.serve_stdio()

    if not argv:
        # MCP 客户端常以「无子命令」方式拉起 stdio 服务器
        from . import transport
        return transport.serve_stdio()

    print("用法: amplicon-mcp print-config [--list|--client NAME|--transport stdio|http|--out FILE]")
    print("      amplicon-mcp install [--client NAME|all] --roots DIR [--scripts-dir DIR] [--dry-run]")
    print("      amplicon-mcp serve                (stdio 传输，默认)")
    print("      amplicon-mcp serve-http [--host 127.0.0.1] [--port 8765]")
    print("      amplicon-mcp doctor               (环境自检)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())