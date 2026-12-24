# -*- coding: utf-8 -*-
"""dsh-ear prototype 11 · 结构/能量（《海底》六轨）

用人声轨 + 各伴奏轨的能量，看**段落**（不是切段时间戳，而是连续的「谁在响、多响」）。
输出: 每 5 秒一行（vocals / piano / other / guitar / drums / bass 的 dB + 混音），以及「人声开/关」的界线。

用法: python 11_structure_probe.py --dir <msst_htdemucs6s/haidi_mix> --mix <mix wav> --outdir <dir> [--win 5]
      [--strings <strings.wav>]   # 2026-12-22：弦乐轨不在 htdemucs6s 目录里，单独传进来也能量
"""
import os
import argparse
import numpy as np
import librosa


def rms(v, sr, t0, t1):
    seg = v[int(t0 * sr):int(t1 * sr)]
    return round(float(20 * np.log10(np.sqrt(np.mean(seg ** 2)) + 1e-12)), 1) if len(seg) else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--mix", default="")
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--win", type=float, default=5.0)
    ap.add_argument("--strings", default="", help="弦乐轨 wav（可选；不在 --dir 里时用它）")
    ap.add_argument("--voc-on", type=float, default=-35.0, help="人声 dB（整首）高于这个算在唱")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    sr = 22050
    stems = ["vocals", "drums", "bass", "other", "guitar", "piano", "strings"]
    ys = {}
    for s in stems:
        p = os.path.join(a.dir, s + ".wav")
        if os.path.isfile(p):
            ys[s] = librosa.load(p, sr=sr, mono=True)[0]
    if a.strings and os.path.isfile(a.strings):
        ys["strings"] = librosa.load(a.strings, sr=sr, mono=True)[0]
    if not ys:
        print("没有 stem")
        return
    dur = max(len(v) / sr for v in ys.values())
    mix = librosa.load(a.mix, sr=sr, mono=True)[0] if a.mix and os.path.isfile(a.mix) else None

    rows = []
    win = a.win
    for t0 in range(0, int(dur), int(win)):
        t1 = min(dur, t0 + win)
        r = {"t0": t0, "t1": round(t1, 1)}
        for s, v in ys.items():
            r[s] = rms(v, sr, t0, t1)
        if mix is not None:
            r["mix"] = rms(mix, sr, t0, t1)
        rows.append(r)

    keys = ["vocals", "piano", "other", "guitar", "drums", "bass", "strings", "mix"]
    with open(os.path.join(a.outdir, "structure.csv"), "w", encoding="utf-8") as fh:
        fh.write(",".join(["t0", "t1"] + [k for k in keys if k in rows[0]]) + "\n")
        for r in rows:
            fh.write(",".join(str(r.get(k, "")) for k in ["t0", "t1"] + [k for k in keys if k in rows[0]]) + "\n")

    print("t0 | " + " | ".join(k for k in keys if k in rows[0]))
    for r in rows:
        print(f"{r['t0']:4d} | " + " | ".join(str(r.get(k, "")) for k in keys if k in rows[0]))

    # 人声开/关（阈值判定，仅供参考）
    if "vocals" in ys:
        on = [(r["t0"], r["vocals"]) for r in rows if r["vocals"] is not None]
        segs = []
        cur = None
        for t, d in on:
            flag = d > a.voc_on
            if cur is None or cur[2] != flag:
                if cur is not None:
                    segs.append(cur)
                cur = [t, t + win, flag]
            else:
                cur[1] = t + win
        if cur is not None:
            segs.append(cur)
        print("人声段（%s）：" % ("在唱" if True else ""), [(int(s[0]), int(s[1]), "唱" if s[2] else "空") for s in segs])


if __name__ == "__main__":
    main()
