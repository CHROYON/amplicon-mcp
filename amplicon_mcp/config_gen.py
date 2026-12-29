#!/usr/bin/env python3
"""为各 MCP 客户端生成接入配置。零第三方依赖，纯函数便于测试。"""
import argparse
import json

NAME = "amplicon"                       # DSH 下工具名 mcp__amplicon__*
UVX = ["uvx", "--from", "amplicon-variant-mcp", "amplicon-mcp"]
PY = ["python", "-m", "amplicon_mcp"]  # 本地 clone 备选
URL = "http://127.0.0.1:8765/mcp"
ROOTS = "<允许的数据根目录>"
SCRIPTS = "<已安装插件的 scripts 目录>"
TOKEN = "<本地网关 token（勿提交）>"
HEADER = "X-Amplicon-Key"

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


def json_cfg(t):
    e = ({"command": UVX[0], "args": UVX[1:],
          "env": {"AMPLICON_SCRIPTS_DIR": SCRIPTS,
                  "AMPLICON_MCP_ROOTS": ROOTS}}
         if t == "stdio" else
         {"type": "streamableHttp", "url": URL, "headers": {HEADER: TOKEN}})
    return json.dumps({"mcpServers": {NAME: e}}, ensure_ascii=False, indent=2)


def codex_cfg(t):
    head = f'[mcp_servers.{NAME}]\n'
    tail = 'startup_timeout_sec = 30\ntool_timeout_sec = 300\n'
    if t == "stdio":
        return (head + f'command = "{UVX[0]}"\nargs = {ARGS}\n' + tail +
                f'\n[mcp_servers.{NAME}.env]\n'
                f'AMPLICON_SCRIPTS_DIR = "{SCRIPTS}"\n'
                f'AMPLICON_MCP_ROOTS = "{ROOTS}"\n')
    return (head + f'url = "{URL}"\n'
            'bearer_token_env_var = "AMPLICON_MCP_TOKEN"\n' + tail)


def dsh_cfg(t):
    body = f"        serverName: {NAME}\n"
    if t == "stdio":
        body += (f"        transport: stdio\n        command: {UVX[0]}\n"
                 f"        args: {ARGS}\n        env:\n"
                 f"          AMPLICON_SCRIPTS_DIR: '{SCRIPTS}'\n"
                 f"          AMPLICON_MCP_ROOTS: '{ROOTS}'\n")
    else:
        body += (f"        transport: streamable-http\n        url: {URL}\n"
                 f"        headers:\n          {HEADER}: '{TOKEN}'\n")
    return ("- insert:\n    - id: mcp-amplicon\n"
            "      name: '@deepseek-ai/dsh-mcp-client'\n"
            "      config:\n" + body)


def doubao_cfg(t):
    return (f"服务器名称     : {NAME}\n"
            "传输类型       : HTTP\n"
            f"服务器 URL     : {URL}\n"
            f"自定义 Headers : {HEADER} = {TOKEN}\n"
            "前置命令       : amplicon-mcp serve-http --host 127.0.0.1 --port 8765\n"
            "验证           : 先 echo 探针，再做一次只读查询（列表可见≠可调用）\n")


def notes(client, t):
    out = ["", "# 通用提示",
           "# - stdio 必填两项 env：AMPLICON_SCRIPTS_DIR（插件 scripts 目录，含 pipeline.py）与"
           " AMPLICON_MCP_ROOTS（允许的数据根目录）；占位符须替换为真实绝对路径",
           "# - token 只放环境变量，绝不写进仓库或客户端配置文件",
           "# - HTTP 网关只绑 127.0.0.1，禁止 0.0.0.0 / 公网托管"]
    if t == "http":
        out.append("# - 先启动网关，再在客户端登记（URL 模式是两步，不是一步）")
    if client == "codex" and t == "stdio":
        out.append("# 命令: codex mcp add amplicon -- " + " ".join(UVX))
        out.append("# 再在 [mcp_servers.amplicon.env] 填入上面两项真实路径")
        out.append("# 验证: codex mcp list / 会话内 /mcp")
    if client == "dsh":
        out.append("# 工具名: mcp__amplicon__<tool>；改了 serverName 会变名")
        out.append("# 桌面端也可走「连接器 → +添加 MCP 服务器」表单")
    if client == "cline":
        out.append("# 附 llms-install.md，避免 agent 读冗长 README")
    return "\n".join(out)


def build(client, t="stdio"):
    fmt, path = CLIENTS[client]
    body = {"json": json_cfg, "toml": codex_cfg,
            "yaml": dsh_cfg, "gui": doubao_cfg}[fmt](t)
    header = f"# client   : {client} ({fmt})\n# target   : {path}\n# transport: {t}\n"
    return header + "\n" + body + notes(client, t) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="生成各 MCP 客户端接入配置")
    ap.add_argument("--client", default="", help="客户端名，或 all；--list 查看")
    ap.add_argument("--transport", choices=["stdio", "http"], default="stdio")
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
    text = "\n\n" + ("=" * 60 + "\n\n").join(build(c, a.transport) for c in targets)
    if a.out:
        with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text.lstrip("\n"))
        print(f"[ok] 已写入 {a.out}")
    else:
        print(text.lstrip("\n"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
