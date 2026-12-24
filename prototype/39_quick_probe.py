# -*- coding: utf-8 -*-
"""dsh-ear prototype 39 · 快速探针（不拆轨、不用 GPU，约 20–30 秒）

2026-12-23 · 取长补短：dsh-music-ear 有 quick（≈30s）、vlln/dsh-listen 可按特征取、
better-ears 有 audio_probe。我们的全量 ear_analyze 要拆轨（2.4–2.7 分钟）——
这一份是「先看一眼」：
  · 响度（38_loudness_probe）：整体 LUFS / 响度范围 / 真峰值 / 动态 / 立体声
  · 明暗（18_color_probe）：质心 / 高频占比 / 平坦度 / 起音密度 / BPM（单估计器）
  · 调与和声（12_chord_probe → 25_harmony_frame）：调性（Krumhansl 相关）、和弦段、
    和声节奏、最常连、终止式
没有（要拆轨才有）：谁在响 / 主奏 / 音符 / 旋律 / 句法 / 连断 / 鼓骨架 / 听感卡 → ear_analyze

用法: python 39_quick_probe.py <mix.wav> <outdir> [--label NAME] [--ffmpeg ffmpeg]
输出: <outdir>/quick_<label>.txt + quick_<label>.json
      （另把 color_<label>.json / loudness_<label>.json / chords.csv / harmony_frame_<label>.json 写进 outdir）
"""
import argparse
import json
import os
import subprocess
import sys
import time
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def jload(p):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return {}


