#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""路径白名单与参数校验。零第三方依赖。

安全边界：
  * 所有对外暴露的路径必须落在 AMPLICON_MCP_ROOTS 声明的根目录内；
  * 拒绝 `..` 逃逸、软链逃逸、UNC / 设备路径；
  * 未配置白名单时一律拒绝（fail-closed），不做「默认放行当前目录」这类宽松兜底；
  * 只做校验与解析，不做任何文件写入。
"""
import os
import re

ENV_ROOTS = "AMPLICON_MCP_ROOTS"
ENV_SCRIPTS = "AMPLICON_SCRIPTS_DIR"
ENV_TOKEN = "AMPLICON_MCP_TOKEN"

# 数据/结果文件后缀：读回摘要时只允许这些，避免把任意本机文件当报告回传
READABLE_SUFFIX = (".tsv", ".txt", ".html", ".json")
# 明确禁止作为 resource 读取的本地敏感文件
DENY_NAMES = (".privacy_signatures.json",)


class SafetyError(ValueError):
    """路径或参数不合法。消息面向调用方，不含本机敏感内容。"""


def _has_traversal(raw):
    """原始字符串里是否含显式 .. 段或 UNC/设备前缀。"""
    s = str(raw).replace("\\", "/")
    if s.startswith("//") or s.startswith("/?/"):
        return True
    if re.match(r"^[A-Za-z]:/?\?/", s):          # \\?\ 设备路径
        return True
    return any(part == ".." for part in s.split("/"))


def parse_roots(value=None):
    """解析白名单。os.pathsep 分隔（Windows ';'，POSIX ':'），也容忍逗号。

    返回规范化后的绝对路径列表；未配置或全为空白时返回 []（调用方据此拒绝）。
    """
    raw = os.environ.get(ENV_ROOTS, "") if value is None else value
    if not raw or not str(raw).strip():
        return []
    parts = re.split(r"[;,\n]|" + re.escape(os.pathsep), str(raw))
    out = []
    for p in parts:
        p = p.strip().strip('"').strip("'")
        if not p:
            continue
        if _has_traversal(p):
            raise SafetyError("白名单根目录不得含 .. 或 UNC/设备路径")
        out.append(os.path.normcase(os.path.realpath(os.path.abspath(p))))
    return out


def _within(path, root):
    """path 是否位于 root 之内（含等于 root）。按路径段比较，避免前缀误判。"""
    p, r = os.path.normcase(path), os.path.normcase(root)
    if p == r:
        return True
    return p.startswith(r.rstrip(os.sep) + os.sep)


def resolve_path(raw, roots=None, must_exist=True, kind="any"):
    """把调用方给的路径解析为白名单内的真实绝对路径。

    kind: 'any' | 'file' | 'dir'
    realpath 后再判定归属，因此软链指向白名单外会被拒绝。
    """
    if raw is None or not str(raw).strip():
        raise SafetyError("路径为空")
    raw = str(raw).strip().strip('"').strip("'")
    if _has_traversal(raw):
        raise SafetyError("路径不得含 .. 段或 UNC/设备路径")
    rs = parse_roots() if roots is None else roots
    if not rs:
        raise SafetyError(
            "未配置 %s 白名单，拒绝访问任何路径。"
            "请在客户端 env 里设置允许的数据根目录（多个用 %s 分隔）"
            % (ENV_ROOTS, os.pathsep))
    abs_p = os.path.abspath(raw)
    real = os.path.normcase(os.path.realpath(abs_p))
    if not any(_within(real, r) for r in rs):
        raise SafetyError("路径不在允许的数据根目录内（含软链指向外部的情况）")
    if must_exist and not os.path.exists(real):
        raise SafetyError("路径不存在")
    if kind == "file" and must_exist and not os.path.isfile(real):
        raise SafetyError("需要文件，实际不是文件")
    if kind == "dir" and must_exist and not os.path.isdir(real):
        raise SafetyError("需要目录，实际不是目录")
    return real


def resolve_readable(raw, roots=None):
    """只读回传用：限制后缀、拒绝敏感文件名。"""
    p = resolve_path(raw, roots=roots, must_exist=True, kind="file")
    base = os.path.basename(p).lower()
    if base in DENY_NAMES:
        raise SafetyError("该文件属本地敏感配置，不允许回传")
    if not base.endswith(READABLE_SUFFIX):
        raise SafetyError("只允许读取 %s 类文本产物" % "/".join(READABLE_SUFFIX))
    return p


def resolve_scripts_dir(value=None):
    """定位核心脚本目录（AMPLICON_SCRIPTS_DIR）。

    该目录是已安装插件的只读代码目录，不受数据白名单约束，
    但必须真实存在且含 pipeline.py，避免执行任意路径下的脚本。
    """
    raw = os.environ.get(ENV_SCRIPTS, "") if value is None else value
    if not raw or not str(raw).strip():
        raise SafetyError(
            "未配置 %s。请指向已安装扩增子插件的 scripts 目录"
            "（内含 pipeline.py）" % ENV_SCRIPTS)
    raw = str(raw).strip().strip('"').strip("'")
    if _has_traversal(raw):
        raise SafetyError("%s 不得含 .. 或 UNC/设备路径" % ENV_SCRIPTS)
    d = os.path.realpath(os.path.abspath(raw))
    if not os.path.isdir(d):
        raise SafetyError("%s 指向的目录不存在" % ENV_SCRIPTS)
    if not os.path.isfile(os.path.join(d, "pipeline.py")):
        raise SafetyError("%s 下未找到 pipeline.py，请确认指向 scripts 目录" % ENV_SCRIPTS)
    return d


# ---------- 参数校验 ----------

POS_SPEC = re.compile(r"^\d+(?:-\d+)?(?:\s*,\s*\d+(?:-\d+)?)*$")
MAX_POSITIONS = 5000        # 防止 a-b 展开出天量位点
MAX_PAD = 5000
MAX_CLUSTER_GAP = 100000


def validate_pos(spec):
    """校验 --pos 规格并返回展开后的排序去重位点列表。"""
    s = str(spec).strip()
    if not s or not POS_SPEC.match(s):
        raise SafetyError("pos 格式非法：应为 '799' / '799,818' / '795-805,818'")
    out = []
    for part in s.split(","):
        part = part.strip()
        if "-" in part:
            a, b = (int(x) for x in part.split("-", 1))
            if a < 1 or b < a:
                raise SafetyError("pos 区间非法：起点须 ≥1 且不大于终点")
            if b - a + 1 > MAX_POSITIONS:
                raise SafetyError("pos 区间过大（上限 %d 个位点）" % MAX_POSITIONS)
            out.extend(range(a, b + 1))
        else:
            v = int(part)
            if v < 1:
                raise SafetyError("pos 须为 1-based 正整数")
            out.append(v)
    out = sorted(set(out))
    if len(out) > MAX_POSITIONS:
        raise SafetyError("pos 展开后位点过多（上限 %d）" % MAX_POSITIONS)
    return out


def validate_int(name, value, lo, hi):
    try:
        v = int(value)
    except (TypeError, ValueError):
        raise SafetyError("%s 须为整数" % name)
    if not lo <= v <= hi:
        raise SafetyError("%s 超出范围 [%d, %d]" % (name, lo, hi))
    return v


def validate_pad(v):
    return validate_int("pad", v, 1, MAX_PAD)


def validate_cluster_gap(v):
    return validate_int("cluster_gap", v, 0, MAX_CLUSTER_GAP)


def validate_threads(v):
    return validate_int("threads", v, 1, 64)


PLATFORMS = ("illumina", "ont", "pacbio", "bgi", "element")


def validate_platform(v):
    s = str(v).strip().lower()
    if s not in PLATFORMS:
        raise SafetyError("platform 须为 %s 之一" % "/".join(PLATFORMS))
    return s


# qc 串形如 min_len=150,mapq=20,bq=10,aln_frac=0.5,softclip=0.5
QC_KEY = re.compile(r"^[a-z_][a-z0-9_]*$")
QC_VAL = re.compile(r"^[0-9]+(?:\.[0-9]+)?$")


def validate_qc(v):
    s = str(v).strip()
    if not s:
        raise SafetyError("qc 不能为空")
    for item in s.split(","):
        item = item.strip()
        if not item:
            continue
        if "=" not in item:
            raise SafetyError("qc 项须为 KEY=VALUE")
        k, val = item.split("=", 1)
        if not QC_KEY.match(k.strip()) or not QC_VAL.match(val.strip()):
            raise SafetyError("qc 项含非法键或值（仅允许字母数字下划线与数值）")
    return s


def bind_host_ok(host):
    """HTTP 网关只允许 loopback，禁止 0.0.0.0 / 公网绑定。"""
    h = str(host).strip().lower()
    return h in ("127.0.0.1", "localhost", "::1")


# ---------- 回传文本脱敏 ----------
# 日志尾部、展示命令与异常原文可能带本机路径/凭据/邮箱；
# 客户端若为云端 LLM，这些内容会随工具回包离开本机，故在协议出口统一净化。

_SECRET_PAT = re.compile(
    r"\b(?:gh[pousr]_[A-Za-z0-9]{16,}|github_pat_[A-Za-z0-9_]{16,}"
    r"|pypi-[A-Za-z0-9_-]{16,}|sk-[A-Za-z0-9]{16,})\b")
_EMAIL_PAT = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_WIN_PATH_PAT = re.compile(
    r"(?<![A-Za-z0-9_.-])[A-Za-z]" + r":[/\\][^\s\"'<>|\]\},;]+")
_POSIX_PATH_PAT = re.compile(
    r"(?<![A-Za-z0-9_.:/-])/(?:[A-Za-z0-9_.-]+/)+[A-Za-z0-9_.-]+")


def _known_path_patterns():
    """白名单根目录与脚本目录的整串匹配（兼容含空格路径与两种斜杠）。"""
    raws = []
    try:
        raws.extend(parse_roots())
    except SafetyError:
        pass
    sc = os.environ.get(ENV_SCRIPTS, "")
    if sc and sc.strip():
        try:
            raws.append(os.path.normcase(os.path.realpath(os.path.abspath(sc.strip()))))
        except OSError:
            pass
    flags = re.IGNORECASE if os.name == "nt" else 0
    out = []
    for p in sorted({str(x) for x in raws if x}, key=len, reverse=True):
        sep = r"[/\\]"
        esc = re.escape(p).replace(r"\\", sep).replace("/", sep)
        out.append(re.compile(esc, flags))
    return out


def redact_text(text):
    """净化对外回传的自由文本，替换绝对路径、已知根目录、凭据与邮箱。"""
    s = str(text)
    s = _SECRET_PAT.sub("<SECRET>", s)
    tok = os.environ.get(ENV_TOKEN, "")
    if tok and len(tok) >= 6:
        s = s.replace(tok, "<SECRET>")
    s = _EMAIL_PAT.sub("<EMAIL>", s)
    for pat in _known_path_patterns():
        s = pat.sub("<ROOT>", s)
    s = _WIN_PATH_PAT.sub("<PATH>", s)
    s = _POSIX_PATH_PAT.sub("<PATH>", s)
    return s
