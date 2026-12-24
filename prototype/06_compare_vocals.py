# -*- coding: utf-8 -*-
"""dsh-ear prototype 06 · 对比两份人声分离：UVR5 HP5 vs MSST BS-RoFormer PolarFormer
用「已知没人声的窗口」比漏音（leakage）。

用法: python 06_compare_vocals.py --mix mix.wav --hp5 hp5_vocal.wav --msst msst_vocal.wav --outdir dir
"""
import os
import argparse
import numpy as np
import librosa


def rms_db(y, sr, t0, t1):
    a = int(t0 * sr)
    b = min(len(y), int(t1 * sr))
    if b <= a:
        return None
    seg = y[a:b]
    return round(float(20 * np.log10(np.sqrt(np.mean(seg ** 2)) + 1e-12)), 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mix", required=True)
    ap.add_argument("--hp5", required=True)
    ap.add_argument("--msst", required=True)
    ap.add_argument("--outdir", required=True)
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    sr = 22050
    mix, _ = librosa.load(a.mix, sr=sr, mono=True)
    hp5, _ = librosa.load(a.hp5, sr=sr, mono=True)
    msst, _ = librosa.load(a.msst, sr=sr, mono=True)
    dur = len(mix) / sr
    print(f"dur {dur:.1f}s  lengths: mix {len(mix)} hp5 {len(hp5)} msst {len(msst)}")
    print("\n窗 | mix | HP5 vocal | MSST vocal | HP5-mix | MSST-mix")
    wins = [(s, min(s + 10, dur)) for s in range(0, int(dur), 10)]
    rows = []
    for t0, t1 in wins:
        m = rms_db(mix, sr, t0, t1)
        h = rms_db(hp5, sr, t0, t1)
        s = rms_db(msst, sr, t0, t1)
        rows.append((t0, m, h, s))
        print(f"{t0:4d} | {m:6.1f} | {h:8.1f} | {s:8.1f} | {None if h is None else round(h - m,1):7} | {None if s is None else round(s - m,1):7}")
    # leakage on known no-vocal windows
    for name, t0, t1 in [("intro 0-10", 0, 10), ("间奏 110-130", 110, 130)]:
        h = rms_db(hp5, sr, t0, t1)
        s = rms_db(msst, sr, t0, t1)
        m = rms_db(mix, sr, t0, t1)
        print(f"[leak {name}] mix {m} | HP5 {h} | MSST {s}")
    # overall
    for name, y in [("mix", mix), ("HP5", hp5), ("MSST", msst)]:
        print(name, "overall", round(float(20 * np.log10(np.sqrt(np.mean(y ** 2)) + 1e-12)), 1))


if __name__ == "__main__":
    main()
