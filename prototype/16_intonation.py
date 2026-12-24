# -*- coding: utf-8 -*-
"""dsh-ear prototype 16 · 逐音音高偏移（「音调边缘差一点」这件事的正经量）

问题（钢琴奶奶评《心湖》：「她的声音有时候常常在那个音调边缘那里差一点」）：
  「音准」要按**音符**看，不能拿帧算（帧里混着滑音/颤音/气声）。
做法：
  用 notes_v2.jsonl 的每个音符时间窗 → 取窗内 pyin 的 f0 → 算「离最近十二平均律音高多少音分」
  → 每个音符给一个「偏移中位数」(positive=偏高)，再汇总：
  - 全体：|偏移| 中位数/p90、偏移绝对值>15/25/35 音分的比例、偏向（均值）
  - 按音高（midi）：哪些音唱得偏
  - 按时间分段（--sections 传 "a-b,c-d"）
  - 按音符长短（长音 ≥0.5s / 短音）
用法: python 16_intonation.py <vocals.wav> <notes_v2.jsonl> <outdir> [--label X] [--sections "20-80,105-190"]
产物: intonation_<label>.json
"""
import argparse
import json
import os
import numpy as np
import librosa


def nname(m):
    N = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    m = int(round(m))
    return N[m % 12] + str(m // 12 - 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("notes")
    ap.add_argument("outdir")
    ap.add_argument("--label", default="x")
    ap.add_argument("--sections", default="")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    y, sr = librosa.load(a.wav, sr=22050, mono=True)
    hop = 512
    f0, voiced, _ = librosa.pyin(y, fmin=65, fmax=1100, sr=sr, hop_length=hop, frame_length=2048)
    times = librosa.frames_to_time(np.arange(len(f0)), sr=sr, hop_length=hop)
    midi = 69 + 12 * np.log2(np.maximum(f0, 1e-6) / 440.0)
    notes = [json.loads(l) for l in open(a.notes, encoding="utf-8") if l.strip()]

    rows = []
    for nt in notes:
        s, e = nt["start"], nt["end"]
        idx = np.where((times >= s) & (times <= e + hop / sr) & voiced & np.isfinite(midi))[0]
        if len(idx) < 3:
            continue
        d = (midi[idx] - np.round(midi[idx])) * 100.0
        rows.append({
            "start": s, "end": e, "dur": e - s, "midi": int(nt["midi"]), "name": nt["name"],
            "n": int(len(idx)),
            "off_med": float(np.median(d)),           # 音符级偏移（音分，+ = 偏高）
            "abs_med": float(np.median(np.abs(d))),   # 音符内抖动（中位）
            "frac20": float((np.abs(d) > 20).mean()),
            "frac35": float((np.abs(d) > 35).mean()),
        })

    def agg(sub):
        if not sub:
            return None
        off = np.array([r["off_med"] for r in sub])
        ab = np.array([r["abs_med"] for r in sub])
        f20 = np.array([r["frac20"] for r in sub])
        return {
            "n_notes": len(sub),
            "off_med": round(float(np.median(off)), 1),
            "off_mean": round(float(np.mean(off)), 1),
            "off_sd": round(float(np.std(off)), 1),
            "abs_off_med": round(float(np.median(np.abs(off))), 1),
            "abs_off_p90": round(float(np.percentile(np.abs(off), 90)), 1),
            "frac_note_off_gt15": round(float((np.abs(off) > 15).mean()), 3),
            "frac_note_off_gt25": round(float((np.abs(off) > 25).mean()), 3),
            "frac_note_off_gt35": round(float((np.abs(off) > 35).mean()), 3),
            "in_note_abs_med": round(float(np.median(ab)), 1),
            "frac_frames_gt20": round(float(np.mean(f20)), 3),
        }

    res = {"label": a.label, "wav": os.path.basename(a.wav), "all": agg(rows)}
    by_pitch = {}
    for r in rows:
        by_pitch.setdefault(r["midi"], []).append(r)
    res["by_pitch"] = {nname(k): agg(v) for k, v in sorted(by_pitch.items()) if len(v) >= 4}
    long_ = [r for r in rows if r["dur"] >= 0.5]
    short_ = [r for r in rows if r["dur"] < 0.5]
    res["long_ge_0.5s"] = agg(long_)
    res["short_lt_0.5s"] = agg(short_)
    if a.sections:
        secs = {}
        for part in a.sections.split(","):
            lo, hi = part.split("-")
            lo, hi = float(lo), float(hi)
            secs[part] = agg([r for r in rows if lo <= r["start"] < hi])
        res["by_section"] = secs

    json.dump(res, open(os.path.join(a.outdir, "intonation_%s.json" % a.label), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("=" * 60)
    print(a.label, "notes used:", len(rows), "/", len(notes))
    print(json.dumps(res["all"], ensure_ascii=False))
    print("long:", json.dumps(res["long_ge_0.5s"], ensure_ascii=False))
    print("short:", json.dumps(res["short_lt_0.5s"], ensure_ascii=False))
    print("by pitch:")
    for k, v in res["by_pitch"].items():
        print("  %-4s n=%2d  off_med %+5.1f  abs_off_med %5.1f  >25c %.2f" % (
            k, v["n_notes"], v["off_med"], v["abs_off_med"], v["frac_note_off_gt25"]))
    if a.sections:
        print("by section:")
        for k, v in res["by_section"].items():
            if v:
                print("  %-12s n=%2d  off_med %+5.1f  abs_off_med %5.1f  >25c %.2f  in-note abs %5.1f" % (
                    k, v["n_notes"], v["off_med"], v["abs_off_med"], v["frac_note_off_gt25"], v["in_note_abs_med"]))
    print("->", os.path.join(a.outdir, "intonation_%s.json" % a.label))


if __name__ == "__main__":
    main()
