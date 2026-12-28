#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成纯合成测试夹具（不含任何真实测序数据）。

产出：
  <root>/ref/synthetic.fa                 合成参考序列（确定性伪随机）
  <root>/result/<sample>/<sample>.coverage.tsv
  <root>/result/summary.tsv

样本名一律 SYN01/SYN02…，位点与计数由固定种子生成，可复现、无生物学含义。
"""
import csv
import os
import random

# 核心脚本的碱基列契约含 N：coverage.tsv 必须有 A/C/G/T/N 五列
BASES = ("A", "C", "G", "T", "N")
ACGT = ("A", "C", "G", "T")
REF_LEN = 1200
SAMPLES = ("SYN01", "SYN02", "SYN03")
SEED = 20261228


def make_ref():
    rnd = random.Random(SEED)
    return "".join(rnd.choice(ACGT) for _ in range(REF_LEN))


def write_fasta(root, seq):
    d = os.path.join(root, "ref")
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, "synthetic.fa")
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(">synthetic_ref\n")
        for i in range(0, len(seq), 60):
            fh.write(seq[i:i + 60] + "\n")
    return p


def write_coverage(root, seq):
    res = os.path.join(root, "result")
    os.makedirs(res, exist_ok=True)
    rnd = random.Random(SEED + 1)
    for si, s in enumerate(SAMPLES):
        d = os.path.join(res, s)
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, s + ".coverage.tsv")
        with open(p, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh, delimiter="\t")
            w.writerow(["pos", "ref", "depth"] + list(BASES) +
                       ["pct_" + b for b in BASES] +
                       ["del", "ins", "pct_del", "pct_ins"])
            for pos in range(1, REF_LEN + 1):
                ref = seq[pos - 1]
                depth = 800 + rnd.randint(0, 400)
                # 合成热点：799 附近给一点非参考信号，量级仍在 1% 内
                bump = 0.008 if abs(pos - 799) <= 2 else 0.0008
                nonref = int(depth * bump * (1 + 0.2 * si))
                counts = {b: 0 for b in BASES}
                counts[ref] = depth - nonref
                others = [b for b in ACGT if b != ref]
                for k, b in enumerate(others):
                    counts[b] = nonref // 3 + (1 if k < nonref % 3 else 0)
                counts["N"] = 0
                dele = rnd.randint(0, 3)
                ins = rnd.randint(0, 2)
                row = [pos, ref, depth] + [counts[b] for b in BASES]
                row += [round(counts[b] / depth * 100, 4) for b in BASES]
                row += [dele, ins, round(dele / depth * 100, 4),
                        round(ins / depth * 100, 4)]
                w.writerow(row)
    # summary.tsv（mapping/QC 统计，全部合成）
    with open(os.path.join(res, "summary.tsv"), "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh, delimiter="\t")
        w.writerow(["sample", "total_reads", "mapped", "valid", "valid_pct",
                    "mean_depth", "snv", "ins", "del"])
        for si, s in enumerate(SAMPLES):
            total = 10000 + si * 1000
            mapped = total - 100
            valid = mapped - 50
            w.writerow([s, total, mapped, valid,
                        round(valid / total * 100, 2), 900 + si * 10, 3, 2, 1])
    return res


def build(root):
    os.makedirs(root, exist_ok=True)
    seq = make_ref()
    ref = write_fasta(root, seq)
    res = write_coverage(root, seq)
    return {"root": root, "ref": ref, "result": res,
            "ref_len": REF_LEN, "samples": list(SAMPLES)}


if __name__ == "__main__":
    import sys
    target = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "_fixture")
    info = build(target)
    print("[ok] 合成夹具已生成")
    for k, v in info.items():
        print("  %-8s %s" % (k, v))