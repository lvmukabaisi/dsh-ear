# -*- coding: utf-8 -*-
"""dsh-ear prototype 15 · 一首歌的「时间轴卡片」（给听后感用）
用法: python 15_song_card.py <outdir> [--win 15]
读 notes_v2.jsonl / tension.csv / chords.csv / structure.csv
输出: card.txt（每 win 秒一行：人声音符数/音高中位/最高最低、张力均值、各轨 dB、主要和弦）
"""
import argparse
import csv
import json
import os
import numpy as np

NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def nname(m):
    m = int(round(m))
    return NAMES[m % 12] + str(m // 12 - 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--win", type=float, default=15.0)
    a = ap.parse_args()
    d = a.outdir
    notes = [json.loads(l) for l in open(os.path.join(d, "notes_v2.jsonl"), encoding="utf-8") if l.strip()]
    ten = [(float(r["t"]), float(r["curve"])) for r in csv.DictReader(open(os.path.join(d, "tension.csv"), encoding="utf-8"))]
    chords = []
    _cp = os.path.join(d, "chords.csv")
    if os.path.isfile(_cp):
        chords = [(float(r["t0"]), float(r["t1"]), r["chord"], float(r["mean_cos"]))
                  for r in csv.DictReader(open(_cp, encoding="utf-8"))]
    st = list(csv.DictReader(open(os.path.join(d, "structure.csv"), encoding="utf-8")))
    durs = [float(x["dur"]) for x in notes]
    print("notes=%d med_dur=%.3f  span %.1f-%.1f" % (len(notes), float(np.median(durs)), notes[0]["start"], notes[-1]["end"]))
    print("%5s | %4s | %-9s %-9s | %5s | %6s | %s" % ("t", "n", "p5", "p95", "ten", "mix", "other/drums/bass | chords"))
    tmax = max([float(x["t1"]) for x in st] + [notes[-1]["end"]])
    lines = []
    for t0 in np.arange(0, tmax, a.win):
        t1 = t0 + a.win
        ns = [x for x in notes if t0 <= x["start"] < t1]
        ts = [v for t, v in ten if t0 <= t < t1]
        ss = [x for x in st if float(x["t0"]) >= t0 and float(x["t0"]) < t1]
        ch = {}
        for c0, c1, cname, cos in chords:
            ov = min(c1, t1) - max(c0, t0)
            if ov > 0:
                ch[cname] = ch.get(cname, 0) + ov
        chs = sorted(ch.items(), key=lambda kv: -kv[1])[:3]
        voice = " ".join("")
        if ns:
            ms = [x["midi"] for x in ns]
            p5, p95 = np.percentile(ms, 5), np.percentile(ms, 95)
            rng = "%s-%s" % (nname(p5), nname(p95))
        else:
            rng = "  -  "
        mix = np.mean([float(x["mix"]) for x in ss]) if ss else float("nan")
        oth = np.mean([float(x["other"]) for x in ss]) if ss else float("nan")
        dru = np.mean([float(x["drums"]) for x in ss]) if ss else float("nan")
        bas = np.mean([float(x["bass"]) for x in ss]) if ss else float("nan")
        tenm = np.mean(ts) if ts else float("nan")
        line = "%5.0f | %4d | %-9s | %5.2f | %6.1f | o%6.1f d%6.1f b%6.1f | %s" % (
            t0, len(ns), rng, tenm, mix, oth, dru, bas, " ".join("%s(%.0f)" % (k, v) for k, v in chs))
        lines.append(line)
        print(line)
    with open(os.path.join(d, "card.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    # 最高音/最低音在哪
    sorted_hi = sorted(notes, key=lambda x: -x["midi"])[:8]
    sorted_lo = sorted(notes, key=lambda x: x["midi"])[:8]
    print("highest:", [(x["name"], x["start"], x["dur"], x["rms_db"]) for x in sorted_hi])
    print("lowest :", [(x["name"], x["start"], x["dur"], x["rms_db"]) for x in sorted_lo])
    # 最长音
    lng = sorted(notes, key=lambda x: -x["dur"])[:8]
    print("longest:", [(x["name"], x["start"], x["dur"]) for x in lng])
    # 音程跳动最大
    iv = []
    for i in range(1, len(notes)):
        gap = notes[i]["start"] - notes[i - 1]["end"]
        if gap <= 1.0:
            iv.append((abs(notes[i]["midi"] - notes[i - 1]["midi"]), notes[i - 1]["name"], notes[i]["name"],
                       notes[i]["start"]))
    iv.sort(reverse=True)
    print("biggest intervals:", iv[:8])


if __name__ == "__main__":
    main()
