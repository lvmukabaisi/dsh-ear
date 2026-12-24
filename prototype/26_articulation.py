# -*- coding: utf-8 -*-
"""dsh-ear 26 · 跳音 / 连音（articulation）——Summer 那一支最缺的尺

想法：一个声部「断」还是「连」，看三样：
  - duty：有声帧占比（阈值 = 95 分位 −rel dB）
  - on-run 中位：一口气/一个音能撑多久
  - gap 中位：两次发声之间空多久
  - staccato 指数 = gap中位 / on中位（越大越「跳」）
再给一个 onset 密度（librosa onset_detect）做旁证。
用法: python 26_articulation.py <wav> [--label x] [--rel 25]
"""
import argparse

import numpy as np
import librosa


def runs(act):
    """返回 (on_runs, off_runs) 长度（帧数）"""
    act = act.astype(int)
    d = np.diff(act, prepend=0, append=0)
    starts = np.where(d == 1)[0]
    ends = np.where(d == -1)[0]
    on = ends - starts
    off = starts[1:] - ends[:-1] if len(starts) > 1 else np.array([], dtype=int)
    return on, off


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("--label", default="")
    ap.add_argument("--rel", type=float, default=25.0)
    a = ap.parse_args()
    y, sr = librosa.load(a.wav, sr=22050, mono=True)
    hop = 512
    rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=hop)[0]
    rdb = 20 * np.log10(rms + 1e-12)
    thr = np.percentile(rdb, 95) - a.rel
    act = rdb > thr
    on, off = runs(act)
    if len(on) == 0:
        print("没有有声段")
        return
    med_on = float(np.median(on)) * hop / sr
    med_off = float(np.median(off)) * hop / sr if len(off) else 0.0
    onset = librosa.onset.onset_detect(y=y, sr=sr, hop_length=hop, units="time")
    dur = len(y) / sr
    print("=" * 60)
    print(a.label or a.wav)
    print(f"  时长 {dur:.0f}s｜duty {act.mean():.2f}｜on-run 中位 {med_on:.2f}s（{len(on)} 段）｜"
          f"gap 中位 {med_off:.2f}s（{len(off)} 个）｜staccato 指数 {med_off / (med_on + 1e-9):.2f}｜"
          f"onset {len(onset) / dur:.2f}/s")
    print(f"  on-run 分位：p25 {np.percentile(on,25)*hop/sr:.2f}s  p75 {np.percentile(on,75)*hop/sr:.2f}s  max {on.max()*hop/sr:.2f}s")


if __name__ == "__main__":
    main()
