# -*- coding: utf-8 -*-
"""dsh-ear prototype 19 · 「程度词」的量（小忧伤 vs 纠结/盖住）

问题：同是「听出忧伤」，钢琴奶奶评《无中生有》说「**小**忧伤」「有一点」；
       评《心湖》说「纠结、恨不起来爱又不能爱」（更强）。我两次都把程度说错（心湖说轻了、这支说重了）。
思路：程度 = 音乐自己有多「不平」/多「起落」/多「紧」的代理：
  - mix 动态 (1s RMS p95−p5, dB)
  - 人声动态 (有声音帧 RMS p95−p5)
  - 人声音高摆幅 (notes 的 p5–p95 半音跨度)
  - 张力曲线 v1：mean / p90 / max / std / >0.3 占比
  - 亮度起伏 (centroid 的 std/median，来自 out_color JSON，可选)
用法: python 19_degree_probe.py <label> <mix.wav> <vocals.wav> <notes_v2.jsonl> <tension.csv> <out.json> [--color-json PATH]
"""
import argparse
import csv
import json
import numpy as np
import librosa


def rms_db(y, sr, hop=512, frame=2048):
    r = librosa.feature.rms(y=y, frame_length=frame, hop_length=hop)[0]
    return 20 * np.log10(r + 1e-12)


def dyn_1s(db, sr, hop=512):
    n1 = int(sr / hop)
    wins = [float(np.mean(db[i:i + n1])) for i in range(0, len(db) - n1, n1)] if len(db) > n1 else [float(np.mean(db))]
    w = np.array(wins)
    # 只算「有响」的 1 秒窗（比最响窗低 50dB 以上的静音/尾巴不算）——否则静音把动态拉成 200+ dB
    if len(w) and float(w.max()) > -90:
        w = w[w > float(w.max()) - 50.0]
    return float(np.percentile(w, 95) - np.percentile(w, 5))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("label")
    ap.add_argument("mix")
    ap.add_argument("vocals")
    ap.add_argument("notes")
    ap.add_argument("tension")
    ap.add_argument("out")
    ap.add_argument("--color-json", default="")
    a = ap.parse_args()

    ym, sr = librosa.load(a.mix, sr=22050, mono=True)
    mix_db = rms_db(ym, sr)
    mix_dyn = dyn_1s(mix_db, sr)

    yv, _ = librosa.load(a.vocals, sr=22050, mono=True)
    v_db = rms_db(yv, sr)
    top = float(v_db.max())
    v_act = v_db[v_db > top - 30.0]          # 只算歌唱段
    v_dyn = float(np.percentile(v_act, 95) - np.percentile(v_act, 5)) if len(v_act) > 100 else None
    v_level = float(np.median(v_act)) if len(v_act) else None

    notes = [json.loads(l) for l in open(a.notes, encoding="utf-8") if l.strip()]
    ms = np.array([x["midi"] for x in notes], dtype=float)
    pitch_span = float(np.percentile(ms, 95) - np.percentile(ms, 5))
    med_dur = float(np.median([x["dur"] for x in notes]))
    note_rms = np.array([x["rms_db"] for x in notes], dtype=float)
    note_dyn = float(np.percentile(note_rms, 95) - np.percentile(note_rms, 5))

    ten = []
    for r in csv.DictReader(open(a.tension, encoding="utf-8")):
        try:
            ten.append(float(r["curve"]))
        except Exception:
            pass
    t = np.array(ten)
    res = {
        "label": a.label,
        "mix_dyn_db": round(mix_dyn, 1),
        "vocal_dyn_db": round(v_dyn, 1) if v_dyn is not None else None,
        "vocal_level_db": round(v_level, 1) if v_level is not None else None,
        "vocal_pitch_span_st": round(pitch_span, 2),
        "note_med_dur": round(med_dur, 3),
        "note_rms_dyn_db": round(note_dyn, 1),
        "tension_mean": round(float(t.mean()), 3) if len(t) else None,
        "tension_p90": round(float(np.percentile(t, 90)), 3) if len(t) else None,
        "tension_max": round(float(t.max()), 3) if len(t) else None,
        "tension_std": round(float(t.std()), 3) if len(t) else None,
        "tension_gt_0.3": round(float((t > 0.3).mean()), 3) if len(t) else None,
        "tension_gt_0.4": round(float((t > 0.4).mean()), 3) if len(t) else None,
    }
    if a.color_json:
        try:
            c = json.load(open(a.color_json, encoding="utf-8"))
            res["centroid_std_over_med"] = round(c["centroid_std"] / c["centroid_med"], 3)
            res["flatness_med"] = c.get("flatness_med")
        except Exception:
            pass
    json.dump(res, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False))
    print("->", a.out)


if __name__ == "__main__":
    main()
