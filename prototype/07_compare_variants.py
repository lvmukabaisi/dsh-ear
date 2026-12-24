# -*- coding: utf-8 -*-
"""dsh-ear prototype 07 · 三条人声轨对比：MSST vocal / karaoke Vocals / dereverb noreverb

用法: python 07_compare_variants.py --files a.wav b.wav c.wav --outdir dir
输出: 每 10 秒 RMS 表 + 总体指标（HNR 中位、质心、频段、平坦度）
"""
import os
import argparse
import numpy as np
import librosa
import parselmouth


def feats(path):
    y, sr = librosa.load(path, sr=22050, mono=True)
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=512))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=2048)
    tot = S.sum(axis=0) + 1e-12
    rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=512)[0]
    rdb = 20 * np.log10(rms + 1e-12)
    cen = librosa.feature.spectral_centroid(y=y, sr=sr, hop_length=512)[0]
    flat = librosa.feature.spectral_flatness(y=y, hop_length=512)[0]
    act = rdb > (rdb.max() - 30)
    snd = parselmouth.Sound(y.astype(np.float64), sampling_frequency=sr)
    hv = snd.to_harmonicity_cc().values[0]
    hv = hv[np.isfinite(hv) & (hv > -30)]
    bands = {}
    for lo, hi in [(0, 500), (500, 1000), (1000, 2000), (2000, 4000), (4000, 8000)]:
        idx = (freqs >= lo) & (freqs < hi)
        bands[f"b{lo}_{hi}"] = round(float(S[idx][:, act].sum() / tot[act].sum()), 3)
    return {
        "dur": round(len(y) / sr, 1),
        "rms_all": round(float(20 * np.log10(np.sqrt(np.mean(y ** 2)) + 1e-12)), 1),
        "rms_act": round(float(np.mean(rdb[act])), 1),
        "hnr_med": round(float(np.median(hv)), 1) if len(hv) else None,
        "centroid": round(float(np.mean(cen[act[:len(cen)]])), 0),
        "flat": round(float(np.mean(flat[act[:len(flat)]])), 4),
        "dyn": round(float(np.percentile(rdb[act], 95) - np.percentile(rdb[act], 5)), 1),
        **bands,
    }, y, sr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", nargs="+", required=True)
    ap.add_argument("--outdir", required=True)
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    names = [os.path.splitext(os.path.basename(f))[0] for f in a.files]
    ys = []
    print("file | rms_all | rms_act | HNR | centroid | flat | dyn | 0-500 | 500-1k | 1-2k | 2-4k | 4-8k")
    for f in a.files:
        ft, y, sr = feats(f)
        ys.append((y, sr))
        print(f"{os.path.basename(f):<16} {ft['rms_all']:>7} {ft['rms_act']:>7} {ft['hnr_med']:>5} {ft['centroid']:>8} {ft['flat']:>7} {ft['dyn']:>5} " +
              " ".join(f"{ft[k]:.3f}" for k in ft if k.startswith('b')))
    dur = min(len(y) / sr for y, sr in ys)
    print("\n10s 窗 RMS dB：", " | ".join(names))
    for t0 in range(0, int(dur), 10):
        row = []
        for y, sr in ys:
            seg = y[int(t0 * sr):int(min(len(y), (t0 + 10) * sr))]
            row.append(round(float(20 * np.log10(np.sqrt(np.mean(seg ** 2)) + 1e-12)), 1) if len(seg) else None)
        print(f"{t0:4d} | " + " | ".join(str(x) for x in row))


if __name__ == "__main__":
    main()
