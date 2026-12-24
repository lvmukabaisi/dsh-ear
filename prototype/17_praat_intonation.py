# -*- coding: utf-8 -*-
"""dsh-ear 17 · 逐音音高偏移（Praat / parselmouth，连续值）

为什么再写一版：16_intonation 用 pyin，输出被量化到 10 音分一档（-10.8/-0.8/9.2…），
分不出「差一点」到底是 5 还是 15 音分。Praat 的 pitch 是连续值。
目标：验钢琴奶奶对《心湖》说的「她的声音有时候常常在那个音调边缘那里差一点」。

做法：对每个 notes_v2 的音符 [start,end] → 取 Praat pitch 在窗内、±100 音分内的帧
      → 相对该音符音高的中位偏移（cents，+ = 偏高）、|偏移| 中位、>15/25/35 音分比例。

用法: python 17_praat_intonation.py <vocals.wav> <notes_v2.jsonl> <outdir> [--label X]
产物: praat_intonation_<label>.json
"""
import argparse
import json
import os
import numpy as np
import parselmouth


def nname(m):
    N = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    m = int(round(m))
    return N[m % 12] + str(m // 12 - 1)


def agg(sub):
    if not sub:
        return None
    dev = np.array([r["dev_med"] for r in sub])
    ab = np.array([r["abs_med"] for r in sub])
    return {
        "n_notes": len(sub),
        "dev_med": round(float(np.median(dev)), 1),
        "dev_mean": round(float(np.mean(dev)), 1),
        "dev_sd": round(float(np.std(dev)), 1),
        "abs_dev_med": round(float(np.median(np.abs(dev))), 1),
        "abs_dev_p75": round(float(np.percentile(np.abs(dev), 75)), 1),
        "abs_dev_p90": round(float(np.percentile(np.abs(dev), 90)), 1),
        "frac_gt10": round(float((np.abs(dev) > 10).mean()), 3),
        "frac_gt15": round(float((np.abs(dev) > 15).mean()), 3),
        "frac_gt25": round(float((np.abs(dev) > 25).mean()), 3),
        "frac_gt35": round(float((np.abs(dev) > 35).mean()), 3),
        "in_note_abs_med": round(float(np.median(ab)), 1),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("notes")
    ap.add_argument("outdir")
    ap.add_argument("--label", default="x")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)

    snd = parselmouth.Sound(a.wav)
    pitch = snd.to_pitch(time_step=0.01, pitch_floor=65.0, pitch_ceiling=1000.0)
    f0 = pitch.selected_array["frequency"]
    tt = pitch.xs()
    notes = [json.loads(l) for l in open(a.notes, encoding="utf-8") if l.strip()]

    rows = []
    for nt in notes:
        s, e, midi_n = nt["start"], nt["end"], nt["midi"]
        idx = np.where((tt >= s) & (tt <= e + 0.02) & (f0 > 0))[0]
        if len(idx) < 3:
            continue
        m = 69 + 12 * np.log2(f0[idx] / 440.0)
        dev = (m - midi_n) * 100.0
        keep = np.abs(dev) <= 100.0
        if keep.sum() < 3:
            continue
        dev = dev[keep]
        rows.append({
            "start": s, "end": e, "dur": e - s, "midi": int(midi_n), "name": nname(midi_n),
            "n": int(len(dev)),
            "dev_med": float(np.median(dev)),
            "abs_med": float(np.median(np.abs(dev))),
            "frac15": float((np.abs(dev) > 15).mean()),
            "frac25": float((np.abs(dev) > 25).mean()),
            "frac35": float((np.abs(dev) > 35).mean()),
        })

    res = {"label": a.label, "wav": os.path.basename(a.wav), "notes_used": len(rows), "notes_total": len(notes),
           "all": agg(rows)}
    res["long_ge_0.5s"] = agg([r for r in rows if r["dur"] >= 0.5])
    res["short_lt_0.5s"] = agg([r for r in rows if r["dur"] < 0.5])
    by_pitch = {}
    for r in rows:
        by_pitch.setdefault(r["midi"], []).append(r)
    res["by_pitch"] = {nname(k): agg(v) for k, v in sorted(by_pitch.items()) if len(v) >= 4}

    out = os.path.join(a.outdir, "praat_intonation_%s.json" % a.label)
    json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("=" * 60)
    print(a.label, "notes used:", len(rows), "/", len(notes))
    print("all :", json.dumps(res["all"], ensure_ascii=False))
    print("long:", json.dumps(res["long_ge_0.5s"], ensure_ascii=False))
    print("short:", json.dumps(res["short_lt_0.5s"], ensure_ascii=False))
    print("by pitch:")
    for k, v in res["by_pitch"].items():
        print("  %-4s n=%2d  dev_med %+6.1f  abs_dev_med %5.1f  >15c %.2f  >25c %.2f" % (
            k, v["n_notes"], v["dev_med"], v["abs_dev_med"], v["frac_gt15"], v["frac_gt25"]))
    print("->", out)


if __name__ == "__main__":
    main()
