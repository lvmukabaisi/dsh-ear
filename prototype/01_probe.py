# -*- coding: utf-8 -*-
"""dsh-ear prototype 01 · 底层探针 —— 一首歌的「双轨」

用法: python 01_probe.py <wav> <outdir>

产出（都在 outdir）:
  notes.jsonl   音符积木表：每条一个音（start/end/dur/f0/hz/midi_name/cents/rms_db/vib_cents）
  notes.txt     前 80 个音的简表（给人/模型读）
  cqt.png       连续谱场（时频图，C2–C8，84 个半音带）
  notes.png     音符卷（横轴时间，纵轴音高，条=音符）
  loud.png      响度曲线 + 起音点
  summary.json  汇总（时长/音符数/音域/调性猜测/起音数）
"""
import os
import sys
import json
import argparse
import numpy as np
import librosa
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def midi_to_name(m):
    m = int(round(m))
    return NOTE_NAMES[m % 12] + str(m // 12 - 1)


def segment_notes(times, f0, voiced, rms_db, min_dur=0.08, gap_allow=0.06):
    """把 pyin 的帧拼成音符：连续同一半音（±0.5）的 voiced 帧 → 一个音。"""
    out = []
    cur = None
    def flush():
        nonlocal cur
        if cur is not None:
            out.append(cur)
            cur = None
    for i in range(len(f0)):
        t = float(times[i])
        v = bool(voiced[i]) and not np.isnan(f0[i])
        m = 69 + 12 * np.log2(max(f0[i], 1e-6) / 440.0) if v else None
        mr = int(round(m)) if v else None
        if cur is not None and (not v or mr != cur["midi"]) and (t - cur["end"]) <= gap_allow:
            # 短空/换音：先看是不是同一音的短暂抖动
            if not v and (t - cur["end"]) <= gap_allow:
                continue
        if not v or mr != (cur["midi"] if cur else None):
            if cur is not None:
                # 若这个新帧音高跟 cur 只差 1 个半音且非常短，也当抖动 → 忽略
                if v and cur is not None and abs(mr - cur["midi"]) == 1 and (t - cur["end"]) <= 0.12:
                    cur["_jitter"] = cur.get("_jitter", 0) + 1
                    cur["end"] = t
                    cur["_last_bad"] = True
                    continue
                if v and cur is not None and cur.get("_last_bad") and abs(mr - cur["midi"]) <= 1:
                    continue
            flush()
            if v:
                cur = {"start": t, "end": t, "midi": mr, "_ms": [m], "_rms": [float(rms_db[i])]}
        else:
            cur["end"] = t
            cur["_ms"].append(m)
            cur["_rms"].append(float(rms_db[i]))
            cur.pop("_last_bad", None)
    flush()
    res = []
    for c in out:
        d = c["end"] - c["start"]
        if d < min_dur:
            continue
        ms = np.array(c["_ms"])
        med = float(np.median(ms))
        cents = float(np.median((ms - med) * 100.0))
        vib = float(np.std(ms) * 100.0) if d >= 0.35 else None
        res.append({
            "start": round(c["start"], 3), "end": round(c["end"], 3), "dur": round(d, 3),
            "midi": int(c["midi"]), "name": midi_to_name(c["midi"]),
            "hz": round(float(440 * 2 ** ((med - 69) / 12)), 1),
            "cents": round(cents, 1),
            "rms_db": round(float(np.median(c["_rms"])), 1),
            "vib_cents": round(vib, 1) if vib is not None else None,
        })
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("outdir")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)

    y, sr = librosa.load(a.wav, sr=22050, mono=True)
    dur = len(y) / sr
    hop = 512
    print("load", os.path.basename(a.wav), f"{dur:.1f}s sr={sr}", flush=True)

    rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=hop)[0]
    rms_db = 20 * np.log10(rms + 1e-12)

    oenv = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop)
    onsets = librosa.onset.onset_detect(onset_envelope=oenv, sr=sr, hop_length=hop, units="time")
    print("onsets", len(onsets), flush=True)

    f0, voiced, vprob = librosa.pyin(y, fmin=65, fmax=1100, sr=sr, hop_length=hop, frame_length=2048)
    times = librosa.frames_to_time(np.arange(len(f0)), sr=sr, hop_length=hop)
    print("pyin done, voiced", float(np.mean(voiced)), flush=True)

    notes = segment_notes(times, f0, voiced, rms_db)
    print("notes", len(notes), flush=True)

    # 调性猜测（色度均值 → Krumhansl 大/小调模板）
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=hop, n_chroma=12)
    cm = chroma.mean(axis=1)
    maj = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
    mn = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
    cand = []
    for i in range(12):
        cand.append((float(np.corrcoef(np.roll(maj, i), cm)[0, 1]), NOTE_NAMES[i] + " major"))
        cand.append((float(np.corrcoef(np.roll(mn, i), cm)[0, 1]), NOTE_NAMES[i] + " minor"))
    cand.sort(reverse=True)
    key_guess = cand[0][1]
    print("key guess", key_guess, flush=True)

    # ---- 输出 JSONL ----
    with open(os.path.join(a.outdir, "notes.jsonl"), "w", encoding="utf-8") as fh:
        for n in notes:
            fh.write(json.dumps(n, ensure_ascii=False) + "\n")

    # ---- 小表 ----
    with open(os.path.join(a.outdir, "notes.txt"), "w", encoding="utf-8") as fh:
        fh.write(f"# {os.path.basename(a.wav)}  {dur:.1f}s  音符 {len(notes)} 个\n")
        fh.write("# start   end    dur   音名   Hz    cents  dB   颤(cents)\n")
        for n in notes[:80]:
            fh.write(f"{n['start']:7.2f} {n['end']:7.2f} {n['dur']:5.2f}  {n['name']:<4} {n['hz']:6.1f} {n['cents']:6.1f} {n['rms_db']:6.1f}  {n['vib_cents']}\n")

    # ---- 汇总 ----
    midis = [n["midi"] for n in notes]
    summary = {
        "file": os.path.basename(a.wav), "dur": round(dur, 1),
        "notes": len(notes),
        "note_med_dur": round(float(np.median([n["dur"] for n in notes])), 2) if notes else None,
        "pitch_min": midi_to_name(min(midis)) if midis else None,
        "pitch_max": midi_to_name(max(midis)) if midis else None,
        "pitch_p5": midi_to_name(np.percentile(midis, 5)) if midis else None,
        "pitch_p95": midi_to_name(np.percentile(midis, 95)) if midis else None,
        "onsets": int(len(onsets)),
        "key_guess": key_guess,
        "chroma_mean": [round(float(x), 2) for x in cm],
    }
    with open(os.path.join(a.outdir, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False))

    # ---- 图 1：连续谱场 ----
    cqt = np.abs(librosa.cqt(y, sr=sr, hop_length=hop, fmin=librosa.note_to_hz("C2"), n_bins=84, bins_per_octave=12))
    cqt_db = librosa.amplitude_to_db(cqt, ref=np.max)
    fig = plt.figure(figsize=(18, 6), dpi=110)
    ax = fig.add_subplot(111)
    ax.imshow(cqt_db, origin="lower", aspect="auto", cmap="magma", vmin=-70, vmax=0,
              extent=[0, dur, 0, 84])
    ax.set_yticks(range(0, 84, 12))
    ax.set_yticklabels(["C2", "C3", "C4", "C5", "C6", "C7", "C8"])
    ax.set_xlabel("time (s)")
    ax.set_title(f"dsh-ear probe: CQT (continuous field) - {os.path.basename(a.wav)}")
    fig.tight_layout()
    fig.savefig(os.path.join(a.outdir, "cqt.png"))
    plt.close(fig)

    # ---- 图 2：音符卷 ----
    fig = plt.figure(figsize=(18, 4.5), dpi=110)
    ax = fig.add_subplot(111)
    for n in notes:
        ax.plot([n["start"], n["end"]], [n["midi"], n["midi"]], color="#c0392b", lw=3, solid_capstyle="butt")
    ax.set_xlim(0, dur)
    lo = min(midis) - 2 if midis else 48
    hi = max(midis) + 2 if midis else 84
    ax.set_ylim(lo, hi)
    ax.set_yticks(range(int(lo), int(hi) + 1, 3))
    ax.grid(axis="y", alpha=0.25)
    ax.set_xlabel("time (s)")
    ax.set_title("dsh-ear probe: note roll (notes as bars)")
    fig.tight_layout()
    fig.savefig(os.path.join(a.outdir, "notes.png"))
    plt.close(fig)

    # ---- 图 3：响度 + 起音 ----
    fig = plt.figure(figsize=(18, 3), dpi=110)
    ax = fig.add_subplot(111)
    tt = librosa.frames_to_time(np.arange(len(rms_db)), sr=sr, hop_length=hop)
    ax.plot(tt, rms_db, color="#2c3e50", lw=1)
    for o in onsets:
        ax.axvline(o, color="#c0392b", alpha=0.25, lw=0.6)
    ax.set_xlim(0, dur)
    ax.set_xlabel("time (s)")
    ax.set_ylabel("RMS (dB)")
    ax.set_title("dsh-ear probe: loudness + onsets")
    fig.tight_layout()
    fig.savefig(os.path.join(a.outdir, "loud.png"))
    plt.close(fig)

    print("done ->", a.outdir)


if __name__ == "__main__":
    main()
