#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""支持 python -m amplicon_mcp（客户端 stdio 拉起的备选命令）。"""
from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())