# -*- coding: utf-8 -*-
"""dsh-ear prototype 18 · 「色彩」的量（把钢琴奶奶的『色彩非常多/缤纷』翻成可查的数）

她的原话（《无中生有》）：
  「他的色彩——他用乐器描绘了一个缤纷的世界」；「色彩非常多」「活泼的不得了」；
  「欣赏音乐……他的色彩、他的层次、他的音响、他的快慢节奏的处理」。
「色彩」不是单一量，先用一组**代理量**：
  - 亮度：spectral centroid（中位/p10/p90）、rolloff85、带宽
  - 高频/空气：2–4k / 4–8k / 8–16k 能量占比（相对总能量）
  - 粗糙/噪声性：spectral flatness（Wiener 熵，0 纯音→1 噪声）、ZCR
  - 谱对比度：spectral contrast 7 个八度带（峰-谷差，均值）→ 纹理起伏
  - 和声色彩：chroma 熵（12 半音能量分布的归一化熵，越大越「花」）
  - 起伏：1s-RMS 的 p95−p5（dB）、centroid 的时间标准差（亮度变化）
  - 密：onset / 秒
  - 乐器数：若给 --stems-dir（htdemucs 4/6 轨），数「中位 > −45 dB 的轨」个数 + 各轨中位 dB
用法: python 18_color_probe.py <mix.wav> <out.json> [--label X] [--stems-dir DIR]
"""
import argparse
import json
import os
import numpy as np
import librosa


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("out")
    ap.add_argument("--label", default="x")
    ap.add_argument("--stems-dir", default="")
    a = ap.parse_args()
    y, sr = librosa.load(a.wav, sr=22050, mono=True)
    dur = len(y) / sr
    hop, n_fft = 512, 2048
    S = np.abs(librosa.stft(y, n_fft=n_fft, hop_length=hop))
    P = S ** 2
    freqs = librosa.fft_frequencies(sr=sr, n_fft=n_fft)
    tot = P.sum(axis=0) + 1e-12

    cent = librosa.feature.spectral_centroid(S=S, sr=sr)[0]
    roll = librosa.feature.spectral_rolloff(S=S, sr=sr, roll_percent=0.85)[0]
    flat = librosa.feature.spectral_flatness(S=S)[0]
    bw = librosa.feature.spectral_bandwidth(S=S, sr=sr)[0]
    zcr = librosa.feature.zero_crossing_rate(y, frame_length=2048, hop_length=hop)[0]
    con = librosa.feature.spectral_contrast(S=S, sr=sr, n_bands=6, fmin=100.0)
    con_mean = float(np.mean(con))

    def br(lo, hi):
        m = (freqs >= lo) & (freqs < hi)
        return float(np.median(P[m].sum(axis=0) / tot)) if m.sum() else None

    ch = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=2048).mean(axis=1)
    ch = ch / (ch.sum() + 1e-12)
    ent = float(-(ch * np.log2(ch + 1e-12)).sum() / np.log2(12))

    rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=hop)[0]
    rdb = 20 * np.log10(rms + 1e-12)
    n1 = int(sr / hop)
    wins = [float(np.mean(rdb[i:i + n1])) for i in range(0, len(rdb) - n1, n1)] if len(rdb) > n1 else [float(np.mean(rdb))]
    wins = np.array(wins)
    # 动态只算「有响」的 1 秒窗：比最响窗低 50dB 以上的（静音/尾巴）不算，否则 227dB 这种假大数
    if len(wins) and float(wins.max()) > -90:
        wins = wins[wins > float(wins.max()) - 50.0]

    oe = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop)
    onsets = librosa.onset.onset_detect(onset_envelope=oe, sr=sr, hop_length=hop)
    bpm = float(np.atleast_1d(librosa.beat.beat_track(onset_envelope=oe, sr=sr, hop_length=hop)[0])[0])

    res = {
        "label": a.label, "dur": round(dur, 2),
        "centroid_med": round(float(np.median(cent)), 1),
        "centroid_p10": round(float(np.percentile(cent, 10)), 1),
        "centroid_p90": round(float(np.percentile(cent, 90)), 1),
        "centroid_std": round(float(np.std(cent)), 1),
        "rolloff85_med": round(float(np.median(roll)), 1),
        "bandwidth_med": round(float(np.median(bw)), 1),
        "flatness_med": round(float(np.median(flat)), 4),
        "zcr_med": round(float(np.median(zcr)), 3),
        "contrast_mean": round(con_mean, 2),
        "chroma_entropy": round(ent, 4),
        "band_200_500": round(br(200, 500), 4),
        "band_500_1k": round(br(500, 1000), 4),
        "band_1_2k": round(br(1000, 2000), 4),
        "band_2_4k": round(br(2000, 4000), 4),
        "band_4_8k": round(br(4000, 8000), 4),
        "band_8_11k": round(br(8000, 11025), 4),
        "rms_dyn_db": round(float(np.percentile(wins, 95) - np.percentile(wins, 5)), 1),
        "onset_per_s": round(len(onsets) / dur, 2),
        "bpm": round(bpm, 1),
    }

    if a.stems_dir and os.path.isdir(a.stems_dir):
        stems = {}
        for f in sorted(os.listdir(a.stems_dir)):
            if not f.endswith(".wav"):
                continue
            name = f[:-4]
            ys, _ = librosa.load(os.path.join(a.stems_dir, f), sr=22050, mono=True)
            r = librosa.feature.rms(y=ys, frame_length=2048, hop_length=hop)[0]
            rd = 20 * np.log10(r + 1e-12)
            # 该轨「在响」的中位（只算比该轨最响低 40dB 以上的帧）
            v = rd[rd > rd.max() - 40]
            med = float(np.median(v)) if len(v) else -200.0
            stems[name] = round(med, 1)
        res["stems_median_db"] = stems
        res["stems_active"] = sorted([k for k, v in stems.items() if v > -45.0])

    json.dump(res, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("=" * 60)
    print(json.dumps(res, ensure_ascii=False))
    print("->", a.out)


if __name__ == "__main__":
    main()
