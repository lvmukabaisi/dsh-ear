# -*- coding: utf-8 -*-
"""dsh-ear prototype 03 · 音符表 v2（修 v1 的半音/八度抖动）

改了三处：
  1. pyin 平滑：3 帧中值 + 去掉 ±12 半音的八度跳（|m - 中位| > 7 时拉回中位）
  2. 量化用滞后阈值：只有连续 3 帧偏离当前音 >0.65 半音才换音（防 G↔G# 抖）
  3. 合并同音（间隙 ≤0.10s）、丢掉短音（<0.10s）

用法: python 03_notes_v2.py <wav> <outdir> [--jobs 4]
产出: notes_v2.jsonl / notes_v2.txt / summary_v2.json

2026-12-22 21:50 提速：pyin 按帧切 4 段并行（带 0.7s 余量、0.5s 信任边）→ 252s 人声 43.4s → ~19s。
"""
import os
import json
import argparse
import numpy as np
import librosa
from scipy.ndimage import median_filter
from concurrent.futures import ProcessPoolExecutor


def _pyin_chunk(args):
    """子进程：读整条 wav → 切 [f0i, f1i] 帧附近（带 pad）→ pyin → 返回全局帧号。"""
    wavpath, sr, fmin, fmax, hop, frame_length, f0i, f1i = args
    import librosa
    y, _ = librosa.load(wavpath, sr=sr, mono=True)
    padf = 30                      # 30 帧 ≈ 0.7 秒；按整帧算，帧号严格对齐
    s0 = max(0, (int(f0i) - padf) * hop)
    s1 = min(len(y), (int(f1i) + padf) * hop)
    f0, voiced, _ = librosa.pyin(y[s0:s1], fmin=fmin, fmax=fmax, sr=sr,
                                 hop_length=hop, frame_length=frame_length)
    base = s0 // hop
    return base, f0, voiced


