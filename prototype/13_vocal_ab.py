# -*- coding: utf-8 -*-
"""dsh-ear prototype 13 · 两版人声对比（同一首歌，不同年代/不同唱法）

问题（来自钢琴奶奶视频标题「同一首歌，14 年后她唱成了两个人」）：
  同一首歌的两次录音，人声到底哪里不一样？我们的量能不能看见「两个人」？

量（都在「有声帧」上取，1s 网格给 evol.csv）：
  f0 中位/5–95 分位（半音，相对 C0=0）/ 音域宽 / 帧间音高移动（cents/s → 滑音+颤音）
  RMS（dB）p5/p95（动态）
  HNR（parselmouth Harmonicity，dB）/ CPP（实倒谱峰）/ H1–H2（未做 F1 校正，先看方向）/ tilt（dB/oct）
  质心 / 1–2k 占比 / 4–8k 占比（亮、穿透、气）
  jitter / shimmer（09 口径）
  节拍：音符核/秒、停顿数（仅作参考）
  长音里的颤音：对 voiced 连续段 ≥1s 的段，f0 去趋势后 FFT 找 4–8Hz 峰 → 颤音率 Hz / 幅度 cents

用法: python 13_vocal_ab.py <vocals_a.wav> <vocals_b.wav> <outdir> [--labels A B]
产物: ab.json / ab.csv / evol_a.csv / evol_b.csv
"""
import os
import json
import argparse
import numpy as np
import librosa

try:
    import parselmouth
    HAVE_PM = True
except Exception:
    HAVE_PM = False