def run(script, args, env):
    t0 = time.time()
    try:
        r = subprocess.run([PY, "-u", os.path.join(HERE, script)] + args, cwd=HERE, env=env,
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=1800)
        return r.returncode, r.stdout or "", r.stderr or "", time.time() - t0
    except Exception as e:
        return -1, "", repr(e), time.time() - t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("outdir")
    ap.add_argument("--label", default="song")
    ap.add_argument("--ffmpeg", default="ffmpeg")
    a = ap.parse_args()
    wav = os.path.abspath(a.wav)
    outdir = os.path.abspath(a.outdir)
    label = "".join(c if (c.isalnum() or c in "-_.") else "_" for c in a.label)
    os.makedirs(outdir, exist_ok=True)

    env = dict(os.environ)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("PYTHONUTF8", "1")

    steps = {}

    def step(name, script, args):
        code, out, err, sec = run(script, args, env)
        steps[name] = {"code": code, "sec": round(sec, 1)}
        if code != 0:
            tail = ((err or "") + "\n" + (out or "")).strip().splitlines()
            print("⚠ %s 失败：%s" % (name, tail[-1][:200] if tail else "?"), flush=True)
        return code

    step("loudness", "38_loudness_probe.py", [wav, outdir, "--label", label, "--ffmpeg", a.ffmpeg])
    color_p = os.path.join(outdir, "color_%s.json" % label)
    step("color", "18_color_probe.py", [wav, color_p, "--label", label])
    step("chord", "12_chord_probe.py", [wav, outdir, "--win", "2"])
    chords_p = os.path.join(outdir, "chords.csv")
    if os.path.isfile(chords_p):
        step("harmony", "25_harmony_frame.py",
             [chords_p, "--label", label, "--outdir", outdir, "--block", "30"])

    lj = jload(os.path.join(outdir, "loudness_%s.json" % label))
    cj = jload(color_p)
    hf = jload(os.path.join(outdir, "harmony_frame_%s.json" % label))

    L = []
    dur = lj.get("dur") or cj.get("dur")
    L.append("【快速探针 · %s】%s" % (label, ("%d 秒" % round(dur)) if dur else ""))
    L.append("（没拆轨、没用 GPU：只有响度/明暗/密度/速度（单估计）/调与和声——"
             "「谁在响、音符、旋律、句法、鼓骨架、听感卡」要全套 ear_analyze。）")

    # 多响
    b = []
    if lj.get("integrated_lufs") is not None:
        b.append("整体 %s LUFS" % lj["integrated_lufs"])
    if lj.get("lra_lu") is not None:
        b.append("响度范围 %s LU" % lj["lra_lu"])
    if lj.get("true_peak_dbtp") is not None:
        b.append("真峰值 %s dBTP" % lj["true_peak_dbtp"])
    if lj.get("momentary_max_lufs") is not None:
        b.append("短时最大 %s LUFS" % lj["momentary_max_lufs"])
    if lj.get("rms_dbfs") is not None:
        b.append("rms %s dBFS" % lj["rms_dbfs"])
    if lj.get("crest_db") is not None:
        b.append("crest %s dB" % lj["crest_db"])
    if lj.get("clip_pct") is not None:
        b.append("削波 %s%%" % lj["clip_pct"])
    if lj.get("stereo_corr") is not None:
        b.append("立体声相关 %s" % lj["stereo_corr"])
    if lj.get("side_mid_db") is not None:
        b.append("side/mid %s dB" % lj["side_mid_db"])
    if b:
        L.append("· 多响：" + "；".join(b))

    # 明暗
    if cj:
        hi = (cj.get("band_4_8k") or 0) + (cj.get("band_8_11k") or 0)
        L.append("· 明暗：质心 %s Hz（p10–p90 %s–%s）；4 kHz 以上约 %.1f%%；平坦度 %s"
                 % (cj.get("centroid_med"), cj.get("centroid_p10"), cj.get("centroid_p90"), hi * 100, cj.get("flatness_med")))
        s = "· 疏密/速度：起音 %s 个/秒；动态 %s dB（1 秒窗 p95−p5）" % (cj.get("onset_per_s"), cj.get("rms_dyn_db"))
        if cj.get("bpm"):
            s += "；BPM ≈%s（单估计器、没拆鼓轨——拍速可能有半速/倍速歧义，自己数着看）" % cj.get("bpm")
        L.append(s)

    # 调与和声
    key = hf.get("key")
    segs = hf.get("segs") or []
    if key or segs:
        s = []
        if key:
            kt = "调：%s" % key
            if hf.get("key_conf") is not None:
                kt += "（Krumhansl 相关 %.2f" % float(hf["key_conf"])
                ktop = hf.get("key_top") or []
                if len(ktop) > 1:
                    kt += "；次选 %s %.2f" % (ktop[1][0], float(ktop[1][1]))
                kt += "）"
            s.append(kt)
        if segs:
            lens = [float(x["t1"]) - float(x["t0"]) for x in segs]
            s.append("和弦段 %d 段，和声节奏中位 %.1fs" % (len(segs), sorted(lens)[len(lens) // 2]))
            rns = [x.get("rn") for x in segs if x.get("rn")]
            loops = Counter(tuple(rns[i:i + 4]) for i in range(len(rns) - 3)) if len(rns) > 4 else Counter()
            tops = loops.most_common(3)
            if tops:
                s.append("最常连：" + "；".join("–".join(k) + " ×%d" % v for k, v in tops))
            tonic = "I" if str(key or "").lower().endswith("major") else "i"
            vi = sum(1 for i in range(len(rns) - 1) if rns[i] == "V" and rns[i + 1] == tonic)
            tov = sum(1 for i in range(len(rns) - 1) if rns[i + 1] == "V")
            s.append("V→%s %d 次；→V %d 次" % (tonic, vi, tov))
        L.append("· 调与和声：" + "；".join(s))
    L.append("（和声探针粗：2 秒窗、只认三和弦；根音方向比「大/小」可信。")
    L.append(" 调与和声读的是整段混音；全量卡读的是「和声轨」（piano/guitar/other 里最响的一条）——两边可能不一样，以全量卡为准。")
    L.append(" 音色/乐器：没拆轨，谁在响不知道——只到「这一整段混音」的层面。）")

    txt = "\n".join(L) + "\n"
    tp = os.path.join(outdir, "quick_%s.txt" % label)
    open(tp, "w", encoding="utf-8").write(txt)
    qj = {"label": label, "dur": dur, "steps": steps,
          "loudness": lj,
          "color": {k: cj.get(k) for k in ("dur", "centroid_med", "centroid_p10", "centroid_p90",
                                            "flatness_med", "band_4_8k", "band_8_11k",
                                            "rms_dyn_db", "onset_per_s", "bpm") if k in cj},
          "harmony": {"key": key, "key_conf": hf.get("key_conf"), "key_top": hf.get("key_top"),
                      "segs": len(segs)}}
    json.dump(qj, open(os.path.join(outdir, "quick_%s.json" % label), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(txt, flush=True)
    print("->", tp, flush=True)


if __name__ == "__main__":
    main()
