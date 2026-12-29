#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""核心分析脚本的调用封装（走 AMPLICON_SCRIPTS_DIR）。

设计要点：
  * 不复制核心算法：窗口/聚类语义直接复用核心脚本的 parse_positions / cluster_positions；
  * 一律 subprocess.run([...], shell=False)，不拼 shell 字符串；
  * 长任务放后台线程，返回 job_id，由 get_job_status 轮询；
  * 只回传结构化摘要与产物路径，不回传原始 read。
"""
import csv
import importlib.util
import os
import subprocess
import sys
import threading
import time
import uuid

from . import safety

DEFAULTS = {"pad": 21, "cluster_gap": 42, "platform": "illumina", "threads": 4}
JOB_TIMEOUT = 3600          # 单任务硬超时（秒）
MAX_LOG_CHARS = 20000       # 回传日志上限，避免刷屏与泄露过量内容

_JOBS = {}
_LOCK = threading.Lock()


# ---------- 核心脚本定位与语义复用 ----------

def scripts_dir():
    return safety.resolve_scripts_dir()


def _load_core():
    """按需加载核心报告脚本模块（只为复用窗口/聚类函数，不执行 main）。"""
    path = os.path.join(scripts_dir(), "amplicon_focus_report.py")
    if not os.path.isfile(path):
        raise safety.SafetyError("scripts 目录下缺少 amplicon_focus_report.py")
    spec = importlib.util.spec_from_file_location("_amplicon_core", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read_ref_len(ref_path):
    """读参考 FASTA 首条序列长度（只读长度，不回传序列内容）。"""
    n, started = 0, False
    with open(ref_path, "r", encoding="utf-8-sig") as fh:
        for line in fh:
            line = line.strip()
            if line.startswith(">"):
                if started:
                    break
                started = True
                continue
            if started:
                n += len(line)
    if not started or n == 0:
        raise safety.SafetyError("参考 FASTA 无有效序列")
    return n


def discover_samples(result_dir):
    """结果目录下的样本 = 含 <sample>/<sample>.coverage.tsv 的子目录。"""
    out = []
    for name in sorted(os.listdir(result_dir)):
        p = os.path.join(result_dir, name)
        if os.path.isdir(p) and os.path.isfile(os.path.join(p, name + ".coverage.tsv")):
            out.append(name)
    return out


# ---------- plan_focus ----------

def plan_focus(result, ref, pos, pad=None, cluster_gap=None, start=None, end=None):
    """只读预演：算出聚焦窗口、编辑簇、样本清单与将要产出的文件，不跑分析。"""
    pad = DEFAULTS["pad"] if pad is None else safety.validate_pad(pad)
    gap = DEFAULTS["cluster_gap"] if cluster_gap is None else safety.validate_cluster_gap(cluster_gap)
    positions = safety.validate_pos(pos)
    result_d = safety.resolve_path(result, kind="dir")
    ref_f = safety.resolve_path(ref, kind="file")
    ref_len = read_ref_len(ref_f)

    over = [p for p in positions if p > ref_len]
    if over:
        raise safety.SafetyError(
            "pos 超出参考序列长度 %d（越界位点数 %d）" % (ref_len, len(over)))

    explicit = start is not None and end is not None
    if explicit:
        s = safety.validate_int("start", start, 1, ref_len)
        e = safety.validate_int("end", end, 1, ref_len)
        if s > e:
            raise safety.SafetyError("start 不得大于 end")
    else:
        s = max(1, min(positions) - pad)
        e = min(ref_len, max(positions) + pad)

    core = _load_core()
    clusters = core.cluster_positions(positions, gap)
    multi = len(clusters) > 1 and not explicit
    samples = discover_samples(result_d)

    sections = []
    for k, cl in enumerate(clusters, 1):
        a = max(1, min(cl) - pad)
        b = min(ref_len, max(cl) + pad)
        sections.append({"cluster": k, "positions": cl, "start": a, "end": b,
                         "n_sites": b - a + 1})

    outdir = os.path.join(result_d, "focus")
    planned = ["index.html"]
    for smp in samples:
        if multi:
            planned += ["%s.focus.c%d.html" % (smp, k) for k in range(1, len(clusters) + 1)]
            planned += ["%s.focus.c%d.tsv" % (smp, k) for k in range(1, len(clusters) + 1)]
            planned += ["%s.focus.tsv" % smp]
        else:
            planned += ["%s.focus.html" % smp, "%s.focus.tsv" % smp]

    return {
        "result_dir": result_d,
        "ref": ref_f,
        "ref_len": ref_len,
        "positions": positions,
        "pad": pad,
        "cluster_gap": gap,
        "region": {"start": s, "end": e, "n_sites": e - s + 1,
                   "explicit": explicit},
        "clusters": sections,
        "multi_sections": multi,
        "samples": samples,
        "n_samples": len(samples),
        "outdir": outdir,
        "planned_outputs": planned,
        "notes": [
            "窗口按 pos±pad 推导；显式给 start/end 时以其为准，且不再分节。",
            "多个相距 >cluster_gap 的位点会拆成多份分节报告并生成导航页。",
            "本工具只读预演，不写任何文件。",
        ],
    }


# ---------- 后台任务 ----------

def _new_job(cmd, meta):
    jid = uuid.uuid4().hex[:12]
    with _LOCK:
        _JOBS[jid] = {"job_id": jid, "state": "running", "started_at": time.time(),
                      "finished_at": None, "returncode": None, "log": "",
                      "meta": meta, "cmd_display": _display_cmd(cmd)}
    return jid


def _child_env():
    """子进程环境：剔除 HTTP 网关令牌，避免传给核心脚本及其下游。"""
    env = os.environ.copy()
    env.pop(safety.ENV_TOKEN, None)
    return env


def _display_cmd(cmd):
    """展示用命令（保留结构，便于复现；不含 shell 拼接与本机路径）。"""
    return [os.path.basename(cmd[0])] + [safety.redact_text(x) for x in cmd[1:]]


def _run_worker(jid, cmd, cwd):
    try:
        p = subprocess.run(cmd, cwd=cwd, shell=False, env=_child_env(),
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=JOB_TIMEOUT)
        log = (p.stdout or "") + (p.stderr or "")
        state = "succeeded" if p.returncode == 0 else "failed"
        rc = p.returncode
    except subprocess.TimeoutExpired:
        log, state, rc = "任务超时（%d 秒）被终止" % JOB_TIMEOUT, "timeout", None
    except Exception as exc:                       # noqa: BLE001
        log, state, rc = "启动失败：%s" % safety.redact_text(exc), "failed", None
    with _LOCK:
        j = _JOBS.get(jid)
        if j:
            j.update(state=state, returncode=rc, finished_at=time.time(),
                     log=log[-MAX_LOG_CHARS:])


def _spawn(cmd, meta, cwd):
    jid = _new_job(cmd, meta)
    t = threading.Thread(target=_run_worker, args=(jid, cmd, cwd), daemon=True)
    t.start()
    return jid


def get_job_status(job_id):
    with _LOCK:
        j = _JOBS.get(str(job_id))
        if not j:
            raise safety.SafetyError("未知 job_id")
        out = {k: v for k, v in j.items() if k != "log"}
        out["log_tail"] = safety.redact_text(j["log"][-4000:])
        out["elapsed_sec"] = round((j["finished_at"] or time.time()) - j["started_at"], 2)
        return out


def list_jobs():
    with _LOCK:
        return [{k: j[k] for k in ("job_id", "state", "returncode", "meta")}
                for j in _JOBS.values()]


# ---------- run_focus_report ----------

def run_focus_report(result, ref, pos, pad=None, cluster_gap=None,
                     start=None, end=None, outdir=None, threads=None,
                     platform=None, qc=None, wait=False):
    """跑聚焦报告（只跑 focus_report 模块，不做比对）。返回 job_id。"""
    plan = plan_focus(result, ref, pos, pad=pad, cluster_gap=cluster_gap,
                      start=start, end=end)
    if plan["n_samples"] == 0:
        raise safety.SafetyError(
            "结果目录下未发现样本（需 <sample>/<sample>.coverage.tsv）")
    sd = scripts_dir()
    out_d = (safety.resolve_path(outdir, must_exist=False, kind="any")
             if outdir else plan["outdir"])

    cmd = [sys.executable, os.path.join(sd, "pipeline.py"),
           "--only", "focus_report",
           "--result", plan["result_dir"],
           "--ref", plan["ref"],
           "--pos", ",".join(str(p) for p in plan["positions"]),
           "--pad", str(plan["pad"]),
           "--cluster-gap", str(plan["cluster_gap"]),
           "--outdir", out_d]
    if plan["region"]["explicit"]:
        cmd += ["--start", str(plan["region"]["start"]),
                "--end", str(plan["region"]["end"])]
    if threads is not None:
        cmd += ["--threads", str(safety.validate_threads(threads))]
    if platform is not None:
        cmd += ["--platform", safety.validate_platform(platform)]
    if qc is not None:
        cmd += ["--qc", safety.validate_qc(qc)]

    meta = {"tool": "run_focus_report", "n_samples": plan["n_samples"],
            "region": plan["region"], "multi_sections": plan["multi_sections"],
            "outdir": out_d}
    jid = _spawn(cmd, meta, cwd=sd)
    if wait:
        deadline = time.time() + JOB_TIMEOUT
        while time.time() < deadline:
            st = get_job_status(jid)
            if st["state"] != "running":
                return st
            time.sleep(0.2)
    return get_job_status(jid)


# ---------- get_report_summary ----------

def _read_tsv(path, limit=None):
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))
    return rows if limit is None else rows[:limit]


def get_report_summary(outdir, top=5, include_positions=False):
    """读报告产物与统计摘要。只回传结构化数字与路径，不回传原始 read。"""
    d = safety.resolve_path(outdir, kind="dir")
    top = safety.validate_int("top", top, 1, 100)
    index = os.path.join(d, "index.html")
    files = sorted(os.listdir(d))
    html = [f for f in files if f.endswith(".html")]
    tsv = [f for f in files if f.endswith(".tsv")]

    mapping = []
    summary_tsv = os.path.join(os.path.dirname(d), "summary.tsv")
    if os.path.isfile(summary_tsv):
        for r in _read_tsv(summary_tsv):
            mapping.append({k: r.get(k, "") for k in
                            ("sample", "total_reads", "mapped", "valid",
                             "valid_pct", "mean_depth", "snv", "ins", "del")})

    # 各样本聚焦 TSV：统计非参考占比最高的位点（口径 count/depth）
    hot = []
    for f in tsv:
        if not f.endswith(".focus.tsv"):
            continue
        sample = f[:-len(".focus.tsv")]
        rows = _read_tsv(os.path.join(d, f))
        best = None
        for r in rows:
            try:
                depth = float(r.get("depth") or 0)
                ref = (r.get("ref") or "").upper()
                if depth <= 0 or ref not in ("A", "C", "G", "T"):
                    continue
                nonref = sum(float(r.get(b) or 0) for b in ("A", "C", "G", "T")
                             if b != ref)
                pct = nonref / depth * 100.0
            except (TypeError, ValueError):
                continue
            cand = {"sample": sample, "pos": int(r["pos"]), "ref": ref,
                    "depth": int(depth), "nonref_pct": round(pct, 4)}
            if best is None or cand["nonref_pct"] > best["nonref_pct"]:
                best = cand
        if best:
            hot.append(best)
    hot.sort(key=lambda x: -x["nonref_pct"])

    res = {
        "outdir": d,
        "index_html": index if os.path.isfile(index) else None,
        "n_html": len(html),
        "n_tsv": len(tsv),
        "html_files": html,
        "tsv_files": tsv,
        "mapping_stats": mapping,
        "top_nonref_sites": hot[:top],
        "metric_definition": {
            "count": "覆盖该参考坐标的 read 中、在该对齐点测得对应碱基的条数",
            "depth": "A+C+G+T+N 之和；del/ins 单独统计，不进碱基分母",
            "nonref_pct": "非参考碱基 count 之和 / depth × 100",
            "noise_line": "0.1% 为 depth≈1000 时 1 read 的量级提示，非逐样本统计判定线",
        },
    }
    if include_positions and hot:
        f = hot[0]["sample"] + ".focus.tsv"
        res["hottest_sample_rows"] = _read_tsv(os.path.join(d, f), limit=200)
    return res


def get_capabilities():
    """自检：核心脚本是否就位、白名单是否配置、可用模块清单。"""
    info = {"scripts_dir_configured": bool(os.environ.get(safety.ENV_SCRIPTS)),
            "roots_configured": bool(os.environ.get(safety.ENV_ROOTS)),
            "n_roots": 0, "modules": [], "defaults": dict(DEFAULTS)}
    try:
        info["n_roots"] = len(safety.parse_roots())
    except safety.SafetyError as exc:
        info["roots_error"] = safety.redact_text(str(exc))
    try:
        sd = scripts_dir()
        info["scripts_dir"] = sd
        p = subprocess.run([sys.executable, os.path.join(sd, "pipeline.py"), "--list"],
                           cwd=sd, shell=False, env=_child_env(),
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=60)
        info["modules_raw"] = safety.redact_text((p.stdout or "").strip()[-2000:])
        reg = os.path.join(sd, "modules.json")
        if os.path.isfile(reg):
            import json
            with open(reg, encoding="utf-8") as fh:
                info["modules"] = [{"id": m.get("id"),
                                    "desc": safety.redact_text(m.get("desc", "")),
                                    "enabled": bool(m.get("enabled", True))}
                                   for m in json.load(fh).get("modules", [])]
    except safety.SafetyError as exc:
        info["scripts_error"] = safety.redact_text(str(exc))
    except Exception as exc:                       # noqa: BLE001
        info["scripts_error"] = safety.redact_text(str(exc))
    return info