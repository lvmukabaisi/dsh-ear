# -*- coding: utf-8 -*-
import argparse, csv, json, os, time
import numpy as np
import librosa

try:
    import parselmouth
    HAVE_PM = True
except Exception:
    HAVE_PM = False


def med(v):
    return float(np.median(v)) if len(v) else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("outdir")
    ap.add_argument("--win", type=float, default=10.0)
    ap.add_argument("--label", default="song")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    T = time.time()
    y, sr = librosa.load(a.wav, sr=22050, mono=True)
    hop, n_fft = 512, 2048
    S = np.abs(librosa.stft(y, n_fft=n_fft, hop_length=hop))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=n_fft)
    rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=hop)[0]
    rdb = 20 * np.log10(rms + 1e-12)
    top = float(rdb.max())
    act = rdb > top - 25.0
    cent = librosa.feature.spectral_centroid(S=S, sr=sr)[0]
    flat = librosa.feature.spectral_flatness(S=S)[0]
    n = min(S.shape[1], len(rms), len(cent), len(flat))
    times = librosa.frames_to_time(np.arange(n), sr=sr, hop_length=hop)
    idx = np.where(act[:n])[0]

    # ---- f0：用 Praat pitch（比 pyin 快 ~25s；只给 H1-H2 定谐波位置）----
    f0_frame = np.full(n, np.nan)
    hnr_t = hnr_v = None
    if HAVE_PM:
        try:
            snd = parselmouth.Sound(a.wav)
            pitch = snd.to_pitch(time_step=0.01, pitch_floor=65.0, pitch_ceiling=1100.0)
            f0p = pitch.selected_array["frequency"]
            tp = pitch.xs()
            j = np.searchsorted(tp, times)
            j = np.clip(j, 0, len(tp) - 1)
            j2 = np.clip(j - 1, 0, len(tp) - 1)
            use2 = np.abs(tp[j2] - times) < np.abs(tp[j] - times)
            jj = np.where(use2, j2, j)
            f0p_sel = f0p[jj]
            ok = f0p_sel > 0
            f0_frame[ok] = f0p_sel[ok]
            h = snd.to_harmonicity_cc(time_step=0.01, minimum_pitch=70.0)
            v = h.values[0]
            hnr_t = h.xs()
            hnr_v = np.where(np.isfinite(v), v, np.nan)
        except Exception as e:
            print("parselmouth 失败:", e)
    print("[20] 读+特征+praat %.1fs" % (time.time() - T), flush=True)

    # ---- tilt：向量化（原版逐帧 np.polyfit 很慢）----
    T2 = time.time()
    band = (freqs >= 100) & (freqs <= 4000)
    x = np.log2(freqs[band])
    xm = x - x.mean()
    denom = float((xm * xm).sum())
    Yb = 20 * np.log10(S[band, :n] + 1e-12)
    ym = Yb.mean(axis=0)
    tilt = np.full(n, np.nan)
    if denom > 0:
        slope = (xm[:, None] * (Yb - ym)).sum(axis=0) / denom
        # 与旧版一致：只在「活跃且有声」的帧上算 tilt
        voiced_frames = np.where(np.isfinite(f0_frame))[0]
        sel = np.intersect1d(idx, voiced_frames)
        tilt[sel] = slope[sel]

    # ---- H1-H2：只对活跃且有声的帧，用 searchsorted 取纯频带 ----
    h1h2 = np.full(n, np.nan)
    for i in idx:
        f = f0_frame[i]
        if not np.isfinite(f) or f <= 0:
            continue
        a1, b1 = np.searchsorted(freqs, (0.75 * f, 1.3 * f))
        a2, b2 = np.searchsorted(freqs, (1.7 * f, 2.3 * f))
        if b1 > a1 and b2 > a2:
            h1h2[i] = 20 * np.log10(S[a1:b1, i].max() / (S[a2:b2, i].max() + 1e-12) + 1e-12)
    print("[20] tilt+H1H2 %.1fs" % (time.time() - T2), flush=True)

    rows = []
    t0 = 0.0
    total = len(y) / sr
    while t0 < total:
        t1 = t0 + a.win
        w = (times >= t0) & (times < t1) & act[:n]
        if w.sum() < 5:
            t0 = t1
            continue
        r = {
            "t0": round(t0, 1), "n_active": int(w.sum()),
            "centroid": round(med(cent[:n][w]), 1),
            "flatness": round(med(flat[:n][w]), 4),
            "h1h2": round(med(h1h2[w][np.isfinite(h1h2[w])]), 2) if np.isfinite(h1h2[w]).any() else None,
            "tilt": round(med(tilt[w][np.isfinite(tilt[w])]), 2) if np.isfinite(tilt[w]).any() else None,
            "rms_db": round(med(rdb[:n][w]), 1),
        }
        if hnr_v is not None:
            ww = (hnr_t >= t0) & (hnr_t < t1) & np.isfinite(hnr_v) & (hnr_v > -40)
            r["hnr"] = round(float(np.median(hnr_v[ww])), 2) if ww.sum() > 5 else None
        rows.append(r)
        t0 = t1

    out = os.path.join(a.outdir, f"timbre_track_{a.label}.csv")
    with open(out, "w", encoding="utf-8", newline="") as fh:
        keys = list(rows[0].keys()) if rows else ["t0"]
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    json.dump(rows, open(os.path.join(a.outdir, f"timbre_track_{a.label}.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("=" * 60)
    print(a.label, "windows", len(rows), "win", a.win, "s")
    print("t0 | centroid | flatness | H1-H2 | tilt | HNR | rms")
    for r in rows:
        print("%5.0f | %7.1f | %7.4f | %5s | %5s | %5s | %6.1f" % (
            r["t0"], r["centroid"], r["flatness"], r["h1h2"], r["tilt"], r.get("hnr"), r["rms_db"]))
    if len(rows) >= 6:
        k = max(1, len(rows) // 3)

        def mean_of(key, part):
            v = [x[key] for x in part if x.get(key) is not None]
            return round(float(np.mean(v)), 2) if v else None

        first, last = rows[:k], rows[-k:]
        print("趋势（前 1/3 → 后 1/3）：")
        for key in ("centroid", "flatness", "h1h2", "tilt", "hnr", "rms_db"):
            print("  %-8s %s → %s" % (key, mean_of(key, first), mean_of(key, last)))
    print("->", out)
    print("[20] total %.1fs" % (time.time() - T), flush=True)


if __name__ == "__main__":
    main()
