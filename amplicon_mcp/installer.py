#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 amplicon-mcp 一键接入各 MCP 客户端（零第三方依赖）。

设计要点：
- 不猜测用户数据根目录：AMPLICON_MCP_ROOTS 必须由 --roots 或环境变量显式给出；
- 自动探测已安装插件的 scripts 目录，并核对 pipeline.py 存在；
- 写入前备份原配置，使用同目录临时文件原子替换；
- 不静默下载或执行任何远程脚本，uvx 缺失时只给出安装提示；
- 豆包工作台为 GUI 登记，不写客户端文件，只输出 HTTP 两步配置与一次性 token。
"""
import argparse
import json
import os
import re
import secrets
import shutil
import sys
import tempfile

from . import config_gen

CLIENT_ORDER = ("claude", "cursor", "cline", "workbuddy", "codex", "dsh", "doubao")
ENV_SCRIPTS = "AMPLICON_SCRIPTS_DIR"
ENV_ROOTS = "AMPLICON_MCP_ROOTS"

# 相对用户主目录的通用候选位置，不含任何具体用户或项目标识
SCRIPT_CANDIDATES = (
    (".workbuddy", "skills", "amplicon-variant-report", "scripts"),
    (".codebuddy", "skills", "amplicon-variant-report", "scripts"),
    (".claude", "skills", "amplicon-variant-report", "scripts"),
)


class InstallError(Exception):
    """安装前置条件不满足或目标配置不可写。"""


def _home(home=None):
    return os.path.expanduser("~") if home is None else home


def _env(env=None):
    return os.environ if env is None else env


def detect_scripts_dir(explicit=None, home=None, env=None):
    """按顺序解析插件 scripts 目录：参数 > 环境变量 > 常见安装位置。"""
    env = _env(env)
    candidates = []
    if explicit and explicit.strip():
        candidates.append(os.path.abspath(os.path.expanduser(explicit.strip())))
    if env.get(ENV_SCRIPTS, "").strip():
        candidates.append(os.path.abspath(os.path.expanduser(env[ENV_SCRIPTS].strip())))
    base = _home(home)
    for parts in SCRIPT_CANDIDATES:
        candidates.append(os.path.join(base, *parts))
    for path in candidates:
        if os.path.isfile(os.path.join(path, "pipeline.py")):
            return path
    raise InstallError(
        "未找到含 pipeline.py 的插件 scripts 目录；请用 --scripts-dir 显式指定，"
        "或先安装扩增子变异分析插件。"
    )


def resolve_roots(explicit=None, env=None):
    """数据根目录必须由用户显式给出，避免把私人目录意外写入客户端配置。"""
    env = _env(env)
    raw = (explicit or env.get(ENV_ROOTS, "") or "").strip()
    if not raw or raw.startswith("<"):
        raise InstallError(
            "请通过 --roots 或环境变量 %s 指定真实的数据根目录（必填，不自动猜测）。" % ENV_ROOTS
        )
    path = os.path.abspath(os.path.expanduser(raw))
    if not os.path.isdir(path):
        raise InstallError("数据根目录不存在：%s" % raw)
    return path


def target_path(client, home=None, cwd=None, env=None, config=None):
    """返回客户端配置文件路径；GUI 客户端返回 None。"""
    if config and config.strip():
        return os.path.abspath(os.path.expanduser(config.strip()))
    env = _env(env)
    base = _home(home)
    workdir = os.getcwd() if cwd is None else cwd
    if client == "claude":
        return os.path.join(base, ".claude.json")
    if client == "cursor":
        return os.path.join(base, ".cursor", "mcp.json")
    if client == "cline":
        appdata = env.get("APPDATA")
        if appdata:
            return os.path.join(appdata, "Code", "User", "globalStorage",
                                "saoudrizwan.claude-dev", "settings",
                                "cline_mcp_settings.json")
        return os.path.join(base, ".config", "Code", "User", "globalStorage",
                            "saoudrizwan.claude-dev", "settings",
                            "cline_mcp_settings.json")
    if client == "workbuddy":
        return os.path.join(workdir, ".mcp.json")
    if client == "codex":
        return os.path.join(base, ".codex", "config.toml")
    if client == "dsh":
        dsh_home = env.get("DSH_HOME")
        if not dsh_home:
            raise InstallError("DSH 需要设置 DSH_HOME 或通过 --config 指定 cordis.patch.yml")
        return os.path.join(dsh_home, "profiles", "default", "cordis.patch.yml")
    if client == "doubao":
        return None
    raise InstallError("未知客户端 %r；可选：%s" % (client, ", ".join(CLIENT_ORDER)))


def _entry(scripts_dir, roots, uvx=None):
    return {"command": uvx or config_gen.detect_uvx(), "args": list(config_gen.UVX[1:]),
            "env": {ENV_SCRIPTS: scripts_dir, ENV_ROOTS: roots, **config_gen.UTF8_ENV}}


def render_json(existing, scripts_dir, roots, uvx=None):
    try:
        data = json.loads(existing) if existing.strip() else {}
    except ValueError as exc:
        raise InstallError("现有 JSON 配置无法解析，已中止以免破坏：%s" % exc)
    if not isinstance(data, dict):
        raise InstallError("现有 JSON 配置顶层不是对象，已中止")
    servers = data.get("mcpServers")
    if servers is None:
        servers = {}
    if not isinstance(servers, dict):
        raise InstallError("现有配置的 mcpServers 不是对象，已中止")
    servers[config_gen.NAME] = _entry(scripts_dir, roots, uvx=uvx)
    data["mcpServers"] = servers
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _strip_toml_server(text):
    """移除已有的 [mcp_servers.amplicon] 及其子节，保留其他节。"""
    pat = re.compile(
        r"^\[mcp_servers\." + re.escape(config_gen.NAME) + r"(?:\.[^\]]+)?\][^\n]*\n"
        r"(?:.*?(?=^\[|\Z))",
        re.M | re.S,
    )
    return pat.sub("", text).rstrip() + "\n"


def _toml_str(value):
    """与 config_gen 共用同一套 TOML 字符串转义规则。"""
    return config_gen._toml_str(value)


def render_toml(existing, scripts_dir, roots, uvx=None):
    head = _strip_toml_server(existing)
    block = config_gen.codex_cfg("stdio", uvx=uvx or config_gen.detect_uvx())
    block = block.replace('"' + config_gen.SCRIPTS + '"', _toml_str(scripts_dir))
    block = block.replace('"' + config_gen.ROOTS + '"', _toml_str(roots))
    return (head + ("\n" if head.strip() else "") + block).lstrip("\n")


def _strip_dsh_entry(text):
    """移除已有的 mcp-amplicon insert 块，保留其他条目。"""
    starts = [m.start() for m in re.finditer(r"^- insert:[ \t]*$", text, re.M)]
    if not starts:
        return text.rstrip() + "\n"
    starts.append(len(text))
    kept = []
    for a, b in zip(starts, starts[1:]):
        chunk = text[a:b]
        if re.search(r"^\s*(?:-\s*)?id:\s*mcp-amplicon\s*$", chunk, re.M):
            continue
        kept.append(chunk.rstrip())
    return ("\n".join(kept) + "\n") if kept else ""


def render_yaml(existing, scripts_dir, roots, uvx=None):
    head = _strip_dsh_entry(existing)
    block = config_gen.dsh_cfg("stdio", uvx=uvx or config_gen.detect_uvx())
    block = block.replace(config_gen.SCRIPTS, scripts_dir).replace(config_gen.ROOTS, roots)
    return (head + ("\n" if head.strip() else "") + block).lstrip("\n")


def _atomic_write(path, content):
    parent = os.path.dirname(path) or "."
    os.makedirs(parent, exist_ok=True)
    if os.path.isfile(path):
        shutil.copy2(path, path + ".bak")
    fd, tmp = tempfile.mkstemp(prefix=".amplicon-install-", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def install_client(client, scripts_dir, roots, *, home=None, cwd=None, env=None,
                   config=None, dry_run=False, transport="stdio", uvx=None):
    """安装单个客户端；返回结构化结果供 CLI 打印与测试断言。"""
    if client not in CLIENT_ORDER:
        raise InstallError("未知客户端 %r；可选：%s" % (client, ", ".join(CLIENT_ORDER)))
    if transport != "stdio" and client != "doubao":
        raise InstallError("install 仅支持 stdio 自动写入；HTTP 模式请用 print-config --transport http")

    if client == "doubao":
        token = secrets.token_urlsafe(24)
        text = config_gen.build("doubao", "http").replace(config_gen.TOKEN, token)
        out = os.path.abspath(os.path.expanduser(config)) if config else None
        if not dry_run and out:
            _atomic_write(out, text)
        return {"client": client, "target": out or "(豆包工作台 GUI)",
                "action": "manual", "content": text, "token_generated": True}

    path = target_path(client, home=home, cwd=cwd, env=env, config=config)
    existing = ""
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            existing = fh.read()

    renderer = {"json": render_json, "toml": render_toml, "yaml": render_yaml}[config_gen.CLIENTS[client][0]]
    content = renderer(existing, scripts_dir, roots, uvx=uvx)
    if dry_run:
        return {"client": client, "target": path, "action": "dry-run", "content": content}
    _atomic_write(path, content)
    return {"client": client, "target": path,
            "action": "written", "backup": (path + ".bak") if existing else None}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="amplicon-mcp install",
                                 description="把 amplicon-mcp 写入各 MCP 客户端配置")
    ap.add_argument("--client", default="all",
                    help="客户端名或 all；可选：%s" % ", ".join(CLIENT_ORDER))
    ap.add_argument("--scripts-dir", default=None, help="插件 scripts 目录（默认自动探测）")
    ap.add_argument("--roots", default=None, help="允许访问的数据根目录（必填）")
    ap.add_argument("--config", default=None, help="覆盖客户端默认配置文件路径")
    ap.add_argument("--dry-run", action="store_true", help="只打印将写入的内容，不改动文件")
    ap.add_argument("--out", default=None, help="GUI 客户端说明的输出文件")
    a = ap.parse_args(argv)

    if a.client == "all" and a.config:
        print("[x] --client all 不能与 --config 同用", file=sys.stderr)
        return 1
    targets = list(CLIENT_ORDER) if a.client == "all" else [a.client]
    for c in targets:
        if c not in CLIENT_ORDER:
            print("[x] 未知客户端 %r；可选：%s" % (c, ", ".join(CLIENT_ORDER)), file=sys.stderr)
            return 1

    try:
        scripts_dir = detect_scripts_dir(a.scripts_dir)
        roots = resolve_roots(a.roots)
        uvx = config_gen.detect_uvx()
        if uvx == config_gen.UVX[0]:
            print("[!] 未检测到 uvx；客户端拉起前需先安装 uv（https://docs.astral.sh/uv/）")
        else:
            print("[i] 已探测 uvx 绝对路径：%s" % uvx)
        for c in targets:
            cfg = a.config if len(targets) == 1 else None
            if c == "doubao":
                cfg = cfg or a.out
            res = install_client(c, scripts_dir, roots, config=cfg,
                                 dry_run=a.dry_run, uvx=uvx)
            if c == "doubao":
                if res["target"] != "(豆包工作台 GUI)" and not a.dry_run:
                    print("[ok] %s -> %s（GUI 登记说明，含一次性 token）" % (c, res["target"]))
                else:
                    print("=== doubao（HTTP 两步登记）===\n" + res["content"])
            elif res["action"] == "dry-run":
                print("=== dry-run %s -> %s ===\n%s" % (c, res["target"], res["content"]))
            else:
                msg = "[ok] %s -> %s" % (c, res["target"])
                if res.get("backup"):
                    msg += "（已备份 .bak）"
                print(msg)
    except InstallError as exc:
        print("[x] %s" % exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
