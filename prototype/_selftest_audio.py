# -*- coding: utf-8 -*-
"""dsh-ear prototype · 自检（构造已知参数的音频 → 看量得对不对）

2026-12-23 · 取长补短（学 dsh-ears-prosody 的 selfcheck）：
  不拿真歌（没有标准答案）来自测，而是**合成一段参数已知的音频**，让量法把它读回来：
  1. 1 kHz 正弦 −20 dBFS 立体声 → EBU R128 整体响度 ≈ −20 LUFS（±1.5）、真峰值 ≈ −20 dBTP
  2. 120 BPM 的节拍器（每拍一下、每 4 拍重一下）→ 27 的 tempo ≈ 120（±5%）、头号 IOI 细胞 ≈ [1,1,1]
  3. A 大三和弦（A3/C#4/E4 长音）→ 12 的和弦头名含 A
输出：每一行的 ✅/❌ + 退出码（有失败 → 1）。临时文件在 <这里>/../plugin-out/_selftest_audio/

用法: python _selftest_audio.py
"""
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "plugin-out", "_selftest_audio")
SR = 44100


def synth_sine(path, amp=0.1, dur=5.0, freq=1000.0):
    t = np.arange(int(SR * dur)) / SR
    x = amp * np.sin(2 * np.pi * freq * t)
    stereo = np.stack([x, x], axis=1).astype("float32")
    import soundfile as sf
    sf.write(path, stereo, SR)


def synth_clicks(path, bpm=120.0, dur=20.0, accent_every=4):
    n = int(SR * dur)
    x = np.zeros(n, dtype="float32")
    rng = np.random.default_rng(0)
    period = 60.0 / bpm
    click_len = int(SR * 0.03)
    env = np.exp(-np.arange(click_len) / (SR * 0.008))
    k = 0
    t = 0.0
    while t < dur - 0.05:
        i = int(t * SR)
        amp = 1.0 if (k % accent_every == 0) else 0.45
        seg = (rng.standard_normal(click_len) * env * 0.3 * amp).astype("float32")
        x[i:i + click_len] += seg
        k += 1
        t += period
    import soundfile as sf
    sf.write(path, x, SR)


def synth_chord(path, freqs=(220.0, 277.1826, 329.6276), dur=10.0):
    t = np.arange(int(SR * dur)) / SR
    x = np.zeros_like(t)
    for f in freqs:
        x += 0.12 * np.sin(2 * np.pi * f * t)
    stereo = np.stack([x, x], axis=1).astype("float32")
    import soundfile as sf
    sf.write(path, stereo, SR)


def run(script, args):
    e = dict(os.environ)
    e.setdefault("PYTHONIOENCODING", "utf-8")
    e.setdefault("PYTHONUTF8", "1")
    r = subprocess.run([sys.executable, "-u", os.path.join(HERE, script)] + args,
                       cwd=HERE, env=e, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=600)
    return r.returncode, (r.stdout or ""), (r.stderr or "")


def main():
    os.makedirs(OUT, exist_ok=True)
    results = []

    def check(name, ok, detail):
        results.append((name, ok, detail))
        print(("✅ " if ok else "❌ ") + name + "：" + detail)

    # 1) 响度：1 kHz 正弦 −20 dBFS（立体声）→ ≈ −20 LUFS
    p1 = os.path.join(OUT, "sine_-20dBFS.wav")
    synth_sine(p1, amp=0.1, dur=5.0)
    code, out, err = run("38_loudness_probe.py", [p1, OUT, "--label", "selftest_sine"])
    lj = {}
    try:
        lj = json.load(open(os.path.join(OUT, "loudness_selftest_sine.json"), encoding="utf-8"))
    except Exception:
        pass
    v = lj.get("integrated_lufs")
    ok1 = v is not None and abs(v - (-20.0)) <= 1.5
    check("响度（1 kHz 正弦 −20 dBFS → −20 LUFS）", ok1,
          "integrated=%s LUFS，true_peak=%s dBTP（%s）" % (v, lj.get("true_peak_dbtp"), ("exit %d" % code)))
    tp = lj.get("true_peak_dbtp")
    if tp is not None:
        check("真峰值（−20 dBFS 正弦 ≈ −20 dBTP）", abs(tp - (-20.0)) <= 1.0, "true_peak=%s dBTP" % tp)

    # 2) 节拍：120 BPM 节拍器 → tempo ≈ 120、头号 IOI 细胞 ≈ [1,1,1]
    p2 = os.path.join(OUT, "clicks_120bpm.wav")
    synth_clicks(p2)
    code, out, err = run("27_rhythm_motif.py", [p2, "--label", "selftest_click", "--outdir", OUT])
    rj = {}
    try:
        rj = json.load(open(os.path.join(OUT, "rhythm_motif_selftest_click.json"), encoding="utf-8"))
    except Exception:
        pass
    tempo = rj.get("tempo")
    ok2 = tempo is not None and abs(tempo - 120.0) <= 6.0
    check("节奏（120 BPM 节拍器 → tempo≈120）", ok2, "tempo=%s（exit %d）" % (tempo, code))
    top = (rj.get("top") or [[None]])[0][0] if rj.get("top") else None
    ok3 = top is not None and [round(float(x), 2) for x in top[:3]] == [1.0, 1.0, 1.0]
    check("节奏细胞（每拍一下 → IOI 1-1-1）", ok3, "top1=%s" % (top,))

    # 3) 和弦：A 大三和弦长音 → 和弦头名含 A
    p3 = os.path.join(OUT, "chord_A_major.wav")
    synth_chord(p3)
    code, out, err = run("12_chord_probe.py", [p3, OUT, "--win", "2"])
    chords = []
    cp = os.path.join(OUT, "chords.csv")
    if os.path.isfile(cp):
        for line in open(cp, encoding="utf-8").read().splitlines()[1:]:
            c = line.split(",")
            if len(c) > 2:
                chords.append(c[2])
    from collections import Counter
    topc = Counter(chords).most_common(2)
    ok4 = bool(topc) and topc[0][0].startswith("A")
    check("和弦（A 大三和弦 → 头名 A）", ok4, "top=%s（exit %d）" % (topc, code))

    bad = [r for r in results if not r[1]]
    print("\n自检：%d 项 / 失败 %d 项" % (len(results), len(bad)))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
