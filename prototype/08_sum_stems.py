# -*- coding: utf-8 -*-
"""08 · 六轨各轨/混音/人声 的响度速查（《海底》那组）。
路径相对本脚本：..\out_混音\...（原先把本机绝对路径写死，2026-12-22 清理成相对路径）。
用法: python 08_sum_stems.py [stems目录] [mix.wav] [polarformer人声.wav]
"""
import os
import numpy as np
import librosa

HERE = os.path.dirname(os.path.abspath(__file__))
base = os.environ.get("EIGHT_BASE") or os.path.join(HERE, "out_混音", "msst_htdemucs6s", "haidi_mix")
mix_path = os.environ.get("EIGHT_MIX") or os.path.join(HERE, "out_混音", "haidi_mix.wav")
pf_path = os.environ.get("EIGHT_PF") or os.path.join(HERE, "out_混音", "msst_polarformer", "haidi_mix", "vocals.wav")
import sys
if len(sys.argv) > 1: base = sys.argv[1]
if len(sys.argv) > 2: mix_path = sys.argv[2]
if len(sys.argv) > 3: pf_path = sys.argv[3]

files = ['vocals', 'drums', 'bass', 'other', 'guitar', 'piano']


def rdb(y, sr, t0=None, t1=None):
    if t0 is not None:
        y = y[int(t0 * sr):int(t1 * sr)]
    return round(float(20 * np.log10(np.sqrt(np.mean(y ** 2)) + 1e-12)), 1)


print('stem | overall | 0-10 | 110-130 | 10-20 | 20-30')
for f in files:
    p = os.path.join(base, f + '.wav')
    if not os.path.isfile(p):
        continue
    y, sr = librosa.load(p, sr=22050, mono=True)
    print(f.ljust(6), rdb(y, sr), rdb(y, sr, 0, 10), rdb(y, sr, 110, 130), rdb(y, sr, 10, 20), rdb(y, sr, 20, 30))
if os.path.isfile(mix_path):
    mix, sr = librosa.load(mix_path, sr=22050, mono=True)
    print('mix   ', rdb(mix, sr))
if os.path.isfile(pf_path):
    y, _ = librosa.load(pf_path, sr=22050, mono=True)
    print('polarformer vocal', rdb(y, sr))
