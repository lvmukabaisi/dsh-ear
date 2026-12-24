# -*- coding: utf-8 -*-
"""dsh-ear prototype 04 · 混音探针：混 vs 人声 vs 伴奏（10 秒一窗）

用法: python 04_mix_probe.py --mix mix.wav --vocal v.wav --inst i.wav --outdir dir
产出: mix_windows.csv  windows.json  mix_probe.png
"""
import os
import json
import argparse
import numpy as np
import librosa
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

BANDS = [(0, 500), (500, 1000), (1000, 2000), (2000, 4000), (4000, 8000), (8000, 11025)]


def feats(path, win=10.0):
    y, sr = librosa.load(path, sr=22050, mono=True)
    dur = len(y) / sr
    hop = 512
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=hop))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=2048)
    tot = S.sum(axis=0) + 1e-12
    rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=hop)[0]
    cen = librosa.feature.spectral_centroid(y=y, sr=sr, hop_length=hop)[0]
    t = librosa.frames_to_time(np.arange(len(rms)), sr=sr, hop_length=hop)
    rows = []
    for s in np.arange(0, dur, win):
        e = min(dur, s + win)
        sel = (t >= s) & (t < e)
        if not sel.any():
            continue
        r = {
            "t0": round(float(s), 1), "t1": round(float(e), 1),
            "rms_db": round(float(20 * np.log10(np.sqrt(np.mean(rms[sel] ** 2)) + 1e-12)), 1),
            "centroid": round(float(np.mean(cen[sel])), 0),
        }
        for lo, hi in BANDS:
            idx = (freqs >= lo) & (freqs < hi)
            r[f"b{lo}_{hi}"] = round(float(S[idx][:, sel].sum() / tot[sel].sum()), 3)
        rows.append(r)
    return rows, dur


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mix", required=True)
    ap.add_argument("--vocal", default="")
    ap.add_argument("--inst", default="")
    ap.add_argument("--outdir", required=True)
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)

    mix, dur = feats(a.mix)
    voc, _ = feats(a.vocal) if a.vocal and os.path.exists(a.vocal) else (None, None)
    ins, _ = feats(a.inst) if a.inst and os.path.exists(a.inst) else (None, None)

    rows = []
    for i, m in enumerate(mix):
        r = {"t0": m["t0"], "t1": m["t1"], "mix_rms": m["rms_db"], "mix_cen": m["centroid"],
             **{f"mix_{k}": v for k, v in m.items() if k.startswith("b")}}
        if voc is not None and i < len(voc):
            r["voc_rms"] = voc[i]["rms_db"]
            r["inst_rms"] = ins[i]["rms_db"] if ins is not None else None
            r["voc_share"] = round(float(voc[i]["rms_db"] - mix[i]["rms_db"]), 1)
        rows.append(r)

    keys = list(rows[0].keys())
    with open(os.path.join(a.outdir, "mix_windows.csv"), "w", encoding="utf-8") as fh:
        fh.write(",".join(keys) + "\n")
        for r in rows:
            fh.write(",".join(str(r.get(k, "")) for k in keys) + "\n")
    json.dump({"dur": round(dur, 1), "windows": rows}, open(os.path.join(a.outdir, "windows.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    print("t   mixdB  mixcen  vocdB  instdB  voc-mix  mix 1-2k  mix 4-8k  voc 1-2k  inst 1-2k")
    for i, r in enumerate(rows):
        v12 = voc[i]["b1000_2000"] if voc else ""
        i12 = ins[i]["b1000_2000"] if ins else ""
        print(f"{r['t0']:5.0f} {r['mix_rms']:6.1f} {r['mix_cen']:7.0f} {r.get('voc_rms',''):>7} "
              f"{r.get('inst_rms','') if r.get('inst_rms') is not None else '':>7} {r.get('voc_share',''):>7} "
              f"{r.get('mix_b1000_2000',0):.3f} {r.get('mix_b4000_8000',0):.3f} {v12 if v12=='' else f'{v12:.3f}'} {i12 if i12=='' else f'{i12:.3f}'}")

    fig, axes = plt.subplots(3, 1, figsize=(16, 9), dpi=110, sharex=True)
    tt = [r["t0"] for r in rows]
    axes[0].plot(tt, [r["mix_rms"] for r in rows], label="mix")
    if voc:
        axes[0].plot(tt, [r["voc_rms"] for r in rows], label="vocal")
        axes[0].plot(tt, [r["inst_rms"] for r in rows], label="inst")
    axes[0].legend(); axes[0].set_ylabel("RMS dB")
    axes[1].plot(tt, [r["mix_cen"] for r in rows], color="#c0392b"); axes[1].set_ylabel("mix centroid")
    if voc:
        axes[2].plot(tt, [r["voc_share"] for r in rows], color="#2c3e50"); axes[2].set_ylabel("vocal - mix dB")
    fig.tight_layout(); fig.savefig(os.path.join(a.outdir, "mix_probe.png")); plt.close(fig)
    print("done ->", a.outdir)


if __name__ == "__main__":
    main()
