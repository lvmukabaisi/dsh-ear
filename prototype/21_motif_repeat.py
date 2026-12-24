# -*- coding: utf-8 -*-
"""dsh-ear 21 · 主题/动机重复（从音符表找「重复出现的音型」——验「主题从头到尾贯穿」）

做法：把相邻音符的音程（半音差）做成序列；取长度 n-1 的音程串（n 个音的动机）统计出现次数
     （音程串平移不变 → 换调也认）。列出重复最多的动机 + 出现时刻。
用法: python 21_motif_repeat.py <notes_v2.jsonl> [--n 4] [--top 10]
"""
import argparse
import json
from collections import defaultdict


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("notes")
    ap.add_argument("--n", type=int, default=4, help="动机含几个音")
    ap.add_argument("--top", type=int, default=10)
    a = ap.parse_args()
    ns = [json.loads(l) for l in open(a.notes, encoding="utf-8") if l.strip()]
    n = a.n
    seq = []  # (start, midi)
    for x in ns:
        seq.append((x["start"], x["midi"]))

    grams = defaultdict(list)
    for i in range(len(seq) - n + 1):
        # 相邻音之间的间隙不能太长（断句要重置）
        ok = True
        for k in range(i, i + n - 1):
            gap = seq[k + 1][0] - (seq[k][0] + (ns[k]["dur"] if k < len(ns) else 0))
            if gap > 1.0:
                ok = False
                break
        if not ok:
            continue
        ivs = tuple(seq[i + k + 1][1] - seq[i + k][1] for k in range(n - 1))
        grams[ivs].append(seq[i][0])

    repeated = [(iv, ts) for iv, ts in grams.items() if len(ts) >= 2]
    repeated.sort(key=lambda kv: (-len(kv[1]), kv[0]))
    print("=" * 60)
    print("notes", len(ns), "motif len", n, "patterns seen:", len(grams), "repeated:", len(repeated))
    print("top motifs (interval pattern in semitones -> times):")
    for iv, ts in repeated[: a.top]:
        print("  %-22s x%d  %s" % (iv, len(ts), ", ".join("%.0fs" % t for t in ts[:8])))
    # 重复音符片段总数：有多少比例的 起始位置 落在一个重复动机里
    covered = set()
    for iv, ts in repeated:
        for t in ts:
            covered.add(t)
    print("起音位置里属于重复动机的比例：%d/%d = %.2f" % (len(covered), len(seq), len(covered) / max(1, len(seq))))


if __name__ == "__main__":
    main()
