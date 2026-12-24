# -*- coding: utf-8 -*-
"""dsh-ear prototype 12 · 和声（和弦）探针：chroma → 24 个三和弦模板 → 和弦时间轴

用法: python 12_chord_probe.py <wav> <outdir> [--win 2]
产出: chords.csv（每 win 秒一行：time, chord, cos）
输出里另给：调性猜测（Krumhansl 大小调相关）、和弦变化次数/分钟（换和弦频率→可当"和声活动度"）
"""
import os
import argparse
import numpy as np
import librosa

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def triad_templates():
    t = {}
    for i, n in enumerate(NOTE_NAMES):
        maj = np.zeros(12); maj[[i, (i + 4) % 12, (i + 7) % 12]] = [1, 1, 1]
        mn = np.zeros(12); mn[[i, (i + 3) % 12, (i + 7) % 12]] = [1, 1, 1]
        t[n] = maj / np.linalg.norm(maj)
        t[n + "m"] = mn / np.linalg.norm(mn)
    return t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("outdir")
    ap.add_argument("--win", type=float, default=2.0)
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    y, sr = librosa.load(a.wav, sr=22050, mono=True)
    dur = len(y) / sr
    hop = 512
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=hop, n_chroma=12)
    t = librosa.frames_to_time(np.arange(chroma.shape[1]), sr=sr, hop_length=hop)
    T = triad_templates()

    # 调性
    cm = chroma.mean(axis=1)
    majp = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
    mnp = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
    cand = []
    for i in range(12):
        cand.append((float(np.corrcoef(np.roll(majp, i), cm)[0, 1]), NOTE_NAMES[i] + " major"))
        cand.append((float(np.corrcoef(np.roll(mnp, i), cm)[0, 1]), NOTE_NAMES[i] + " minor"))
    cand.sort(reverse=True)
    print("key guess:", cand[0][1], round(cand[0][0], 3), "| 2nd:", cand[1][1], round(cand[1][0], 3))

    rows = []
    for s in np.arange(0, dur, a.win):
        e = min(dur, s + a.win)
        sel = (t >= s) & (t < e)
        if not sel.any():
            continue
        v = chroma[:, sel].mean(axis=1)
        nv = v / (np.linalg.norm(v) + 1e-12)
        best = None
        for name, tpl in T.items():
            c = float(np.dot(nv, tpl))
            if best is None or c > best[1]:
                best = (name, c)
        rows.append((round(float(s), 1), best[0], round(best[1], 3), [round(float(x), 2) for x in v]))

    # 合并相邻同和弦
    segs = []
    for tt, ch, c, _ in rows:
        if segs and segs[-1][1] == ch:
            segs[-1][2] = round(tt + a.win, 1)
            segs[-1][3].append(c)
        else:
            segs.append([tt, ch, round(tt + a.win, 1), [c]])
    print(f"chords: {len(segs)} segs over {dur:.0f}s → {len(segs)/(dur/60):.1f} changes/min")
    for s0, ch, s1, cs in segs:
        print(f"{s0:6.1f}-{s1:6.1f}  {ch:<4} cos {np.mean(cs):.2f}")

    with open(os.path.join(a.outdir, "chords.csv"), "w", encoding="utf-8") as fh:
        fh.write("t0,t1,chord,mean_cos\n")
        for s0, ch, s1, cs in segs:
            fh.write(f"{s0},{s1},{ch},{np.mean(cs):.3f}\n")
    print("key:", cand[0][1], "->", a.outdir)


if __name__ == "__main__":
    main()
