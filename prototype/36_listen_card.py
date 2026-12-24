# -*- coding: utf-8 -*-
"""dsh-ear prototype 36 · 听感卡（前三层 + 关键点 + 怎么读 + 留给你）

2026-12-22 21:05 定：
  只出前三层（初听 / 骨架 / 过程）+ 基础引导 + 乐理分析，**不出结论**；
  「最后才起名字」和「第四层：意义和记忆」留给读卡的 AI；
  不写死、不全是参数、关键点分清楚、最后一行是【留给你】。

用法: python 36_listen_card.py <outdir> [--label NAME] [--stems DIR] [--out FILE]
输入: outdir 里的 structure.csv / notes_v2.jsonl / summary_v2.json / tension.csv /
      chords.csv / harmony_frame_<label>.json / rhythm_motif_<label>.json /
      color_<label>.json / degree_<label>.json / timbre_track_<label>.json /
      praat_intonation_<label>.json / _logs/*.log（phrase / articulation / motif / harmony）
      drums.wav（--stems 或 outdir/stems/htdemucs6s/<label>；没有就跳过鼓骨架）
输出: <outdir>/听感卡.txt（+ 听感卡.json）
"""
import argparse
import csv
import json
import math
import os
import re

import numpy as np

NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
ZH = {"vocals": "人声", "drums": "鼓", "bass": "低音", "other": "铺底",
      "piano": "钢琴", "guitar": "吉他", "strings": "弦乐"}


# ---------- helpers ----------
def jload(p):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return None


def text_of(p):
    try:
        return open(p, encoding="utf-8", errors="replace").read()
    except Exception:
        return ""


def fnum(x):
    try:
        v = float(x)
        return None if v < -200 else v
    except Exception:
        return None