def pyin_parallel(y, wavpath, sr, hop, frame_length, fmin, fmax, jobs=4):
    """整条 pyin；长音频切段并行（帧号对齐，拼回长度 nfr）。短音频/单进程走原路。"""
    nfr = len(y) // hop + 1
    dur = len(y) / float(sr)
    if jobs <= 1 or dur < 30:
        f0, voiced, _ = librosa.pyin(y, fmin=fmin, fmax=fmax, sr=sr,
                                     hop_length=hop, frame_length=frame_length)
        return f0, voiced
    edge = int(0.5 * sr / hop)
    b = np.linspace(0, nfr, jobs + 1).astype(int)
    tasks = []
    for i in range(jobs):
        lo = max(0, b[i] - edge)
        hi = min(nfr, b[i + 1] + edge)
        tasks.append((wavpath, sr, fmin, fmax, hop, frame_length, int(lo), int(hi)))
    with ProcessPoolExecutor(max_workers=jobs) as ex:
        res = list(ex.map(_pyin_chunk, tasks))
    f0 = np.full(nfr, np.nan)
    voiced = np.zeros(nfr, dtype=bool)
    for i, (base, f, v) in enumerate(res):
        for g in range(int(b[i]), int(b[i + 1])):
            j = g - base
            if 0 <= j < len(f):
                f0[g] = f[j]
                voiced[g] = bool(v[j])
    return f0, voiced

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def name(m):
    m = int(round(m))
    return NOTE_NAMES[m % 12] + str(m // 12 - 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("outdir")
    ap.add_argument("--fmin", type=float, default=65)
    ap.add_argument("--fmax", type=float, default=1100)
    ap.add_argument("--jobs", type=int, default=4, help="pyin 并行段数（>30s 才切；1=不切）")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)

    y, sr = librosa.load(a.wav, sr=22050, mono=True)
    hop = 512
    t = librosa.frames_to_time(np.arange(len(y) // hop + 1), sr=sr, hop_length=hop)
    rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=hop)[0]
    rms_db = 20 * np.log10(rms + 1e-12)

    import time as _time
    _t0 = _time.time()
    f0, voiced = pyin_parallel(y, a.wav, sr, hop, 2048, a.fmin, a.fmax, jobs=a.jobs)
    print(f"pyin ({a.jobs} jobs): {_time.time() - _t0:.1f}s", flush=True)
    n = len(f0)
    times = librosa.frames_to_time(np.arange(n), sr=sr, hop_length=hop)
    midi = 69 + 12 * np.log2(np.maximum(f0, 1e-6) / 440.0)
    m = np.where(voiced & np.isfinite(midi), midi, np.nan)

    # --- 1a: 连续段内中值平滑（3 帧）---
    out = m.copy()
    i = 0
    while i < n:
        if np.isnan(out[i]):
            i += 1
            continue
        j = i
        while j < n and not np.isnan(out[j]):
            j += 1
        seg = out[i:j]
        if len(seg) >= 3:
            out[i:j] = median_filter(seg, size=3, mode="nearest")
        i = j

    # --- 1b: 八度跳修复：与 11 帧滑动中位比，差 > 7 半音就拉回 ---
    filled = out.copy()
    # 用最近的有效值填充短空隙（≤4 帧）以便中位计算
    k = 0
    while k < n:
        if np.isnan(filled[k]):
            j = k
            while j < n and np.isnan(filled[j]):
                j += 1
            if k > 0 and j < n and (j - k) <= 4:
                left = filled[k - 1]
                right = filled[j]
                for q in range(k, j):
                    filled[q] = left + (right - left) * (q - k + 1) / (j - k + 1)
            k = j
        else:
            k += 1
    big = ~np.isnan(filled)
    med = np.full(n, np.nan)
    for q in range(n):
        lo, hi = max(0, q - 5), min(n, q + 6)
        w = filled[lo:hi]
        w = w[~np.isnan(w)]
        if len(w) >= 3:
            med[q] = np.median(w)
    jump = big & np.isfinite(med) & (np.abs(filled - med) > 7.0)
    out[jump] = med[jump]
    print(f"octave-fix frames: {int(jump.sum())}", flush=True)

    # --- 2: 滞后阈值切音 ---
    notes = []
    cur = None  # {midi, start_idx, frames:[m], rms:[], t0, tlast}
    dev_run = 0
    dev_target = None
    gap = 0.0

    def flush(end_t):
        nonlocal cur
        if cur is None:
            return
        ms = np.array(cur["frames"])
        if len(ms) >= 3:
            notes.append({
                "start": round(cur["t0"], 3), "end": round(end_t, 3),
                "dur": round(end_t - cur["t0"], 3),
                "midi": int(cur["midi"]),
                "name": name(cur["midi"]),
                "hz": round(float(440 * 2 ** ((np.median(ms) - 69) / 12)), 1),
                "cents": round(float(np.median((ms - np.median(ms)) * 100)), 1),
                "rms_db": round(float(np.median(cur["rms"])), 1),
                "vib_cents": round(float(np.std((ms - np.median(ms)) * 100)), 1) if (end_t - cur["t0"]) >= 0.35 else None,
            })
        cur = None

    for i in range(n):
        t_i = float(times[i])
        v = not np.isnan(out[i])
        if not v:
            if cur is not None:
                gap = t_i - cur["tlast"]
                if gap > 0.10:
                    flush(cur["tlast"])
            continue
        mi = float(out[i])
        if cur is None:
            cur = {"midi": int(round(mi)), "t0": t_i, "tlast": t_i, "frames": [mi], "rms": [float(rms_db[min(i, len(rms_db)-1)])]}
            dev_run = 0
            dev_target = None
            gap = 0
            continue
        if abs(mi - cur["midi"]) > 0.65:
            dev_run += 1
            if dev_target is None:
                dev_target = mi
            dev_target = mi
            if dev_run >= 3:
                flush(cur["tlast"])
                cur = {"midi": int(round(mi)), "t0": t_i, "tlast": t_i, "frames": [mi], "rms": [float(rms_db[min(i, len(rms_db)-1)])]}
                dev_run = 0
                dev_target = None
        else:
            dev_run = 0
            dev_target = None
            cur["frames"].append(mi)
            cur["rms"].append(float(rms_db[min(i, len(rms_db) - 1)]))
            cur["tlast"] = t_i
    if cur is not None:
        flush(cur["tlast"])

    # --- 3: 合并同音（间隙 ≤0.10s），丢短音 ---
    merged = []
    for nt in notes:
        if merged and merged[-1]["midi"] == nt["midi"] and (nt["start"] - merged[-1]["end"]) <= 0.10:
            merged[-1]["end"] = nt["end"]
            merged[-1]["dur"] = round(merged[-1]["end"] - merged[-1]["start"], 3)
        else:
            merged.append(nt)
    merged = [x for x in merged if x["dur"] >= 0.10]
    # 去掉「静音里的假音」：比最响的音低 40 dB 以上的一律不要
    if merged:
        top = max(x["rms_db"] for x in merged)
        before = len(merged)
        merged = [x for x in merged if x["rms_db"] >= top - 40.0]
        print(f"silence filter: {before} -> {len(merged)} (top {top} dB)")
    # 2026-12-22 第 27 轮：再加一道「极轻音符」门槛 —— 低于全曲音符中位 rms 20 dB 的丢掉。
    # 起因：换 htdemucs 人声轨后，心湖 16.5–17s（人声 20s 才进）还有 3 个 −42~−49 dB 的假音，
    # 造出「13–16s 张力峰 .37」；top−40 拦不住（top=−14 → −54）。中位−20 能拦住（心湖 阈值 −40.1）。
    if merged:
        med = float(np.median([x["rms_db"] for x in merged]))
        before = len(merged)
        merged = [x for x in merged if x["rms_db"] >= med - 20.0]
        print(f"quiet filter (med-20dB): {before} -> {len(merged)} (med {med:.1f} dB)")

    with open(os.path.join(a.outdir, "notes_v2.jsonl"), "w", encoding="utf-8") as fh:
        for x in merged:
            fh.write(json.dumps(x, ensure_ascii=False) + "\n")
    with open(os.path.join(a.outdir, "notes_v2.txt"), "w", encoding="utf-8") as fh:
        fh.write(f"# v2 notes: {len(merged)}\n# start   end    dur   音名  Hz    cents  dB    颤\n")
        for x in merged[:80]:
            fh.write(f"{x['start']:7.2f} {x['end']:7.2f} {x['dur']:5.2f}  {x['name']:<4} {x['hz']:6.1f} {x['cents']:6.1f} {x['rms_db']:6.1f}  {x['vib_cents']}\n")

    midis = [x["midi"] for x in merged]
    summary = {
        "notes": len(merged),
        "med_dur": round(float(np.median([x["dur"] for x in merged])), 3) if merged else None,
        "p5": name(np.percentile(midis, 5)) if midis else None,
        "p95": name(np.percentile(midis, 95)) if midis else None,
        "min": name(min(midis)) if midis else None,
        "max": name(max(midis)) if midis else None,
    }
    json.dump(summary, open(os.path.join(a.outdir, "summary_v2.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False))
    print("done ->", a.outdir)


if __name__ == "__main__":
    main()
