# -*- coding: utf-8 -*-
"""dsh-ear prototype 02 · 笛 vs 箫 音色分辨探针

输入：BV1DfKgz5Ecg 的音轨（53s，画面是箫/笛分屏合奏）
输出（outdir）:
  sec.csv        每 1 秒一行：RMS、质心、各频段占比、HNR、f0 中位、音符
  xiao_di.png     特征曲线图（质心 / 高频占比 / HNR）
  spec.png        时频图
用法: python 02_probe_xiao_di.py <wav> <outdir>
"""
import os
import sys
import json
import argparse
import numpy as np
import librosa
import parselmouth
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def hnr_series(y, sr, hop=512, fmin=65, fmax=1100):
    snd = parselmouth.Sound(y.astype(np.float64), sampling_frequency=sr)
    harm = snd.to_harmonicity_cc()
    vals = harm.values[0]
    times = harm.xs()
    return times, vals


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("outdir")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)

    y, sr = librosa.load(a.wav, sr=22050, mono=True)
    dur = len(y) / sr
    hop = 512

    rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=hop)[0]
    cen = librosa.feature.spectral_centroid(y=y, sr=sr, hop_length=hop)[0]
    flat = librosa.feature.spectral_flatness(y=y, hop_length=hop)[0]
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=hop))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=2048)
    def band(lo, hi):
        idx = (freqs >= lo) & (freqs < hi)
        return S[idx].sum(axis=0)
    tot = S.sum(axis=0) + 1e-12
    b = {f"{lo}-{hi}": band(lo, hi) / tot for lo, hi in [(0, 500), (500, 1000), (1000, 2000), (2000, 4000), (4000, 8000), (8000, 11025)]}

    f0, voiced, vprob = librosa.pyin(y, fmin=65, fmax=1200, sr=sr, hop_length=hop, frame_length=2048)
    f0 = np.where(voiced, f0, np.nan)

    hnr_t, hnr_v = hnr_series(y, sr)

    n = len(rms)
    t = librosa.frames_to_time(np.arange(n), sr=sr, hop_length=hop)
    rows = []
    for i in range(n):
        ti = float(t[i])
        rm = 20 * np.log10(rms[i] + 1e-12)
        c = float(cen[i]) if i < len(cen) else np.nan
        fl = float(flat[i]) if i < len(flat) else np.nan
        f = float(f0[i]) if i < len(f0) and not np.isnan(f0[i]) else np.nan
        rows.append((ti, rm, c, fl, f, *[float(b[k][i]) for k in b]))

    # 按 1 秒聚合
    sec = []
    for s in range(int(dur) + 1):
        sel = [r for r in rows if s <= r[0] < s + 1]
        if not sel:
            continue
        a1 = np.array(sel, dtype=float)
        h = hnr_v[(hnr_t >= s) & (hnr_t < s + 1)]
        h = h[np.isfinite(h)]
        sec.append({
            "t": s,
            "rms": round(float(np.mean(a1[:, 1])), 1),
            "centroid": round(float(np.nanmean(a1[:, 2])), 0),
            "flat": round(float(np.nanmean(a1[:, 3])), 3),
            "f0": round(float(np.nanmedian(a1[:, 4])), 1) if not np.all(np.isnan(a1[:, 4])) else None,
            "b0_500": round(float(np.mean(a1[:, 5])), 3),
            "b500_1k": round(float(np.mean(a1[:, 6])), 3),
            "b1_2k": round(float(np.mean(a1[:, 7])), 3),
            "b2_4k": round(float(np.mean(a1[:, 8])), 3),
            "b4_8k": round(float(np.mean(a1[:, 9])), 3),
            "b8_11k": round(float(np.mean(a1[:, 10])), 3),
            "hnr": round(float(np.mean(h)), 1) if len(h) else None,
        })

    with open(os.path.join(a.outdir, "sec.csv"), "w", encoding="utf-8") as fh:
        keys = list(sec[0].keys()) if sec else []
        fh.write(",".join(keys) + "\n")
        for r in sec:
            fh.write(",".join(str(r[k]) for k in keys) + "\n")

    # print 1-sec table
    print("sec  rms   centroid  flat   f0    b0-.5 b.5-1 b1-2  b2-4  b4-8  b8+  hnr")
    for r in sec:
        print(f"{r['t']:3d} {r['rms']:6.1f} {r['centroid']:8.0f} {r['flat']:6.3f} {str(r['f0']):>7} "
              f"{r['b0_500']:.3f} {r['b500_1k']:.3f} {r['b1_2k']:.3f} {r['b2_4k']:.3f} {r['b4_8k']:.3f} {r['b8_11k']:.3f} {str(r['hnr']):>6}")

    # plots
    tt = [r["t"] for r in sec]
    fig, axes = plt.subplots(4, 1, figsize=(18, 10), dpi=110, sharex=True)
    axes[0].plot(tt, [r["centroid"] for r in sec], color="#c0392b"); axes[0].set_ylabel("centroid Hz")
    axes[1].plot(tt, [r["b4_8k"] for r in sec], color="#8e44ad"); axes[1].set_ylabel("4-8k share")
    axes[2].plot(tt, [r["b2_4k"] for r in sec], color="#2980b9"); axes[2].set_ylabel("2-4k share")
    hh = [(r["hnr"] if r["hnr"] is not None else np.nan) for r in sec]
    axes[3].plot(tt, hh, color="#27ae60"); axes[3].set_ylabel("HNR dB")
    axes[3].set_xlabel("time (s)")
    fig.tight_layout()
    fig.savefig(os.path.join(a.outdir, "xiao_di.png"))
    plt.close(fig)

    cqt = np.abs(librosa.cqt(y, sr=sr, hop_length=hop, fmin=librosa.note_to_hz("C2"), n_bins=84, bins_per_octave=12))
    cdb = librosa.amplitude_to_db(cqt, ref=np.max)
    fig = plt.figure(figsize=(18, 6), dpi=110)
    ax = fig.add_subplot(111)
    ax.imshow(cdb, origin="lower", aspect="auto", cmap="magma", vmin=-70, vmax=0, extent=[0, dur, 0, 84])
    ax.set_yticks(range(0, 84, 12)); ax.set_yticklabels(["C2", "C3", "C4", "C5", "C6", "C7", "C8"])
    ax.set_xlabel("time (s)"); ax.set_title("CQT - BV1DfKgz5Ecg (xiao vs dizi)")
    fig.tight_layout(); fig.savefig(os.path.join(a.outdir, "spec.png")); plt.close(fig)
    print("done ->", a.outdir)


if __name__ == "__main__":
    main()