def fmt(t):
    t = int(round(float(t)))
    return "%d:%02d" % (t // 60, t % 60)


def nname(m):
    m = int(round(m))
    return NAMES[m % 12] + str(m // 12 - 1)


def name2midi(nm):
    mm = re.match(r"([A-G]#?)(-?\d)", nm or "")
    return (NAMES.index(mm.group(1)) + (int(mm.group(2)) + 1) * 12) if mm else None


def find_label(d):
    an = jload(os.path.join(d, "analyze_summary.json"))
    if an and an.get("label"):
        return str(an["label"])
    for fn in os.listdir(d):
        m = re.match(r"(?:harmony_frame|degree|color|rhythm_motif|timbre_track|praat_intonation)_(.+?)\.(json|csv)$", fn)
        if m:
            return m.group(1)
    base = os.path.basename(os.path.normpath(d))
    return base[4:] if base.startswith("out_") else base


def find_file(d, prefix, label, exts=("json",)):
    for ext in exts:
        p = os.path.join(d, "%s_%s.%s" % (prefix, label, ext))
        if os.path.isfile(p):
            return p
    for fn in sorted(os.listdir(d)):
        if fn.startswith(prefix + "_") and fn.rsplit(".", 1)[-1] in exts:
            return os.path.join(d, fn)
    for ext in exts:
        p = os.path.join(d, "%s.%s" % (prefix, ext))
        if os.path.isfile(p):
            return p
    return ""


def log_text(d, name):
    txt = text_of(os.path.join(d, "_logs", name + ".log"))
    return txt.split("[STDERR]")[0] if txt else ""


def pct(v, q):
    return float(np.percentile(np.asarray(v, dtype=float), q)) if len(v) else float("nan")


# ---------- structure ----------
def load_structure(d):
    p = os.path.join(d, "structure.csv")
    if not os.path.isfile(p):
        return [], []
    rows = list(csv.DictReader(open(p, encoding="utf-8")))
    stems = [k for k in rows[0].keys() if k not in ("t0", "t1", "mix")]
    for r in rows:
        for k in list(r.keys()):
            r[k] = fnum(r[k])
    return rows, stems


def stem_thresholds(rows, stems):
    thr = {}
    for s in stems:
        v = [r[s] for r in rows if r.get(s) is not None]
        if not v:
            continue
        p90 = pct(v, 90)
        thr[s] = (p90 - 12.0) if p90 > -55 else None
    return thr


def active_flags(rows, stems, thr):
    out = {}
    for s in stems:
        t = thr.get(s)
        out[s] = [bool(r.get(s) is not None and t is not None and r[s] > t) for r in rows]
    return out


def blocks(rows, stems, thr, active, win=15.0):
    """15s 块 → (t0, mix, [接在响的轨], 各轨比例)"""
    if not rows:
        return []
    dur = max((r["t1"] or 0) for r in rows)
    out = []
    for t0 in range(0, int(math.ceil(dur / win)) * int(win), int(win)):
        idx = [i for i, r in enumerate(rows) if t0 <= (r["t0"] or 0) < t0 + win]
        if not idx:
            continue
        on = []
        for s in stems:
            if thr.get(s) is None:
                continue
            frac = sum(active[s][i] for i in idx) / len(idx)
            if frac >= 0.6:
                on.append(s)
        mixv = [rows[i]["mix"] for i in idx if rows[i].get("mix") is not None]
        mix = float(np.mean(mixv)) if mixv else None
        out.append({"t0": t0, "mix": mix, "on": on})
    return out


# ---------- 鼓骨架 ----------
def drum_backbone(drums_path):
    try:
        import librosa
    except Exception:
        return None
    if not drums_path or not os.path.isfile(drums_path):
        return None
    try:
        y, sr = librosa.load(drums_path, sr=22050, mono=True)
    except Exception:
        return None
    hop = 512
    oenv = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop)
    tempo, beats = librosa.beat.beat_track(onset_envelope=oenv, sr=sr, hop_length=hop)
    bt = librosa.frames_to_time(beats, sr=sr, hop_length=hop)
    if len(bt) < 16:
        return None
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=hop))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=2048)
    et = librosa.frames_to_time(np.arange(S.shape[1]), sr=sr, hop_length=hop)

    def band(lo, hi):
        return S[(freqs >= lo) & (freqs < hi)].sum(axis=0)

    kick = band(30, 120)
    snare = band(150, 250)          # 军鼓/拍手的「身」；200-800 和 2-5k 会被踩镲/底鼓咔哒糊住（12-22 试过）
    hat = band(6000, 12000)

    # 按「拍在第几拍」聚合（每小节 4 拍，拍 0..3）
    beat_kick = [[] for _ in range(4)]
    beat_snare = [[] for _ in range(4)]
    slot_hat = [[] for _ in range(16)]
    nbar = (len(bt) - 1) // 4
    for bar in range(nbar):
        for j in range(4):
            bi = bar * 4 + j
            a0, a1 = bt[bi], bt[bi + 1]
            m = (et >= a0) & (et < a1)
            if not m.any():
                continue
            beat_kick[j].append(float(kick[m].mean()))
            beat_snare[j].append(float(snare[m].mean()))
            for q in range(4):
                t0 = a0 + (a1 - a0) * q / 4.0
                t1 = a0 + (a1 - a0) * (q + 1) / 4.0
                mm = (et >= t0) & (et < t1)
                slot_hat[j * 4 + q].append(float(hat[mm].mean()) if mm.any() else 0.0)
    if not beat_kick[0]:
        return None

    def hits(arrs):
        med = [float(np.median(a)) if a else 0.0 for a in arrs]
        mx = max(med) if med else 0
        if mx <= 0:
            return []
        return [i for i, v in enumerate(med) if v > 0.6 * mx]

    kick_hits = hits(beat_kick)
    snare_hits = hits(beat_snare)
    hat_med = [float(np.median(a)) if a else 0.0 for a in slot_hat]
    hmx = max(hat_med) if hat_med else 0
    hat_cov = sum(1 for v in hat_med if hmx > 0 and v > 0.35 * hmx)
    return {"tempo": float(np.atleast_1d(tempo)[0]), "kick_beats": kick_hits,
            "snare_beats": snare_hits, "hat_slots": hat_cov, "bars": nbar}


def beats_txt(idxs):
    if not idxs:
        return "—"
    return "/".join(str(i + 1) for i in idxs)


