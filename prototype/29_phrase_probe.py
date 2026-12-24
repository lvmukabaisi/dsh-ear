# -*- coding: utf-8 -*-
"""dsh-ear 29 · 句法 / 呼吸（phrase probe）——「气息在哪儿断、一句多长」

想法：从 notes（起止）里，相邻音之间**空档 > 阈值**（默认 0.5s）的地方当「气口」→ 切句。
输出：句数、每句时长（中位/最长）、句数/分钟、气口中位。
用法: python 29_phrase_probe.py <notes_v2.jsonl> [--label x] [--gap 0.5]
"""
import argparse
import json
import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("notes")
    ap.add_argument("--label", default="")
    ap.add_argument("--gap", type=float, default=0.5)
    a = ap.parse_args()
    ns = [json.loads(l) for l in open(a.notes, encoding="utf-8") if l.strip()]
    if not ns:
        print("空 notes")
        return
    gaps = []
    for i in range(len(ns) - 1):
        g = ns[i + 1]["start"] - ns[i]["end"]
        if g > a.gap:
            gaps.append((i, g))
    # 切句
    phrases = []
    start = 0
    for i, g in gaps:
        phrases.append((ns[start]["start"], ns[i]["end"]))
        start = i + 1
    phrases.append((ns[start]["start"], ns[-1]["end"]))
    lens = [e - s for s, e in phrases]
    total = ns[-1]["end"] - ns[0]["start"]
    print("=" * 60)
    print(a.label or a.notes)
    print(f"  音符 {len(ns)}｜总时长 {total:.0f}s｜断句阈值 {a.gap}s")
    print(f"  句数 {len(phrases)}（{len(phrases)/(total/60):.1f} 句/分钟）")
    print(f"  句长：中位 {np.median(lens):.1f}s｜最短 {min(lens):.1f}s｜最长 {max(lens):.1f}s｜均值 {np.mean(lens):.1f}s")
    if gaps:
        gv = [g for _, g in gaps]
        print(f"  气口 {len(gv)} 个：中位 {np.median(gv):.2f}s｜最长 {max(gv):.2f}s")
    print("  前 8 句：", ", ".join("%.0f-%.0f" % p for p in phrases[:8]))


if __name__ == "__main__":
    main()
