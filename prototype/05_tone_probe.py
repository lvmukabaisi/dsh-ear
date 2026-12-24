# -*- coding: utf-8 -*-
"""dsh-ear prototype 05 · 音色词典第一版：带标签的「情绪说话料」→ 声学量 → 词

数据：E:\dsh插件\_声音实验\indextts\{emotion_corpus,emotion_corpus_more,plain_corpus}
（IndexTTS emo_vector 生成，tone 标签：温柔/带笑/轻/慢/委屈/气声/认真）

用法: python 05_tone_probe.py <outdir> [--per-tone 12]
产出: tone_features.json  + 屏幕表
"""
import os
import json
import argparse
import numpy as np
import librosa
import parselmouth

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
            if not os.path.isfile(wav):
                continue
            by.setdefault(r["tone"], []).append((wav, r))
    out = {}
    for k, v in by.items():
        v.sort(key=lambda x: x[1]["id"])
        out[k] = v[:per_tone]
    return out


def feats(wav):
    y, sr = librosa.load(wav, sr=22050, mono=True)
    dur = len(y) / sr
    hop = 512
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=hop))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=2048)
    tot = S.sum(axis=0) + 1e-12
    cen = librosa.feature.spectral_centroid(y=y, sr=sr, hop_length=hop)[0]
    flat = librosa.feature.spectral_flatness(y=y, hop_length=hop)[0]
    rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=hop)[0]
    rdb = 20 * np.log10(rms + 1e-12)
    # 只算「在说话」的帧：比最响帧低 25 dB 以内
    act = rdb > (rdb.max() - 25.0)
    if act.sum() < 5:
        act = np.ones_like(rdb, dtype=bool)
    dyn = float(np.percentile(rdb[act], 95) - np.percentile(rdb[act], 5)) if act.sum() > 10 else None
    rms_act = float(np.mean(rdb[act]))
    ft = librosa.frames_to_time(np.arange(len(rdb)), sr=sr, hop_length=hop)
    f0, voiced, _ = librosa.pyin(y, fmin=65, fmax=600, sr=sr, hop_length=hop, frame_length=2048)
    vf0 = f0[voiced & np.isfinite(f0)]
    f0med = float(np.median(vf0)) if len(vf0) else None
    f0sd = float(np.std(np.log2(vf0 / np.median(vf0))) * 1200) if len(vf0) > 3 else None
    snd = parselmouth.Sound(y.astype(np.float64), sampling_frequency=sr)
    hh = snd.to_harmonicity_cc()
    hv, ht = hh.values[0], hh.xs()
    hsel = np.isfinite(hv) & (hv > -30) & (np.interp(ht, ft, act.astype(float), left=1, right=1) > 0.5)
    h = hv[hsel]
    bands = {}
    sact = act[:S.shape[1]]
    for lo, hi in [(0, 500), (500, 1000), (1000, 2000), (2000, 4000), (4000, 8000)]:
        idx = (freqs >= lo) & (freqs < hi)
        if sact.any():
            bands[f"b{lo}_{hi}"] = float(S[idx][:, sact].sum() / tot[sact].sum())
        else:
            bands[f"b{lo}_{hi}"] = None
    return {
        "dur": round(dur, 2),
        "rms": round(rms_act, 1),
        "centroid": round(float(np.mean(cen[act[:len(cen)]])), 0) if act[:len(cen)].any() else None,
        "flat": round(float(np.mean(flat[act[:len(flat)]])), 4) if act[:len(flat)].any() else None,
        "hnr": round(float(np.median(h)), 1) if len(h) else None,
        "f0_med": round(f0med, 1) if f0med else None,
        "f0_sd_cents": round(f0sd, 1) if f0sd else None,
        "dyn": round(dyn, 1) if dyn is not None else None,
        **{k: (round(v, 3) if v is not None else None) for k, v in bands.items()},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--per-tone", type=int, default=12)
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    items = load_items(a.per_tone)
    keys = ["centroid", "hnr", "f0_med", "f0_sd_cents", "b0_500", "b1000_2000", "b4000_8000", "flat", "dyn", "rms", "dur"]
    rows = {}
    for tone, its in items.items():
        fs = []
        for wav, meta in its:
            try:
                f = feats(wav)
                f["id"] = meta["id"]
                fs.append(f)
            except Exception as e:
                print("skip", wav, repr(e)[:80])
        agg = {}
        for k in keys:
            v = [f[k] for f in fs if f.get(k) is not None]
            agg[k] = round(float(np.median(v)), 3) if v else None
        agg["n"] = len(fs)
        rows[tone] = agg
        print(tone, json.dumps(agg, ensure_ascii=False), flush=True)
    json.dump(rows, open(os.path.join(a.outdir, "tone_features.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    def s(v, w=6, d=2):
        if v is None:
            return "-".rjust(w)
        return (f"{v:.{d}f}" if isinstance(v, float) else str(v)).rjust(w)

    print("\n# table: tone | centroid | HNR | f0med | f0_sd | 0-500 | 1-2k | 4-8k | flat | dyn | rms")
    for tone, r in rows.items():
        print(tone.ljust(4), s(r.get('centroid'), 7, 0), s(r.get('hnr'), 6, 1), s(r.get('f0_med'), 6, 1),
              s(r.get('f0_sd_cents'), 6, 1), s(r.get('b0_500'), 6, 3), s(r.get('b1000_2000'), 6, 3),
              s(r.get('b4000_8000'), 6, 3), s(r.get('flat'), 6, 4), s(r.get('dyn'), 5, 1), s(r.get('rms'), 6, 1))
    print("done ->", a.outdir)


if __name__ == "__main__":
    main()
