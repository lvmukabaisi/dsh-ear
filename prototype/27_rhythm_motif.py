# -*- coding: utf-8 -*-
"""dsh-ear 27 · 节奏动机（试到第 4 个法子，这个管用）

前 3 个法子都失败：按小节对 16 分格（54 小节 50 种型）、按小节相似度聚类（全是满分）、全鼓型阈值（一堆全 0）。
**第 4 个：不看小节——看「起音间隔」的音型（IOI n-gram）。**

做法：鼓轨 → onset 时间 → 相邻起音的间隔 IOI（换算成「拍」，四舍五入到 1/4 拍）→
      取 3 个 IOI 一串（= 4 个起音）统计出现次数。**不管小节线在哪边**，所以不怕拍点相位错。
用法: python 27_rhythm_motif.py <drums.wav> [--label x] [--outdir o] [--n 3]
"""
import argparse
import csv
import json
import os
from collections import Counter

import numpy as np
import librosa


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("drums")
    ap.add_argument("--label", default="song")
    ap.add_argument("--outdir", default="")
    ap.add_argument("--n", type=int, default=3, help="几个 IOI 一串（4 个起音）")
    a = ap.parse_args()
    y, sr = librosa.load(a.drums, sr=22050, mono=True)
    hop = 256
    oenv = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop)
    tempo, beats = librosa.beat.beat_track(onset_envelope=oenv, sr=sr, hop_length=hop)
    bpm = float(np.atleast_1d(tempo)[0])
    bp = 60.0 / bpm
    on = librosa.onset.onset_detect(onset_envelope=oenv, sr=sr, hop_length=hop, units="time")
    ioi = np.diff(on) / bp
    keep = (ioi > 0.05) & (ioi <= 2.0)
    q = np.round(ioi[keep] * 4) / 4
    grams = Counter()
    where = {}
    for i in range(len(q) - a.n + 1):
        k = tuple(q[i:i + a.n])
        grams[k] += 1
        where.setdefault(k, []).append(round(float(on[i]), 1))
    top = grams.most_common(8)
    lines = ["=" * 60]
    lines.append(f"{a.label}: tempo {bpm:.1f} BPM｜onsets {len(on)}｜IOI 音型 {len(grams)} 种（{a.n} 连）")
    lines.append("出现最多（拍，1/4 拍一格）：")
    for k, c in top:
        lines.append("  %-22s ×%-4d  e.g. %s" % (" ".join("%g" % x for x in k), c,
                                                     ", ".join("%.0fs" % t for t in where[k][:6])))
    cov = sum(c for _, c in top[:2]) / max(1, sum(grams.values()))
    lines.append(f"头两个型覆盖 {cov*100:.0f}% 的 {a.n} 连")
    print("\n".join(lines))
    if a.outdir:
        os.makedirs(a.outdir, exist_ok=True)
        json.dump({"tempo": bpm, "onsets": len(on), "top": [[list(map(float, k)), c] for k, c in top]},
                  open(os.path.join(a.outdir, f"rhythm_motif_{a.label}.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
