#!/usr/bin/env python3
"""为各 MCP 客户端生成接入配置。零第三方依赖，纯函数便于测试。"""
import argparse
import json
import os
import shutil

NAME = "amplicon"                       # DSH 下工具名 mcp__amplicon__*
UVX = ["uvx", "--from", "amplicon-variant-mcp", "amplicon-mcp"]
PY = ["python", "-m", "amplicon_mcp"]  # 本地 clone 备选
URL = "http://127.0.0.1:8765/mcp"
ROOTS = "<允许的数据根目录>"
SCRIPTS = "<已安装插件的 scripts 目录>"
TOKEN = "<本地网关 token（勿提交）>"
HEADER = "X-Amplicon-Key"
# Windows 桌面客户端子进程环境可能默认 GBK，导致 MCP 协议中文乱码
UTF8_ENV = {"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}


def detect_uvx(env=None):
    """运行时探测本机 uvx 绝对路径；找不到时回退裸命令名，不硬编码任何机器路径。"""
    path = None if env is None else env.get("PATH", "")
    return shutil.which("uvx", path=path) or UVX[0]

CLIENTS = {
    "claude":    ("json", "~/.claude.json 或项目 .mcp.json 的 mcpServers"),
    "cursor":    ("json", "~/.cursor/mcp.json"),
    "cline":     ("json", "Cline MCP 设置；另附 llms-install.md"),
    "workbuddy": ("json", "项目 .mcp.json"),
    "codex":     ("toml", "~/.codex/config.toml"),
    "dsh":       ("yaml", "$DSH_HOME/profiles/<name>/cordis.patch.yml"),
    "doubao":    ("gui",  "豆包工作台 → 新建自定义连接器"),
}
ARGS = json.dumps(UVX[1:])


def _toml_str(value):
    """Windows 路径含反斜杠时用 TOML 字面量字符串，否则用标准双引号。"""
    if "\\" in value and "'" not in value:
        return "'" + value + "'"
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def json_cfg(t, uvx=UVX[0]):
    e = ({"command": uvx, "args": UVX[1:],
          "env": {"AMPLICON_SCRIPTS_DIR": SCRIPTS,
                  "AMPLICON_MCP_ROOTS": ROOTS, **UTF8_ENV}}
         if t == "stdio" else
         {"type": "streamableHttp", "url": URL, "headers": {HEADER: TOKEN}})
    return json.dumps({"mcpServers": {NAME: e}}, ensure_ascii=False, indent=2)


def codex_cfg(t, uvx=UVX[0]):
    head = f'[mcp_servers.{NAME}]\n'
    tail = 'startup_timeout_sec = 30\ntool_timeout_sec = 300\n'
    if t == "stdio":
        return (head + f'command = {_toml_str(uvx)}\nargs = {ARGS}\n' + tail +
                f'\n[mcp_servers.{NAME}.env]\n'
                f'AMPLICON_SCRIPTS_DIR = "{SCRIPTS}"\n'
                f'AMPLICON_MCP_ROOTS = "{ROOTS}"\n'
                f'PYTHONUTF8 = "1"\nPYTHONIOENCODING = "utf-8"\n')
    return (head + f'url = "{URL}"\n'
            'bearer_token_env_var = "AMPLICON_MCP_TOKEN"\n' + tail)


def dsh_cfg(t, uvx=UVX[0]):
    body = f"        serverName: {NAME}\n"
    if t == "stdio":
        body += (f"        transport: stdio\n        command: {uvx}\n"
                 f"        args: {ARGS}\n        env:\n"
                 f"          AMPLICON_SCRIPTS_DIR: '{SCRIPTS}'\n"
                 f"          AMPLICON_MCP_ROOTS: '{ROOTS}'\n"
                 f"          PYTHONUTF8: '1'\n"
                 f"          PYTHONIOENCODING: 'utf-8'\n")
    else:
        body += (f"        transport: streamable-http\n        url: {URL}\n"
                 f"        headers:\n          {HEADER}: '{TOKEN}'\n")
    return ("- insert:\n    - id: mcp-amplicon\n"
            "      name: '@deepseek-ai/dsh-mcp-client'\n"
            "      config:\n" + body)


def doubao_cfg(t, uvx=None):
    return (f"服务器名称     : {NAME}\n"
            "传输类型       : HTTP\n"
            f"服务器 URL     : {URL}\n"
            f"自定义 Headers : {HEADER} = {TOKEN}\n"
            "前置命令       : amplicon-mcp serve-http --host 127.0.0.1 --port 8765\n"
            "验证           : 先 echo 探针，再做一次只读查询（列表可见≠可调用）\n")


def notes(client, t, uvx=UVX[0]):
    out = ["", "# 通用提示",
           "# - stdio 必填两项 env：AMPLICON_SCRIPTS_DIR（插件 scripts 目录，含 pipeline.py）与"
           " AMPLICON_MCP_ROOTS（允许的数据根目录）；占位符须替换为真实绝对路径",
           "# - 已附带 PYTHONUTF8 / PYTHONIOENCODING，避免桌面客户端默认编码导致协议乱码",
           "# - token 只放环境变量，绝不写进仓库或客户端配置文件",
           "# - HTTP 网关只绑 127.0.0.1，禁止 0.0.0.0 / 公网托管"]
    if t == "http":
        out.append("# - 先启动网关，再在客户端登记（URL 模式是两步，不是一步）")
    if client == "codex" and t == "stdio":
        out.append("# 命令: codex mcp add amplicon -- " + " ".join([uvx] + UVX[1:]))
        out.append("# 再在 [mcp_servers.amplicon.env] 填入上面两项真实路径")
        out.append("# 验证: codex mcp list / 会话内 /mcp")
    if client == "dsh":
        out.append("# 工具名: mcp__amplicon__<tool>；改了 serverName 会变名")
        out.append("# 桌面端也可走「连接器 → +添加 MCP 服务器」表单")
    if client == "cline":
        out.append("# 附 llms-install.md，避免 agent 读冗长 README")
    return "\n".join(out)


def build(client, t="stdio", uvx=UVX[0]):
    fmt, path = CLIENTS[client]
    body = {"json": json_cfg, "toml": codex_cfg,
            "yaml": dsh_cfg, "gui": doubao_cfg}[fmt](t, uvx=uvx)
    header = f"# client   : {client} ({fmt})\n# target   : {path}\n# transport: {t}\n"
    return header + "\n" + body + notes(client, t, uvx=uvx) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="生成各 MCP 客户端接入配置")
    ap.add_argument("--client", default="", help="客户端名，或 all；--list 查看")
    ap.add_argument("--transport", choices=["stdio", "http"], default="stdio")
    ap.add_argument("--uvx", default="auto", help="uvx 可执行路径，默认 auto 自动探测本机绝对路径")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--out", default="", help="可选：写入文件（默认打印到 stdout）")
    a = ap.parse_args(argv)
    if a.list or not a.client:
        for k, (f, p) in CLIENTS.items():
            print(f"{k:10} {f:5} {p}")
        return 0
    targets = list(CLIENTS) if a.client == "all" else [a.client]
    for c in targets:
        if c not in CLIENTS:
            print(f"[x] 未知客户端 {c}，用 --list 查看")
            return 1
    uvx = detect_uvx() if a.uvx == "auto" else a.uvx
    text = "\n\n" + ("=" * 60 + "\n\n").join(build(c, a.transport, uvx=uvx) for c in targets)
    if a.out:
        with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text.lstrip("\n"))
        print(f"[ok] 已写入 {a.out}")
    else:
        print(text.lstrip("\n"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
