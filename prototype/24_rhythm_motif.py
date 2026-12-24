# -*- coding: utf-8 -*-
"""dsh-ear 24 · 节奏动机（写歌视角）——从鼓轨里找「反复出现的小节型」

做法：鼓轨 → 拍点（librosa.beat）→ 每拍切 4 格（16 分音符）→ 每格看三个频带有没有「敲」：
      kick 30–120Hz、snare 200–800 + 2–5k（取大者归一）、hat 6–12k。
      每个小节（4 拍 × 4 格 = 16 格）写成 3 行 0/1 字符串（k/s/h），统计出现次数最多的「小节型」。
注意：频带分 kick/snare/hat 是**粗的**；没有用鼓件分离模型。
用法: python 24_rhythm_motif.py <drums.wav> [--label x] [--outdir o] [--beats-per-bar 4]
"""
import argparse
import csv
import json
import os

import numpy as np
import librosa


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("drums")
    ap.add_argument("--label", default="song")
    ap.add_argument("--outdir", default="")
    ap.add_argument("--beats-per-bar", type=int, default=4, dest="bpb")
    a = ap.parse_args()

    y, sr = librosa.load(a.drums, sr=22050, mono=True)
    hop = 512
    tempo, beats = librosa.beat.beat_track(y=y, sr=sr, hop_length=hop)
    tempo = float(np.atleast_1d(tempo)[0])
    bt = librosa.frames_to_time(beats, sr=sr, hop_length=hop)

    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=hop))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=2048)
    et = librosa.frames_to_time(np.arange(S.shape[1]), sr=sr, hop_length=hop)

    def band(lo, hi):
        return S[(freqs >= lo) & (freqs < hi)].sum(axis=0)

    kick = band(30, 120)
    snare = np.maximum(band(200, 800), band(2000, 5000))
    hat = band(6000, 12000)
    bands = {"k": kick, "s": snare, "h": hat}

    # 每拍 4 格；用拍点之间的时间等分
    if len(bt) < 8:
        print("拍点太少，放弃")
        return
    slot_t = []
    for i in range(len(bt) - 1):
        a0, a1 = bt[i], bt[i + 1]
        for k in range(4):
            slot_t.append((a0 + (a1 - a0) * k / 4.0, a0 + (a1 - a0) * (k + 1) / 4.0))

    # 每格每带：平均能量
    eng = {b: [] for b in bands}
    for b, e in bands.items():
        for t0, t1 in slot_t:
            m = (et >= t0) & (et < t1)
            eng[b].append(float(e[m].mean()) if m.any() else 0.0)

    # 每带阈值：该带能量的 90 分位 × 0.35
    pat = {}
    for b in bands:
        v = np.array(eng[b])
        thr = np.percentile(v, 90) * 0.35 if len(v) else 0
        pat[b] = (v > thr).astype(int)

    slots_per_bar = 4 * a.bpb
    nbar = len(slot_t) // slots_per_bar
    bars = []
    for i in range(nbar):
        seg = slice(i * slots_per_bar, (i + 1) * slots_per_bar)
        code = "".join("".join(str(pat[b][seg][j]) for j in range(slots_per_bar)) for b in ("k", "s", "h"))
        bars.append({"bar": i + 1, "t0": round(slot_t[i * slots_per_bar][0], 1), "code": code})
    from collections import Counter
    c = Counter(b["code"] for b in bars)
    top = c.most_common(5)
    lines = []
    lines.append("=" * 60)
    lines.append(f"{a.label}: tempo {tempo:.1f} BPM, beats {len(bt)}, bars {nbar} (每小节 {a.bpb} 拍)")
    lines.append("小节型（k/s/h 各 16 格，0/1）出现最多：")
    for code, n in top:
        when = [str(b["bar"]) for b in bars if b["code"] == code][:6]
        lines.append(f"  x{n}  k={code[:slots_per_bar]} s={code[slots_per_bar:2*slots_per_bar]} h={code[2*slots_per_bar:]}   小节 {','.join(when)}")
    cov = sum(n for _, n in top) / max(1, len(bars))
    lines.append(f"前 5 个型覆盖：{cov*100:.0f}% 的小节")
    # 每小节 rms（给「哪一段鼓密」）
    rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=hop)[0]
    rb = []
    for i in range(nbar):
        t0 = slot_t[i * slots_per_bar][0]
        t1 = slot_t[min(len(slot_t) - 1, (i + 1) * slots_per_bar - 1)][1]
        m = (et[:len(rms)] >= t0) & (et[:len(rms)] < t1)
        rb.append(20 * np.log10(float(rms[:len(et)][m].mean()) + 1e-12) if m.any() else -99)
    print("\n".join(lines))
    for i in range(0, nbar, 2):
        seg = bars[i:i + 2]
        print("  %4.0fs | %s | %s  (rms %.1f)" % (seg[0]["t0"], seg[0]["code"], seg[1]["code"] if len(seg) > 1 else "", rb[i]))
    if a.outdir:
        os.makedirs(a.outdir, exist_ok=True)
        json.dump({"tempo": tempo, "bars": bars, "top": [[c, n] for c, n in top]},
                  open(os.path.join(a.outdir, f"rhythm_motif_{a.label}.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        with open(os.path.join(a.outdir, f"rhythm_motif_{a.label}.csv"), "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["bar", "t0", "pattern", "rms_db"])
            for i, b in enumerate(bars):
                w.writerow([b["bar"], b["t0"], b["code"], round(rb[i], 1)])
        print("->", os.path.join(a.outdir, f"rhythm_motif_{a.label}.csv"))


if __name__ == "__main__":
    main()
