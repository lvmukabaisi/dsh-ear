# -*- coding: utf-8 -*-
"""dsh-ear 28 · 左手（低音线）探针——她说「左手是复旋律、在回应右手、心里在讲话」

钢琴轨 → 按频带分「左手（<300Hz）/ 右手（>=300Hz）」→ 各自的起音；
看：左手起音多不多、是不是只和右手同时响（伴奏）、还是在右手长音的缝里自己说话（复旋律/回应）。
用法: python 28_lefthand_probe.py <piano.wav> [--label x]
"""
import argparse

import numpy as np
import librosa


def band_flux(S, freqs, lo, hi):
    e = S[(freqs >= lo) & (freqs < hi)].sum(axis=0)
    d = np.diff(np.log(e + 1e-9), prepend=np.log(e[0] + 1e-9))
    f = np.maximum(d, 0)
    return e, f


def peaks(f, thr):
    idx = np.where((f > thr) & (f >= np.r_[0, f[:-1]]) & (f > np.r_[f[1:], 0]))[0]
    return idx


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("piano")
    ap.add_argument("--label", default="")
    a = ap.parse_args()
    y, sr = librosa.load(a.piano, sr=22050, mono=True)
    hop = 512
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=hop))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=2048)
    t = librosa.frames_to_time(np.arange(S.shape[1]), sr=sr, hop_length=hop)
    eL, fL = band_flux(S, freqs, 30, 300)
    eH, fH = band_flux(S, freqs, 300, 5000)
    # 阈值：各自 90 分位 × 0.3
    oL = peaks(fL, np.percentile(fL, 90) * 0.3)
    oH = peaks(fH, np.percentile(fH, 90) * 0.3)
    tL, tH = t[oL], t[oH]
    # 同时/独奏
    def nearest(t0_mask, other):
        if len(other) == 0:
            return np.array([])
        i = np.searchsorted(other, t0_mask)
        i = np.clip(i, 1, len(other) - 1)
        return np.minimum(np.abs(t0_mask - other[i - 1]), np.abs(t0_mask - other[i]))
    dL = nearest(tL, tH)
    dH = nearest(tH, tL)
    simulL = (dL < 0.12).mean() if len(tL) else 0
    # 左手在右手“长音”（右带能量高、无右手起音 >=0.5s）时的起音比
    # 简单版：右手起音间隔 >0.5s 的缝里，落入的左手起音数
    gapL = 0
    if len(tH) > 1:
        for i in range(len(tH) - 1):
            if tH[i + 1] - tH[i] > 0.5:
                gapL += int(((tL > tH[i]) & (tL < tH[i + 1])).sum())
    dur = len(y) / sr
    print("=" * 60)
    print(a.label or a.piano)
    print(f"  时长 {dur:.0f}s")
    print(f"  左手（<300Hz）起音 {len(tL)} 个（{len(tL)/dur:.2f}/s）｜右手起音 {len(tH)} 个（{len(tH)/dur:.2f}/s）")
    print(f"  左手起音与右手同时(<0.12s)的比例 {simulL*100:.0f}%")
    print(f"  左手起音落在右手长音缝隙(>0.5s)里的个数 {gapL}（占左手起音 {gapL/max(1,len(tL))*100:.0f}%）")
    # 左手起音的时刻（前 30 个）
    print("  左手起音时刻(前 30):", ", ".join("%.0fs" % x for x in tL[:30]))


if __name__ == "__main__":
    main()
