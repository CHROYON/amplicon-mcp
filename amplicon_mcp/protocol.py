#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MCP 协议层（JSON-RPC 2.0）。零第三方依赖，仅用标准库。

实现 initialize / tools / resources / prompts 四组方法。
口径说明同时写进 tool description 与 Prompts —— 因为部分客户端（如 DSH）
不桥接 Prompts，只读 tools/list，口径必须能在工具描述里独立看懂。
"""
import json
import os

from . import __version__, runner, safety

PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "amplicon-variant-mcp"

METRIC_NOTE = (
    "口径：某位点碱基频率 = count / depth × 100%。"
    "count 是覆盖该参考坐标的 read 中、在该对齐点测得该碱基的条数；"
    "depth = A+C+G+T+N，del/ins 单独统计不进碱基分母。"
    "图中 0.1% 背景线是 depth≈1000 时 1 read 的量级提示，不是统计判定线。"
)

WORKFLOW_NOTE = (
    "推荐顺序：plan_focus（只读预演窗口与簇）→ run_focus_report（出报告，返回 job_id）"
    "→ get_job_status（轮询）→ get_report_summary（读产物与热点）。"
    "所有路径必须落在 AMPLICON_MCP_ROOTS 白名单内；数据不出本机。"
)


def _obj(props, required=()):
    return {"type": "object", "properties": props,
            "required": list(required), "additionalProperties": False}


_PATH = {"type": "string", "description": "绝对路径，须在 AMPLICON_MCP_ROOTS 白名单内"}

TOOLS = [
    {
        "name": "get_capabilities",
        "description": "自检：核心脚本目录与数据白名单是否配置、可用分析模块与默认值。"
                       "首次调用建议先跑这个。" + WORKFLOW_NOTE,
        "inputSchema": _obj({}),
    },
    {
        "name": "plan_focus",
        "description": "只读预演聚焦分析：按 pos±pad 推导窗口、按 cluster_gap 分簇、"
                       "列出样本与将产出的文件；不写任何文件、不跑分析。" + METRIC_NOTE,
        "inputSchema": _obj({
            "result": dict(_PATH, description="结果目录，含 <sample>/<sample>.coverage.tsv"),
            "ref": dict(_PATH, description="参考序列 FASTA"),
            "pos": {"type": "string",
                    "description": "重点编辑位置，1-based；支持 '799' / '799,818' / '795-805,818'"},
            "pad": {"type": "integer", "description": "窗口半径 bp，默认 21", "minimum": 1},
            "cluster_gap": {"type": "integer", "description": "相邻位点归为同簇的最大间距，默认 42"},
            "start": {"type": "integer", "description": "显式区间起点；给了 start+end 则不分节"},
            "end": {"type": "integer", "description": "显式区间终点（含）"},
        }, ["result", "ref", "pos"]),
    },
    {
        "name": "run_focus_report",
        "description": "执行聚焦区间报告（碱基热图 / indel 折线 / 跨样本非参考频率放大图 + 数值明细表）。"
                       "默认异步返回 job_id，用 get_job_status 轮询；wait=true 则阻塞到结束。"
                       "只跑 focus_report 模块，不做比对。" + METRIC_NOTE,
        "inputSchema": _obj({
            "result": dict(_PATH), "ref": dict(_PATH),
            "pos": {"type": "string"},
            "pad": {"type": "integer"}, "cluster_gap": {"type": "integer"},
            "start": {"type": "integer"}, "end": {"type": "integer"},
            "outdir": dict(_PATH, description="报告输出目录，默认 <result>/focus"),
            "threads": {"type": "integer", "minimum": 1, "maximum": 64},
            "platform": {"type": "string", "enum": list(safety.PLATFORMS)},
            "qc": {"type": "string", "description": "形如 min_len=150,mapq=20,bq=10"},
            "wait": {"type": "boolean", "description": "true 则等任务结束再返回"},
        }, ["result", "ref", "pos"]),
    },
    {
        "name": "get_job_status",
        "description": "查询 run_focus_report 任务状态、返回码、耗时与日志尾部。",
        "inputSchema": _obj({"job_id": {"type": "string"}}, ["job_id"]),
    },
    {
        "name": "list_jobs",
        "description": "列出本进程内已提交的分析任务及状态。",
        "inputSchema": _obj({}),
    },
    {
        "name": "get_report_summary",
        "description": "读报告产物清单、mapping/QC 统计与各样本非参考占比最高的位点。"
                       "只回传结构化数字与路径，不回传原始 read。" + METRIC_NOTE,
        "inputSchema": _obj({
            "outdir": dict(_PATH, description="报告目录，通常是 <result>/focus"),
            "top": {"type": "integer", "description": "返回前 N 个热点位点，默认 5",
                    "minimum": 1, "maximum": 100},
            "include_positions": {"type": "boolean",
                                  "description": "true 则附最热样本的逐位点明细（最多 200 行）"},
        }, ["outdir"]),
    },
]

PROMPTS = [
    {
        "name": "amplicon_focus_workflow",
        "description": "扩增子聚焦分析的标准流程与数值口径说明",
        "arguments": [
            {"name": "result", "description": "结果目录", "required": True},
            {"name": "ref", "description": "参考 FASTA", "required": True},
            {"name": "pos", "description": "重点编辑位置，如 799", "required": True},
        ],
    },
    {
        "name": "amplicon_metric_definition",
        "description": "count / depth / 非参考占比 / 0.1% 背景线的口径解释",
        "arguments": [],
    },
]


def _text(s):
    return {"type": "text", "text": s}


def _ok(payload):
    return {"content": [_text(json.dumps(payload, ensure_ascii=False, indent=2))],
            "isError": False}


def _err(msg):
    return {"content": [_text(safety.redact_text(msg))], "isError": True}


def call_tool(name, args):
    args = args or {}
    try:
        if name == "get_capabilities":
            return _ok(runner.get_capabilities())
        if name == "plan_focus":
            return _ok(runner.plan_focus(
                args.get("result"), args.get("ref"), args.get("pos"),
                pad=args.get("pad"), cluster_gap=args.get("cluster_gap"),
                start=args.get("start"), end=args.get("end")))
        if name == "run_focus_report":
            return _ok(runner.run_focus_report(
                args.get("result"), args.get("ref"), args.get("pos"),
                pad=args.get("pad"), cluster_gap=args.get("cluster_gap"),
                start=args.get("start"), end=args.get("end"),
                outdir=args.get("outdir"), threads=args.get("threads"),
                platform=args.get("platform"), qc=args.get("qc"),
                wait=bool(args.get("wait", False))))
        if name == "get_job_status":
            return _ok(runner.get_job_status(args.get("job_id")))
        if name == "list_jobs":
            return _ok({"jobs": runner.list_jobs()})
        if name == "get_report_summary":
            return _ok(runner.get_report_summary(
                args.get("outdir"), top=args.get("top", 5),
                include_positions=bool(args.get("include_positions", False))))
        return _err("未知工具：%s" % name)
    except safety.SafetyError as exc:
        return _err("参数或路径被拒绝：%s" % exc)
    except Exception as exc:                       # noqa: BLE001
        return _err("执行失败：%s" % exc)


# ---------- resources ----------

def list_resources():
    """暴露报告入口与口径文档；不枚举白名单下的任意文件。"""
    out = [
        {"uri": "amplicon://docs/metrics", "name": "数值口径说明",
         "description": "count / depth / 非参考占比 / 背景线", "mimeType": "text/plain"},
        {"uri": "amplicon://docs/workflow", "name": "分析流程说明",
         "description": "三件套调用顺序与安全边界", "mimeType": "text/plain"},
    ]
    for j in runner.list_jobs():
        od = (j.get("meta") or {}).get("outdir")
        if od and os.path.isfile(os.path.join(od, "index.html")):
            out.append({"uri": "amplicon://report/" + j["job_id"],
                        "name": "报告入口 " + j["job_id"],
                        "description": od, "mimeType": "text/html"})
    return out


def read_resource(uri):
    if uri == "amplicon://docs/metrics":
        return {"contents": [{"uri": uri, "mimeType": "text/plain", "text": METRIC_NOTE}]}
    if uri == "amplicon://docs/workflow":
        txt = (WORKFLOW_NOTE + "\n\n"
               "环境要求：\n"
               "  AMPLICON_SCRIPTS_DIR 指向已安装扩增子插件的 scripts 目录（含 pipeline.py）\n"
               "  AMPLICON_MCP_ROOTS   允许访问的数据根目录（多个用系统分隔符分隔）\n"
               "  AMPLICON_MCP_TOKEN   仅 HTTP 传输需要，走环境变量\n"
               "HTTP 网关只绑 127.0.0.1，禁止公网托管。")
        return {"contents": [{"uri": uri, "mimeType": "text/plain", "text": txt}]}
    if uri.startswith("amplicon://report/"):
        jid = uri.rsplit("/", 1)[-1]
        st = runner.get_job_status(jid)
        od = (st.get("meta") or {}).get("outdir")
        if not od:
            raise safety.SafetyError("该任务无报告目录")
        p = safety.resolve_readable(os.path.join(od, "index.html"))
        with open(p, encoding="utf-8") as fh:
            return {"contents": [{"uri": uri, "mimeType": "text/html", "text": fh.read()}]}
    raise safety.SafetyError("未知 resource：%s" % uri)


def get_prompt(name, args):
    args = args or {}
    if name == "amplicon_metric_definition":
        return {"description": "数值口径", "messages": [
            {"role": "user", "content": _text(METRIC_NOTE)}]}
    if name == "amplicon_focus_workflow":
        txt = (WORKFLOW_NOTE + "\n\n本次参数：\n"
               "  result = %s\n  ref = %s\n  pos = %s\n\n%s"
               % (args.get("result", "<结果目录>"), args.get("ref", "<参考FASTA>"),
                  args.get("pos", "<编辑位置>"), METRIC_NOTE))
        return {"description": "聚焦分析流程", "messages": [
            {"role": "user", "content": _text(txt)}]}
    raise safety.SafetyError("未知 prompt：%s" % name)


# ---------- JSON-RPC 分发 ----------

def _result(rid, payload):
    return {"jsonrpc": "2.0", "id": rid, "result": payload}


def _error(rid, code, msg):
    return {"jsonrpc": "2.0", "id": rid,
            "error": {"code": code, "message": safety.redact_text(msg)}}


def handle(req):
    """处理单条 JSON-RPC 请求。通知（无 id）返回 None。"""
    if not isinstance(req, dict):
        return _error(None, -32600, "Invalid Request")
    method = req.get("method")
    rid = req.get("id")
    params = req.get("params") or {}
    is_notification = "id" not in req

    if method == "initialize":
        pv = params.get("protocolVersion") or PROTOCOL_VERSION
        return _result(rid, {
            "protocolVersion": pv,
            "capabilities": {"tools": {"listChanged": False},
                             "resources": {"subscribe": False, "listChanged": False},
                             "prompts": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": __version__},
            "instructions": WORKFLOW_NOTE + " " + METRIC_NOTE,
        })
    if method in ("notifications/initialized", "initialized"):
        return None
    if method == "ping":
        return _result(rid, {})
    if method == "tools/list":
        return _result(rid, {"tools": TOOLS})
    if method == "tools/call":
        return _result(rid, call_tool(params.get("name"), params.get("arguments")))
    if method == "resources/list":
        return _result(rid, {"resources": list_resources()})
    if method == "resources/templates/list":
        return _result(rid, {"resourceTemplates": []})
    if method == "resources/read":
        try:
            return _result(rid, read_resource(params.get("uri")))
        except safety.SafetyError as exc:
            return _error(rid, -32002, str(exc))
        except Exception as exc:                   # noqa: BLE001
            return _error(rid, -32603, str(exc))
    if method == "prompts/list":
        return _result(rid, {"prompts": PROMPTS})
    if method == "prompts/get":
        try:
            return _result(rid, get_prompt(params.get("name"), params.get("arguments")))
        except safety.SafetyError as exc:
            return _error(rid, -32002, str(exc))
    if method in ("shutdown", "exit"):
        return None if is_notification else _result(rid, {})
    if is_notification:
        return None
    return _error(rid, -32601, "Method not found: %s" % method)


def handle_message(raw):
    """解析一条消息（支持 batch），返回可序列化响应或 None。"""
    try:
        req = json.loads(raw)
    except (ValueError, TypeError):
        return _error(None, -32700, "Parse error")
    if isinstance(req, list):
        out = [r for r in (handle(x) for x in req) if r is not None]
        return out or None
    return handle(req)