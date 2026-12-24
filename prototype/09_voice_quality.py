# -*- coding: utf-8 -*-
"""dsh-ear prototype 09 · 声乐/发声逆推的测量：把「温柔/轻/慢/气声/委屈/认真」翻成
发声动作 → 声学指标。

新增指标（对应「人说这种话得怎么做」）：
  H1H2    : 第一、二谐波 dB 差（声门闭合松 → 气声多 → 差值大/斜率陡）
  tilt    : 谱倾斜 dB/oct（100–4000Hz 对数幅度回归，松=陡、紧=平）
  cpp     : 倒谱峰突出度（嗓音清晰度/气声的经典指标）
  nuclei_s: 音节核速率（每秒几个"音节核"=语速）
  voiced  : 浊音占比；pause_n: 每句停顿数（>0.1s 的静音段）
  attack  : 起音时间 ms（从浊音起点到该音 RMS 峰值）
  jitter  : f0 相邻帧相对变化 %；shimmer: 幅度相邻帧相对变化 %

用法: python 09_voice_quality.py <outdir> [--per-tone 12]
"""
import os
import json
import argparse
import numpy as np
import librosa
from scipy.signal import find_peaks

BASE = os.environ.get("DSH_EAR_INDEXTTS") or os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "_声音实验", "indextts"))
DIRS = ["emotion_corpus", "emotion_corpus_more", "plain_corpus"]


def load_items(per_tone):
    by = {}
    for d in DIRS:
        mp = os.path.join(BASE, d, d + ".meta.jsonl")
        if not os.path.isfile(mp):
            continue
        for line in open(mp, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            wav = os.path.join(BASE, d, r["id"] + ".wav")
            if os.path.isfile(wav):
                by.setdefault(r["tone"], []).append((wav, r))
    return {k: sorted(v, key=lambda x: x[1]["id"])[:per_tone] for k, v in by.items()}


def analyze(path):
    y, sr = librosa.load(path, sr=22050, mono=True)
    dur = len(y) / sr
    hop, n_fft = 512, 2048
    S = np.abs(librosa.stft(y, n_fft=n_fft, hop_length=hop))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=n_fft)
    rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=hop)[0]
    rdb = 20 * np.log10(rms + 1e-12)
    act = rdb > (rdb.max() - 25)
    f0, voiced, _ = librosa.pyin(y, fmin=65, fmax=600, sr=sr, hop_length=hop, frame_length=2048)
    n = min(len(f0), S.shape[1], len(rms))
    f0 = f0[:n]; vo = voiced[:n]; act = act[:n]; S = S[:, :n]

    # H1-H2 & tilt & cpp
    h1h2 = []
    tilt = []
    cpp = []
    for i in range(n):
        if not act[i] or not vo[i] or not np.isfinite(f0[i]):
            continue
        f = f0[i]
        idx1 = (freqs > 0.75 * f) & (freqs < 1.3 * f)
        idx2 = (freqs > 1.7 * f) & (freqs < 2.3 * f)
        if idx1.sum() and idx2.sum():
            m1 = S[idx1, i].max(); m2 = S[idx2, i].max()
            h1h2.append(20 * np.log10(m1 / (m2 + 1e-12) + 1e-12))
        idx = (freqs >= 100) & (freqs <= 4000)
        if idx.sum() > 10:
            x = np.log2(freqs[idx]); yv = 20 * np.log10(S[idx, i] + 1e-12)
            tilt.append(np.polyfit(x, yv, 1)[0])
        # cpp: 实倒谱
        c = np.fft.irfft(np.log(np.abs(np.fft.rfft(S[:, i], 1024)) + 1e-12))
        q = np.arange(len(c)) / sr  # 秒
        band = (q > 0.002) & (q < 0.02)
        if band.sum() > 5:
            seg = c[band]
            cpp.append(seg.max() - np.median(seg))
    h1h2 = float(np.median(h1h2)) if h1h2 else None
    tilt = float(np.median(tilt)) if tilt else None
    cpp = float(np.median(cpp)) if cpp else None

    # 语速 / 停顿：音节核 = 平滑 RMS 的局部峰
    k = 5
    sm = np.convolve(rms, np.ones(k) / k, mode="same")
    thr = 0.15 * sm.max()
    pk, _ = find_peaks(sm, height=thr, distance=int(0.12 * sr / hop))
    nuclei_s = len(pk) / dur
    silent = ~act
    # 停顿：连续 silent（>=0.1s）的段
    runs = 0
    i = 0
    while i < n:
        if silent[i]:
            j = i
            while j < n and silent[j]:
                j += 1
            if (j - i) * hop / sr >= 0.1 and i > 0 and j < n:
                runs += 1
            i = j
        else:
            i += 1
    pause_n = runs
    voiced_ratio = float(vo.mean())

    # 起音时间：每个浊音连续段，从段起点到 RMS 峰值
    att = []
    i = 0
    while i < n:
        if vo[i]:
            j = i
            while j < n and vo[j]:
                j += 1
            if j - i >= 5:
                seg = rms[i:j]
                p = int(np.argmax(seg))
                att.append(p * hop / sr * 1000.0)
            i = j
        else:
            i += 1
    attack = float(np.median(att)) if att else None

    # jitter / shimmer（相邻浊音帧）
    vf = f0[vo & np.isfinite(f0)]
    jit = float(np.mean(np.abs(np.diff(vf))) / (np.mean(vf) + 1e-9) * 100) if len(vf) > 3 else None
    a = rms[vo]
    shim = float(np.mean(np.abs(np.diff(a))) / (np.mean(a) + 1e-9) * 100) if len(a) > 3 else None

    return {
        "dur": round(dur, 2),
        "h1h2": round(h1h2, 2) if h1h2 is not None else None,
        "tilt": round(tilt, 2) if tilt is not None else None,
        "cpp": round(cpp, 2) if cpp is not None else None,
        "nuclei_s": round(nuclei_s, 2),
        "pause_n": pause_n,
        "voiced": round(voiced_ratio, 2),
        "attack_ms": round(attack, 1) if attack is not None else None,
        "jitter": round(jit, 2) if jit is not None else None,
        "shimmer": round(shim, 2) if shim is not None else None,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--per-tone", type=int, default=12)
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    items = load_items(a.per_tone)
    keys = ["h1h2", "tilt", "cpp", "nuclei_s", "pause_n", "voiced", "attack_ms", "jitter", "shimmer"]
    rows = {}
    for tone, its in items.items():
        fs = []
        for wav, meta in its:
            try:
                fs.append(analyze(wav))
            except Exception as e:
                print("skip", wav, repr(e)[:80])
        agg = {}
        for k in keys:
            v = [f[k] for f in fs if f.get(k) is not None]
            agg[k] = round(float(np.median(v)), 2) if v else None
        agg["n"] = len(fs)
        rows[tone] = agg
        print(tone, json.dumps(agg, ensure_ascii=False), flush=True)
    json.dump(rows, open(os.path.join(a.outdir, "voice_quality.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\ntone | H1H2 | tilt | cpp | nuclei/s | pauses | voiced | attack ms | jitter% | shimmer%")
    for tone, r in rows.items():
        print(tone.ljust(4), *[str(r.get(k)) for k in keys])
    print("done ->", a.outdir)


if __name__ == "__main__":
    main()
