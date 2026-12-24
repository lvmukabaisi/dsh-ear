# -*- coding: utf-8 -*-
"""dsh-ear 25 · 和声框架（写歌视角）——把「和弦时间轴」读成「级数 + 和声节奏 + 段落 + 终止式」

输入: 12_chord_probe.py 的 chords.csv（t0,t1,chord,mean_cos）
输出:
  - 调性（Krumhansl，用和弦音加权）
  - 级数进行（罗马数字，按调性）：合并连续相同和弦 → 段落表 / 出现最多的循环 / 和声节奏
  - 终止式计数：V→I（落地）、→V（悬着）等
用法: python 25_harmony_frame.py <chords.csv> [--key "D# major"] [--label x] [--outdir o] [--block 30]
"""
import argparse
import csv
import json
import os
from collections import Counter

NN = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
PC = {n: i for i, n in enumerate(NN)}
MAJ = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
MIN = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]

# 半音偏移 → 级数名（大调里）
DEG = {0: "I", 1: "bII", 2: "II", 3: "bIII", 4: "III", 5: "IV", 6: "#IV", 7: "V", 8: "bVI", 9: "VI", 10: "bVII", 11: "VII"}
# 大调音阶里的自然级数（小写用）
NAT = {0, 2, 4, 5, 7, 9, 11}


def parse_chord(s):
    s = s.strip()
    minor = s.endswith("m") and not s.endswith("maj")
    root = s[:-1] if minor else s
    if root not in PC:
        return None
    return PC[root], minor


def chord_vec(root, minor):
    v = [0.0] * 12
    v[root] += 1.0
    v[(root + (3 if minor else 4)) % 12] += 0.6
    v[(root + 7) % 12] += 0.6
    return v


def estimate_key(rows):
    """用和弦的出现时长加权（根/三/五）→ Krumhansl 24 个相关"""
    import numpy as np
    v = np.zeros(12)
    for r in rows:
        pc = parse_chord(r["chord"])
        if pc is None:
            continue
        d = r["t1"] - r["t0"]
        cv = chord_vec(*pc)
        for i in range(12):
            v[i] += cv[i] * d
    best = []
    for i in range(12):
        maj = float(np.corrcoef(v, np.roll(MAJ, i))[0, 1])
        mn = float(np.corrcoef(v, np.roll(MIN, i))[0, 1])
        best.append((maj, NN[i] + " major"))
        best.append((mn, NN[i] + " minor"))
    best.sort(reverse=True)
    return best[0][1], best[:3]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chords")
    ap.add_argument("--key", default="", help='例 "D# major" / "A minor"')
    ap.add_argument("--label", default="song")
    ap.add_argument("--outdir", default="")
    ap.add_argument("--block", type=float, default=30.0)
    a = ap.parse_args()
    rows = []
    for r in csv.DictReader(open(a.chords, encoding="utf-8")):
        try:
            rows.append({"t0": float(r["t0"]), "t1": float(r["t1"]), "chord": r["chord"].strip(),
                         "cos": float(r.get("mean_cos", 0))})
        except Exception:
            pass
    if not rows:
        print("没有和弦行")
        return
    if a.key:
        parts = a.key.split()
        tonic = PC[parts[0]]
        is_major = ("major" in a.key.lower() or "maj" in a.key.lower())
        key_txt = f"{NN[tonic]} {'major' if is_major else 'minor'}"
        key_top = [(0, key_txt)]
    else:
        key_txt, key_top = estimate_key(rows)
        tonic = PC[key_txt.split()[0]]
        is_major = "major" in key_txt

    def roman(ch):
        pc = parse_chord(ch)
        if pc is None:
            return "?"
        root, minor = pc
        d = (root - tonic) % 12
        name = DEG[d]
        if minor:
            name = name.lower() if d in NAT else name + "m"
        else:
            if d not in NAT:
                name = name + "M"
        return name

    # 合并连续相同和弦
    segs = []
    for r in rows:
        rn = roman(r["chord"])
        if segs and segs[-1]["rn"] == rn:
            segs[-1]["t1"] = r["t1"]
            segs[-1]["chords"].append(r["chord"])
        else:
            segs.append({"rn": rn, "chord": r["chord"], "t0": r["t0"], "t1": r["t1"], "chords": [r["chord"]]})
    durs = [s["t1"] - s["t0"] for s in segs]
    durs_sorted = sorted(durs)
    med = durs_sorted[len(durs_sorted) // 2]
    # 出现最多的 n 连（合并后）
    rns = [s["rn"] for s in segs]
    loops = Counter()
    for n in (4, 3):
        for i in range(len(rns) - n + 1):
            loops["–".join(rns[i:i + n])] += 1

    lines = []
    lines.append("=" * 64)
    lines.append(f"{a.label}: 调性 {key_txt}" + (("  (2nd: %s %s)" % (key_top[1][1], round(key_top[1][0], 2))) if not a.key else ""))
    lines.append(f"和弦段 {len(segs)} 段（原始 {len(rows)} 窗）；和声节奏：中位 {med:.0f}s / 均值 {sum(durs)/len(durs):.1f}s")
    lines.append("级数进行（30s 一块；相同合并）：")
    blk = a.block
    t_end = rows[-1]["t1"]
    t = 0.0
    while t < t_end:
        t2 = t + blk
        part = [s for s in segs if s["t0"] < t2 and s["t1"] > t]
        if part:
            s = " ".join(x["rn"] for x in part)
            lines.append(f"  {t:5.0f}-{t2:5.0f}: {s}")
        t = t2
    lines.append("出现最多的 4 连（合并后）：")
    for k, v in loops.most_common(6):
        lines.append(f"  {k}  ×{v}")
    # 终止式（大调看 V→I；小调看 V→i）
    tonic_sym = "I" if is_major else "i"
    v_i = sum(1 for i in range(len(rns) - 1) if rns[i] == "V" and rns[i + 1] == tonic_sym)
    to_i = sum(1 for i in range(len(rns)) if rns[i] == tonic_sym)
    end_v = sum(1 for i in range(len(rns) - 1) if rns[i + 1] == "V")
    lines.append(f"V→{tonic_sym} {v_i} 次；→V（停在属） {end_v} 次；{tonic_sym} 出现 {to_i} 次；结尾：{ ' '.join(rns[-3:]) }")
    print("\n".join(lines))
    if a.outdir:
        os.makedirs(a.outdir, exist_ok=True)
        hf = {"key": key_txt,
              "segs": [{"rn": s["rn"], "chord": s["chord"], "t0": s["t0"], "t1": s["t1"]} for s in segs]}
        # 2026-12-23：把调性置信一起存下来（听感卡要写「调性相关 0.xx / 次选」；手动指定调时没有置信）
        if not a.key and key_top:
            hf["key_conf"] = round(float(key_top[0][0]), 3)
            hf["key_top"] = [[n, round(float(c), 3)] for c, n in key_top[:3]]
        json.dump(hf, open(os.path.join(a.outdir, f"harmony_frame_{a.label}.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