# ---------- main ----------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--label", default="")
    ap.add_argument("--stems", default="")
    ap.add_argument("--out", default="")
    a = ap.parse_args()

    d = os.path.abspath(a.outdir)
    if not os.path.isdir(d):
        raise SystemExit("找不到 outdir：%s" % d)
    label = a.label or find_label(d)

    rows, stems = load_structure(d)
    thr = stem_thresholds(rows, stems) if rows else {}
    act = active_flags(rows, stems, thr) if rows else {}
    active_stems = [s for s in stems if thr.get(s) is not None]   # 够响的轨（清唱时只剩 vocals）
    blks = blocks(rows, stems, thr, act) if rows else []

    # 文件
    an = jload(os.path.join(d, "analyze_summary.json")) or {}
    notes = []
    np_ = os.path.join(d, "notes_v2.jsonl")
    if os.path.isfile(np_):
        for line in open(np_, encoding="utf-8"):
            if line.strip():
                try:
                    notes.append(json.loads(line))
                except Exception:
                    pass
    sv = jload(os.path.join(d, "summary_v2.json")) or {}
    ten = []
    tp = os.path.join(d, "tension.csv")
    if os.path.isfile(tp):
        for r in csv.DictReader(open(tp, encoding="utf-8")):
            try:
                ten.append((float(r["t"]), float(r["curve"])))
            except Exception:
                pass
    hj = jload(find_file(d, "harmony_frame", label)) or {}
    rj = jload(find_file(d, "rhythm_motif", label)) or {}
    # 31 说「没和声轨 / 没鼓轨」时，别被 outdir 里旧文件骗了（清唱第一次误跑留下的 garbage）
    if an:
        if "harmony" in an and not an.get("harmony"):
            hj = {}
        if "drums" in an and not an.get("drums"):
            rj = {}
    cj = jload(find_file(d, "color", label)) or {}
    dj = jload(find_file(d, "degree", label)) or {}
    luj = jload(find_file(d, "loudness", label)) or {}
    tj = jload(find_file(d, "timbre_track", label)) or {}
    pj = jload(find_file(d, "praat_intonation", label)) or {}
    hlog = log_text(d, "harmony")
    plog = log_text(d, "phrase")
    alog = log_text(d, "articulation")
    mlog = log_text(d, "motif")

    dur = None
    if rows:
        dur = max((r["t1"] or 0) for r in rows)
    if not dur and cj.get("dur"):
        dur = float(cj["dur"])
    if not dur and notes:
        dur = float(notes[-1]["end"])

    # 鼓骨架
    drums_p = ""
    cands = []
    if a.stems:
        cands.append(os.path.join(a.stems, "drums.wav"))
    cands.append(os.path.join(d, "stems", "htdemucs6s", label, "drums.wav"))
    cands.append(os.path.join(os.path.dirname(d), "sep", "htdemucs6s", label, "drums.wav"))
    for c in cands:
        if os.path.isfile(c):
            drums_p = c
            break
    bb = drum_backbone(drums_p) if drums_p else None
    if bb and "drums" not in active_stems:
        bb = None   # drums 轨没声（清唱）：拍点/鼓骨架没意义

    L = []
    P = "· "
    L.append("【听感卡 · %s】%s" % (label, ("%d 秒" % round(dur)) if dur else ""))
    L.append("（只写前三层：初听 / 骨架 / 过程 + 关键点 + 怎么读。它是什么、像什么、让你怎样——最后留给你。）")

    # ======================= 一、初听 =======================
    L.append("")
    L.append("一、初听（感觉登记）")

    # 谁在响
    lead = an.get("lead")
    if not lead and rows:
        mv = [r["mix"] for r in rows if r.get("mix") is not None]
        vv = [r["vocals"] for r in rows if r.get("vocals") is not None]
        if vv and mv and float(np.median(vv)) > float(np.median(mv)) - 35:
            lead = "vocals"
        else:
            cand = [s for s in ("piano", "guitar", "strings", "other") if s in stems]
            lead = max(cand, key=lambda s: np.median([r[s] for r in rows if r.get(s) is not None])) if cand else None
    parts = []
    disp = ([lead] if lead in stems else []) + [s for s in ("drums", "bass", "other", "piano", "guitar", "strings")
                                                if s in stems and s != lead]
    for s in disp:
        v = [r[s] for r in rows if r.get(s) is not None]
        if not v or thr.get(s) is None:
            parts.append("%s 没响" % ZH.get(s, s))
            continue
        f = sum(act[s]) / len(act[s])
        first = next((r["t0"] for i, r in enumerate(rows) if act[s][i] and r["t0"] is not None), None)
        parts.append("%s %d%%%s" % (ZH.get(s, s), round(f * 100),
                                    ("（%s 起）" % fmt(first)) if (first and first > 0.5) else ""))
    if parts:
        L.append(P + "谁在响：主角：%s。" % (ZH.get(lead, lead) if lead else "（没定）"))
        L.append("    " + "｜".join(parts))
    if notes:
        L.append(P + "人声：%s 开口，%s 停（最后一音）。" % (fmt(notes[0]["start"]), fmt(notes[-1]["end"])))
    if active_stems == ["vocals"]:
        L.append(P + "【清唱】只有人声：鼓、低音、铺底、钢琴、吉他、弦乐都没声——下面不写「多快 / 鼓骨架 / 调与和声 / 节奏」；旋律、句法、连断、张力、音色照量。")
    if "strings" not in stems:
        L.append(P + "弦乐：没量（没有 strings 轨——弦乐闸判为几乎没有，或 strings=false；要就 strings=true 重跑）。")
    # 弦乐层
    if "strings" in stems:
        svals = [r["strings"] for r in rows if r.get("strings") is not None]
        mvals = [r["mix"] for r in rows if r.get("mix") is not None]
        if svals and mvals:
            smed = float(np.median(svals))
            mmed = float(np.median(mvals))
            if smed < mmed - 40:
                L.append(P + "弦乐：几乎没有（与 mix 差 %.0f dB）。" % (smed - mmed))
            else:
                actv = [i for i in range(len(rows)) if rows[i].get("strings") is not None and rows[i].get("mix") is not None
                        and rows[i]["strings"] > rows[i]["mix"] - 30]
                frac = (len(actv) / max(1, len(rows))) * 100
                # 活跃段
                segs = []
                for i in actv:
                    t = rows[i]["t0"]
                    if segs and abs(t - segs[-1][1]) <= 5.5:
                        segs[-1][1] = t + 5
                    else:
                        segs.append([t, t + 5])
                stxt = "、".join("%s–%s" % (fmt(s[0]), fmt(s[1])) for s in segs[:4]) or "—"
                L.append(P + "弦乐：中位与 mix 差 %+.0f dB，活跃 %d%%（%s）。" % (smed - mmed, round(frac), stxt))
    elif not rows:
        L.append(P + "弦乐：没量（没有 structure.csv）")

    # 多快（只认鼓轨拍点；没有鼓就不给速度数）
    rt = float(rj.get("tempo") or 0) or None
    cb = float(cj.get("bpm") or 0) or None
    bpm_use, bpm_note = None, ""
    if rt:
        if cb:
            lo, hi = sorted((rt, cb))
            if hi / lo > 1.3:
                bpm_use = rt
                bpm_note = "（两处估 %.1f / %.1f，差太多——取鼓轨拍点的 %.1f）" % (rt, cb, rt)
            else:
                bpm_use = (rt + cb) / 2
                bpm_note = "（两处估 %.1f / %.1f）" % (rt, cb)
        else:
            bpm_use = rt
    if bpm_use:
        cand = "（候选：半速 %.1f / 原值 %.1f / 倍速 %.1f）" % (bpm_use / 2, bpm_use, bpm_use * 2)
        L.append(P + "多快：≈%d BPM%s，按 4/4 数。%s常见参照：60–90 安静/散步，90–120 步行，120–140 快走，140 以上小跑。"
                 % (round(bpm_use), bpm_note, cand))
    elif "drums" in active_stems:
        L.append(P + "多快：没量到（节奏模块没输出——鼓轨有，但拍点没抓稳）。")
    else:
        L.append(P + "多快：没量到（没有鼓/节奏轨——清唱或纯器乐，拍子不给数，靠自己数）。")

    # 多响
    dyn = cj.get("rms_dyn_db") or dj.get("mix_dyn_db")
    if rows:
        lv = max((r for r in rows if r.get("mix") is not None), key=lambda r: r["mix"], default=None)
        qu = min((r for r in blks if r["mix"] is not None and r["mix"] > -40), key=lambda r: r["mix"], default=None) if blks else None
        s = "多响：动态 %s dB；最响 %s（mix %.1f dB）" % (dyn if dyn is not None else "—", fmt(lv["t0"]) if lv else "—", lv["mix"] if lv else float("nan"))
        if qu:
            s += "；最轻的 15 秒在 %s（mix %.1f dB）" % (fmt(qu["t0"]), qu["mix"])
        L.append(P + s + "。")
    elif dyn is not None:
        L.append(P + "多响：动态 %s dB。" % dyn)
    if luj:
        b = []
        if luj.get("integrated_lufs") is not None:
            b.append("整体 %s LUFS" % luj["integrated_lufs"])
        if luj.get("lra_lu") is not None:
            b.append("响度范围 %s LU" % luj["lra_lu"])
        if luj.get("true_peak_dbtp") is not None:
            b.append("真峰值 %s dBTP" % luj["true_peak_dbtp"])
        if luj.get("momentary_max_lufs") is not None:
            b.append("短时最大 %s LUFS" % luj["momentary_max_lufs"])
        if luj.get("rms_dbfs") is not None:
            b.append("rms %s dBFS" % luj["rms_dbfs"])
        if luj.get("crest_db") is not None:
            b.append("crest %s dB" % luj["crest_db"])
        if luj.get("clip_pct") is not None:
            b.append("削波 %s%%" % luj["clip_pct"])
        if luj.get("stereo_corr") is not None:
            b.append("立体声相关 %s" % luj["stereo_corr"])
        if luj.get("side_mid_db") is not None:
            b.append("side/mid %s dB" % luj["side_mid_db"])
        if b:
            L.append(P + "响度（EBU R128，整首）：" + "；".join(b) + "。常见：流媒体平台常做到 −14 LUFS 左右；"
                     "LRA 越大起伏越大；真峰值 > −1 dBTP 算打到顶；削波占比 > 0.01% 值得留意。")

    # 明暗质地
    if cj:
        cen = cj.get("centroid_med")
        hi = (cj.get("band_4_8k") or 0) + (cj.get("band_8_11k") or 0)
        L.append(P + "明暗：质心 %s Hz（p10–p90 %s–%s），4 kHz 以上约 %.1f%%，平坦度 %s。常见：<1.5k 偏暗、1.5–3k 中、>3k 偏亮；平坦度越小越纯、越大越噪。"
                 % (cen, cj.get("centroid_p10"), cj.get("centroid_p90"), hi * 100, cj.get("flatness_med")))
    if tj and len(tj) >= 2:
        k = max(1, len(tj) // 3)

        def mo(key, part):
            vv = [x.get(key) for x in part if isinstance(x.get(key), (int, float))]
            return float(np.mean(vv)) if vv else None
        c0, c1 = mo("centroid", tj[:k]), mo("centroid", tj[-k:])
        if c0 and c1:
            L.append(P + "人声的音色走向：质心 %d → %d Hz（前 1/3 → 后 1/3，%s）。"
                     % (c0, c1, "变暗" if c1 < c0 else "变亮"))

    # 疏密律动
    dens = []
    if cj.get("onset_per_s") is not None:
        dens.append("起音 %s 个/秒" % cj.get("onset_per_s"))
    if bb:
        kn, sn = len(bb["kick_beats"]), len(bb["snare_beats"])
        ktxt = ("底鼓踩着四拍（每拍一下）" if kn == 4
                else "底鼓每小节 %d 下（拍 %s）" % (kn, beats_txt(bb["kick_beats"])))
        stxt = ("拍手/军鼓 %d 下（拍 %s；这项粗，频带会混）" % (sn, beats_txt(bb["snare_beats"]))
                if sn else "拍手/军鼓没量到")
        dens.append("鼓骨架：%s，%s，踩镲 16 格里有 %d 格在敲" % (ktxt, stxt, bb["hat_slots"]))
    if dens:
        L.append(P + "疏密律动：" + "；".join(dens) + "。")

    # 留白
    gaps = re.search(r"气口 (\d+) 个：中位 ([\d.]+)s｜最长 ([\d.]+)s", plog)
    if gaps:
        L.append(P + "留白：句间气口 %s 个，中位 %ss、最长 %ss。" % (gaps.group(1), gaps.group(2), gaps.group(3)))
    else:
        # 用音符的空白近似
        if len(notes) > 2:
            gg = [notes[i]["start"] - notes[i - 1]["end"] for i in range(1, len(notes))]
            gg = [g for g in gg if 0.05 <= g <= 8]
            if gg:
                L.append(P + "留白：音符之间空隙中位 %.2fs、最长 %.2fs。" % (np.median(gg), max(gg)))

    # ======================= 二、骨架 =======================
    L.append("")
    L.append("二、骨架（乐理）")

    # 调与和声
    key = hj.get("key")
    segs = hj.get("segs") or []
    if key or segs:
        s = []
        if key:
            kt = "调：%s" % key
            if hj.get("key_conf") is not None:
                kt += "（Krumhansl 相关 %.2f" % float(hj["key_conf"])
                ktop = hj.get("key_top") or []
                if len(ktop) > 1:
                    kt += "；次选 %s %.2f" % (ktop[1][0], float(ktop[1][1]))
                kt += "）"
            s.append(kt)
        if segs:
            lens = [float(x["t1"]) - float(x["t0"]) for x in segs]
            s.append("和弦段 %d 段，和声节奏中位 %.1fs" % (len(segs), float(np.median(lens))))
        m = re.search(r"出现最多的 4 连（合并后）：\n((?:\s+\S+–\S+.*\n)+)", hlog)
        if m:
            tops = [x.strip() for x in m.group(1).strip().splitlines()[:3]]
            s.append("最常连：" + "；".join(tops))
        else:
            # 从 segs 自己数（合并相同、取 4 连）
            seq = []
            for x in segs:
                rn = x.get("rn") or x.get("chord")
                if not seq or seq[-1] != rn:
                    seq.append(rn)
            from collections import Counter
            cg = Counter(tuple(seq[i:i + 3]) for i in range(len(seq) - 2)) if len(seq) > 3 else Counter()
            tops = cg.most_common(3)
            if tops:
                s.append("最常连：" + "；".join("–".join(k) + " ×%d" % v for k, v in tops))
        cad = re.search(r"(V→i \d+ 次.*|V→I.*)", hlog)
        if cad:
            s.append(cad.group(1).strip())
        L.append(P + "调与和声：" + "；".join([x for x in s if x]) + "。")

    # 旋律
    if notes:
        midis = [n["midi"] for n in notes]
        rng = "%s–%s" % (nname(min(midis)), nname(max(midis)))
        # 音程
        iv = [notes[i]["midi"] - notes[i - 1]["midi"] for i in range(1, len(notes))
              if notes[i]["start"] - notes[i - 1]["end"] < 1.0]
        same = sum(1 for x in iv if x == 0)
        step = sum(1 for x in iv if 0 < abs(x) <= 2)
        leap = sum(1 for x in iv if abs(x) >= 7)
        plo = name2midi(sv.get("p5"))
        phi = name2midi(sv.get("p95"))
        pspan = (phi - plo) if (plo is not None and phi is not None) else None
        s = "音域 %s（%d 个半音；常去的区 %s–%s%s）；%d 个音，中位音长 %.2fs；同音反复 %d、级进 %d、五度以上跳进 %d（共 %d 个相邻音）" % (
            rng, max(midis) - min(midis), sv.get("p5"), sv.get("p95"),
            ("、跨度 %d 个半音" % pspan) if pspan else "", len(notes),
            float(np.median([n["dur"] for n in notes])), same, step, leap, len(iv))
        # 最高音在哪
        top = max(midis)
        ts = []
        for n in notes:
            if n["midi"] == top and (not ts or n["start"] - ts[-1] > 2.5):
                ts.append(n["start"])
        s += "；最高音 %s 落在 %s" % (nname(top), "、".join(fmt(t) for t in ts[:4]))
        L.append(P + "旋律：" + s + "。")
        # 音准
        aa = (pj.get("all") or {}) if pj else {}
        if aa:
            L.append(P + "音准（Praat 逐音）：|偏移|中位 %sc，>15 音分 %d%%，>25 音分 %d%%。"
                     % (aa.get("abs_dev_med"), round((aa.get("frac_gt15") or 0) * 100), round((aa.get("frac_gt25") or 0) * 100)))
    # 句法
    if plog:
        nph = re.search(r"句数 (\d+)（([\d.]+) 句/分钟）", plog)
        lenp = re.search(r"句长：中位 ([\d.]+)s｜最短 ([\d.]+)s｜最长 ([\d.]+)s｜均值 ([\d.]+)s", plog)
        if nph and lenp:
            L.append(P + "句法：%s 句（%s 句/分钟）；句长中位 %ss（最短 %ss、最长 %ss）。"
                     % (nph.group(1), nph.group(2), lenp.group(1), lenp.group(2), lenp.group(3)))

    # 节奏细胞
    if rj or bb:
        s = []
        if rj.get("tempo"):
            s.append("tempo %.1f BPM" % rj["tempo"])
        if rj.get("onsets"):
            s.append("鼓轨起音 %s 个" % rj["onsets"])
        if rj.get("top"):
            s.append("头三个细胞：" + " / ".join("-".join(str(v) for v in c) + "×%d" % n for c, n in rj["top"][:3]))
        if s:
            L.append(P + "节奏：" + "；".join(s) + "。")

    # 连断
    if alog:
        m = re.search(r"duty ([\d.]+)｜on-run 中位 ([\d.]+)s（(\d+) 段）｜gap 中位 ([\d.]+)s（(\d+) 个）｜staccato 指数 ([\d.]+)", alog)
        if m:
            L.append(P + "连断：duty %s，on-run 中位 %ss，gap 中位 %ss，staccato 指数 %s（小=连，大=跳）。"
                     % (m.group(1), m.group(2), m.group(4), m.group(6)))

    # 张力
    if ten:
        vals = [v for _, v in ten]
        imax = int(np.argmax(vals))
        L.append(P + "张力（v1，只能参考）：均 %.2f，p90 %.2f，峰在 %s（%.2f）；谷在 %s（%.2f）。"
                 % (float(np.mean(vals)), pct(vals, 90), fmt(ten[imax][0]), vals[imax],
                    fmt(ten[int(np.argmin(vals))][0]), min(vals)))

    # 动机
    mm = re.findall(r"^\s+\(([^)]+)\)\s+x(\d+)\s+(.+)$", mlog, re.M) if mlog else []
    if mm:
        ivs, cnt, where = mm[0]
        L.append(P + "动机：四音型 (%s) 出现 %s 次（%s）。" % (ivs, cnt, where.strip()))

    # 织体
    if rows:
        meds = {}
        for s in stems:
            v = [r[s] for r in rows if r.get(s) is not None]
            if v:
                meds[s] = float(np.median(v))
        order = sorted(meds, key=lambda s: -meds[s])
        L.append(P + "织体（中位 dB）：" + "｜".join("%s %.1f" % (ZH.get(s, s), meds[s]) for s in order) + "。")

    # ======================= 三、过程 =======================
    L.append("")
    L.append("三、过程（每 15 秒：谁在 / 混音 dB）")
    loud_blks = [b for b in blks if b["mix"] is None or b["mix"] > -40]
    n_sil = len(blks) - len(loud_blks)
    for b in loud_blks:
        on = "·".join(ZH.get(s, s) for s in b["on"]) or "（空）"
        L.append("  %s  %s  | %s dB" % (fmt(b["t0"]), on, ("%.1f" % b["mix"]) if b["mix"] is not None else "—"))
    if n_sil:
        L.append("  （另有 %d 个 15 秒块几乎无声，已略）" % n_sil)
    if notes:
        mb = []
        for b in blks:
            ns = [n for n in notes if b["t0"] <= n["start"] < b["t0"] + 15]
            if ns:
                mm = np.percentile([n["midi"] for n in ns], [5, 95])
                mb.append("%s %s–%s" % (fmt(b["t0"]), nname(mm[0]), nname(mm[1])))
        if mb:
            L.append("旋律带（每 15 秒，人声 p5–p95）：")
            L.append("  " + " · ".join(mb))

    # ======================= 关键点 =======================
    kp = []
    if rows:
        lv = max((r for r in rows if r.get("mix") is not None), key=lambda r: r["mix"], default=None)
        if lv:
            kp.append("最响 %s（mix %.1f dB，5 秒窗）" % (fmt(lv["t0"]), lv["mix"]))
        qb = min((b for b in blks if b["mix"] is not None and b["mix"] > -40),
                 key=lambda b: b["mix"], default=None)
        if qb:
            kp.append("最轻的 15 秒：%s–%s（mix %.1f dB）" % (fmt(qb["t0"]), fmt(qb["t0"] + 15), qb["mix"]))
    if notes:
        midis = [n["midi"] for n in notes]
        top = max(midis)
        ts = []
        for n in notes:
            if n["midi"] == top and (not ts or n["start"] - ts[-1] > 2.5):
                ts.append(n["start"])
        kp.append("最高音 %s：%s" % (nname(top), "、".join(fmt(t) for t in ts[:4])))
    # 鼓/低音进齐
    if rows and "drums" in stems and "bass" in stems:
        both = [rows[i]["t0"] for i in range(len(rows))
                if act.get("drums") and act.get("bass") and act["drums"][i] and act["bass"][i]]
        if both:
            kp.append("鼓和低音都在的时刻从 %s 起" % fmt(both[0]))
    if notes:
        kp.append("人声最后停在 %s（尾音 %s）" % (fmt(notes[-1]["end"]), notes[-1].get("name", "")))
    L.append("")
    L.append("【关键点】")
    for i, k in enumerate(kp[:5], 1):
        L.append("  %d. %s" % (i, k))

    # ======================= 怎么读 =======================
    L.append("")
    L.append("【怎么读】（基础引导；常见对应只是常见，不是判决）")
    refs = []
    if bpm_use:
        refs.append("速度 %d BPM ↔ 心跳/步速（60–90 静；90–120 走；120–140 快走；140+ 跑）" % round(bpm_use))
    if plog:
        m = re.search(r"句长：中位 ([\d.]+)s", plog)
        g = re.search(r"气口中位 ([\d.]+)s", plog)
        if m:
            refs.append("句长中位 %ss ↔ 一口气（长句像绵绵地唱，短句像说话/吟/跳）" % m.group(1))
    if sv:
        refs.append("音域 %s–%s ↔ 人声区（宽=拉开，窄=贴着说）" % (sv.get("min"), sv.get("max")))
    if cj:
        refs.append("质心 %s Hz ↔ 明暗/冷暖；4 kHz 以上 %.0f%% ↔ 尖不尖" % (cj.get("centroid_med"),
                                                                  ((cj.get("band_4_8k") or 0) + (cj.get("band_8_11k") or 0)) * 100))
    if alog:
        m = re.search(r"staccato 指数 ([\d.]+)", alog)
        if m:
            refs.append("staccato %s ↔ 松紧（小=连、大=跳）" % m.group(1))
    for x in refs:
        L.append("· " + x)
    L.append("· 常见对应：大调常被听成敞亮/向上、小调常被听成压着/深一点；快+直拍常被听成“推着走”；"
             "句短常被听成像说话、句长常被听成绵延；跳音多常被听成“蹦”，连音多常被听成“唱”——"
             "这些都只是常见，反过来用也有。")
    if "strings" in stems:
        L.append("· 弦乐层（常见读法）：与 mix 差 <10 dB ≈ 主力/底色，10–20 托底，20–30 点缀，>40 ≈ 没有。")

    # 线索打架（并排摆着，不选边）
    clashes = []
    keytxt = (key or "").lower()
    if bpm_use and "minor" in keytxt:
        if bpm_use >= 120:
            clashes.append("快（%d BPM）× 小调（%s）" % (round(bpm_use), key))
    try:
        if plog and cj and (cj.get("rms_dyn_db") or 0) > 10:
            m = re.search(r"气口中位 ([\d.]+)s", plog)
            if m and float(m.group(1)) < 1.0:
                clashes.append("几乎没有长气口（中位 %ss）× 动态大（%s dB）" % (m.group(1), cj.get("rms_dyn_db")))
        if sv and plog:
            m = re.search(r"句长：中位 ([\d.]+)s", plog)
            lo, hi = name2midi(sv.get("p5")), name2midi(sv.get("p95"))
            if lo and hi and (hi - lo) >= 12 and m and float(m.group(1)) < 1.6:
                clashes.append("主旋律常去 %s–%s（跨 %d 个半音）× 一口气只有 %ss" % (sv.get("p5"), sv.get("p95"), hi - lo, m.group(1)))
    except Exception:
        pass
    if not clashes:
        clashes.append("（这次没有明显对不上的线索）")
    L.append("· 线索打架（并排放着，不替读卡的人选边）：" + "；".join(clashes[:3]))

    # ======================= 口径 / 不确定 =======================
    L.append("")
    L.append("【口径 / 不确定】（读卡之前要知道的边界）")
    L.append("  · 乐器只到轨（人声/鼓/低音/铺底/钢琴/吉他/弦乐）——不做具体乐器名的识别。")
    L.append("  · 音符是单声部 pyin（取主奏轨）：钢琴/合奏多声部只当参考；重唱/和声量不了。")
    L.append("  · 和声探针粗：2 秒一窗、只认三和弦（不认转位/七和弦）——根音方向可信，「大/小」品质弱；调性靠 Krumhansl 相关，相关低就只当线索。")
    L.append("  · 调与和声读的是「和声轨」（piano/guitar/other 里最响的一条），不是整段混音；ear_probe 读的是混音，两边可能不同。")
    L.append("  · 张力 v1 的权重是拍的，只当参考；色彩/程度是代理量；通感词量不了。")
    if bb:
        L.append("  · 鼓骨架按频带粗判（底鼓 30–120 Hz / 军鼓 150–250 Hz / 踩镲 6–12 kHz）：相位可整体平移，不是铁证。")
    if rt and cb and max(rt, cb) / max(1e-9, min(rt, cb)) > 1.3:
        L.append("  · BPM 两处估计打架（%.1f / %.1f）——拍速本身有歧义，自己数着看。" % (rt, cb))
    L.append("  · 所有「常见对应」只是常见，不是判决；同一首歌，不同的人听到的不一样。")

    # ======================= 留给你 =======================
    L.append("")
    L.append("【留给你】它是什么、让你想起什么、你觉得怎样——由读卡的人自己来。同一个人两次听，也未必一样。")

    txt = "\n".join(L) + "\n"
    outp = a.out or os.path.join(d, "听感卡.txt")
    open(outp, "w", encoding="utf-8").write(txt)
    jd = {"label": label, "dur": dur, "lead": lead, "bpm": [rt, cb], "key": key,
          "stems": stems, "blocks": blks, "keypoints": kp, "drum": bb, "loudness": luj, "text": txt}
    json.dump(jd, open(os.path.join(d, "听感卡.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(txt)
    print("->", outp)


if __name__ == "__main__":
    main()