def analyze(path, label):
    y, sr = librosa.load(path, sr=22050, mono=True)
    dur = len(y) / sr
    hop, n_fft = 512, 2048
    S = np.abs(librosa.stft(y, n_fft=n_fft, hop_length=hop))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=n_fft)
    rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=hop)[0]
    rdb = 20 * np.log10(rms + 1e-12)
    top_db = float(rdb.max())
    act = rdb > (top_db - 40)
    f0, voiced, _ = librosa.pyin(y, fmin=70, fmax=1000, sr=sr,
                                 hop_length=hop, frame_length=2048)
    n = min(len(f0), S.shape[1], len(rms), len(rdb))
    f0 = f0[:n]; vo = voiced[:n]; act = act[:n]; S = S[:, :n]; rms = rms[:n]; rdb = rdb[:n]
    use = vo & act & np.isfinite(f0)

    # ---- f0 ----
    f = f0[use]
    midi = 69 + 12 * np.log2(f / 440.0)
    f0_med = float(np.median(f)); f0_p5 = float(np.percentile(f, 5)); f0_p95 = float(np.percentile(f, 95))
    midi_med = float(np.median(midi)); midi_p5 = float(np.percentile(midi, 5)); midi_p95 = float(np.percentile(midi, 95))
    midi_sd = float(np.std(midi))

    # 帧间音高移动（半音/帧 → cents/s）
    dt = hop / sr
    dm = np.abs(np.diff(midi)) / dt * 100.0  # cents/s
    move_cps = float(np.median(dm)) if len(dm) > 3 else None

    # ---- 谱 / 声 ----
    hs = np.where(use)[0]
    centroid = librosa.feature.spectral_centroid(S=S[:, hs], sr=sr)[0] if len(hs) else np.array([])
    cent_med = float(np.median(centroid)) if len(centroid) else None
    P = S ** 2
    tot = P.sum(axis=0) + 1e-12
    band = lambda lo, hi: float(np.median(P[np.ix_((freqs >= lo) & (freqs < hi), hs)].sum(axis=0) / tot[hs])) if len(hs) else None
    r12, r48 = band(1000, 2000), band(4000, 8000)

    h1h2, tilt, cpp = [], [], []
    for i in hs:
        fq = f0[i]
        idx1 = (freqs > 0.75 * fq) & (freqs < 1.3 * fq)
        idx2 = (freqs > 1.7 * fq) & (freqs < 2.3 * fq)
        if idx1.sum() and idx2.sum():
            m1 = S[idx1, i].max(); m2 = S[idx2, i].max()
            h1h2.append(20 * np.log10(m1 / (m2 + 1e-12) + 1e-12))
        idx = (freqs >= 100) & (freqs <= 4000)
        if idx.sum() > 10:
            x = np.log2(freqs[idx]); yv = 20 * np.log10(S[idx, i] + 1e-12)
            tilt.append(np.polyfit(x, yv, 1)[0])
        c = np.fft.irfft(np.log(np.abs(np.fft.rfft(S[:, i], 1024)) + 1e-12))
        q = np.arange(len(c)) / sr
        b = (q > 0.002) & (q < 0.02)
        if b.sum() > 5:
            seg = c[b]; cpp.append(seg.max() - np.median(seg))
    med = lambda v: float(np.median(v)) if v else None
    H1H2, TILT, CPP = med(h1h2), med(tilt), med(cpp)

    # HNR（parselmouth）
    hnr = None
    hnr_evol = None
    if HAVE_PM:
        try:
            snd = parselmouth.Sound(path)
            h = snd.to_harmonicity_cc(time_step=0.01, minimum_pitch=70.0)
            hv = h.values[0]
            hv = hv[np.isfinite(hv) & (hv > -50)]
            if len(hv):
                hnr = float(np.median(hv))
            hnr_evol = np.where(np.isfinite(h.values[0]), h.values[0], np.nan)
        except Exception as e:
            print("parselmouth fail:", e)

    # ---- 动态 ----
    vr = rdb[use]
    rms_p5 = float(np.percentile(vr, 5)) if len(vr) else None
    rms_p95 = float(np.percentile(vr, 95)) if len(vr) else None
    rms_med = float(np.median(vr)) if len(vr) else None
    rms_top = top_db

    # ---- 颤音：>=0.8s 连续 voiced 段 ----
    vib_rate, vib_ext = [], []
    i = 0
    while i < n:
        if use[i]:
            j = i
            while j < n and use[j]:
                j += 1
            seg = 69 + 12 * np.log2(f0[i:j] / 440.0)
            tseg = (j - i) * dt
            if tseg >= 0.8 and len(seg) > 16:
                t = np.arange(len(seg)) * dt
                p = np.polyfit(t, seg, 1)
                det = seg - np.polyval(p, t)
                det = det - det.mean()
                w = np.hanning(len(det))
                sp = np.abs(np.fft.rfft(det * w, 4096))
                fr = np.fft.rfftfreq(4096, dt)
                bandv = (fr >= 4.0) & (fr <= 8.0)
                if bandv.sum() and sp[bandv].max() > 0:
                    k = np.argmax(sp[bandv]); freq_peak = fr[bandv][k]
                    # 峰值相对全谱中位能量的显著性
                    medsp = np.median(sp) + 1e-12
                    if sp[bandv][k] / medsp > 6:
                        vib_rate.append(float(freq_peak))
                        vib_ext.append(float(4 * np.pi * det.std() * 100))  # 近似峰-峰 cents
            i = j
        else:
            i += 1

    # ---- 音符核/停顿（09 口径）----
    from scipy.signal import find_peaks
    k = 5
    sm = np.convolve(rms, np.ones(k) / k, mode="same")
    pk, _ = find_peaks(sm, height=0.15 * sm.max(), distance=int(0.12 * sr / hop))
    nuclei_s = len(pk) / dur
    silent = ~act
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

    # ---- 1s 网格演化 ----
    grid = []
    for t0 in np.arange(0, dur, 1.0):
        a = int(t0 / dt); b = min(n, int((t0 + 1.0) / dt))
        if a >= n:
            break
        m = use[a:b]
        row = {"t": float(t0)}
        if m.sum():
            mm = 69 + 12 * np.log2(f0[a:b][m] / 440.0)
            row["f0_midi"] = float(np.median(mm))
        else:
            row["f0_midi"] = None
        row["rms_db"] = float(np.median(rdb[a:b][m])) if m.sum() else None
        row["centroid"] = float(np.median(librosa.feature.spectral_centroid(S=S[:, a:b], sr=sr)[0])) if b > a else None
        row["voiced_frac"] = float(m.mean()) if b > a else 0.0
        grid.append(row)

    # ---- jitter / shimmer ----
    vf = f0[use]
    jit = float(np.mean(np.abs(np.diff(vf))) / (np.mean(vf) + 1e-9) * 100) if len(vf) > 3 else None
    a = rms[use]
    shim = float(np.mean(np.abs(np.diff(a))) / (np.mean(a) + 1e-9) * 100) if len(a) > 3 else None

    res = {
        "label": label, "dur": round(dur, 2),
        "voiced_frac": round(float(use.mean()), 3),
        "f0_med_hz": round(f0_med, 1), "f0_p5_hz": round(f0_p5, 1), "f0_p95_hz": round(f0_p95, 1),
        "midi_med": round(midi_med, 2), "midi_p5": round(midi_p5, 2), "midi_p95": round(midi_p95, 2),
        "range_sem": round(midi_p95 - midi_p5, 2), "midi_sd": round(midi_sd, 2),
        "move_cps": round(move_cps, 1) if move_cps else None,
        "centroid_med": round(cent_med, 1) if cent_med else None,
        "band_1_2k": round(r12, 4) if r12 else None, "band_4_8k": round(r48, 4) if r48 else None,
        "h1h2": round(H1H2, 2) if H1H2 else None, "tilt": round(TILT, 2) if TILT else None,
        "cpp": round(CPP, 3) if CPP else None, "hnr_pm": round(hnr, 2) if hnr else None,
        "rms_top_db": round(rms_top, 1), "rms_p5": round(rms_p5, 1) if rms_p5 else None,
        "rms_p95": round(rms_p95, 1) if rms_p95 else None,
        "nuclei_s": round(nuclei_s, 2), "pause_n": runs,
        "jitter": round(jit, 2) if jit else None, "shimmer": round(shim, 2) if shim else None,
        "vib_n": len(vib_rate),
        "vib_rate_hz": round(float(np.median(vib_rate)), 2) if vib_rate else None,
        "vib_ext_cents": round(float(np.median(vib_ext)), 1) if vib_ext else None,
    }
    return res, grid


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("outdir")
    ap.add_argument("--labels", nargs=2, default=["A", "B"])
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    ra, ga = analyze(a.a, a.labels[0])
    rb, gb = analyze(a.b, a.labels[1])
    json.dump([ra, rb], open(os.path.join(a.outdir, "ab.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    hdr = ["t", "f0_midi", "rms_db", "centroid", "voiced_frac"]
    for g, nm in ((ga, "evol_a.csv"), (gb, "evol_b.csv")):
        with open(os.path.join(a.outdir, nm), "w", encoding="utf-8") as fh:
            fh.write(",".join(hdr) + "\n")
            for r in g:
                fh.write(",".join("" if r[k] is None else (("%.2f" % r[k]) if isinstance(r[k], float) else str(r[k])) for k in hdr) + "\n")
    print("\n" + "=" * 60)
    for r in (ra, rb):
        print("\n--", r["label"], "--")
        for k, v in r.items():
            if k != "label":
                print("  %-14s %s" % (k, v))
    print("\n->", a.outdir)


if __name__ == "__main__":
    main()
