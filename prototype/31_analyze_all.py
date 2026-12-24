# -*- coding: utf-8 -*-
"""dsh-ear prototype 31 · 并行总装（一条命令把「量」全跑完）

输入：mix.wav + htdemucs6s 分轨目录（+ 可选 bowed strings 的 strings.wav）
输出：outdir 里全部产物（notes/tension/praat/structure/color/degree/chord/harmony/
      rhythm/articulation/timbre/motif/phrase/card）+ analyze_summary.txt/json
      + 听感卡.txt/json（36_listen_card.py）

为什么要它：
  之前一步一步调 13 个工具，每个都 new 一个 python 进程、重新 import librosa、重新读同一段 wav；
  串行 94s。这里按依赖关系并行跑（默认 6 路），依赖：notes → tension/praat/motif/phrase；
  chord → harmony；tension+color → degree；全部 → card。16 核机器上墙钟≈最慢的一步。

⚠️ 2026-12-22 21:32：不做乐器名识别（AST/AudioSet 已撤，省时省内存）。
   乐器只到「哪一轨在响」——vocals/drums/bass/other/piano/guitar/strings。

用法:
  python 31_analyze_all.py <mix.wav> <stems 目录> <outdir> [--strings <strings.wav>]
       [--label NAME] [--jobs 6]
"""
import argparse
import concurrent.futures as cf
import csv
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def wav_info(path, win=5.0):
    """(时长s, 窗口dB 的中位, 最大) —— 用 soundfile 分块读，不加载整首。"""
    import numpy as np
    import soundfile as sf
    with sf.SoundFile(path) as f:
        sr = f.samplerate
        block = max(1, int(sr * win))
        dbs = []
        while True:
            x = f.read(block, dtype="float32", always_2d=True)
            if len(x) == 0:
                break
            rms = float(np.sqrt(np.mean(x.astype("float64") ** 2)))
            dbs.append(20 * np.log10(rms + 1e-12))
        dur = f.frames / float(sr)
    return round(dur, 2), (round(float(np.median(dbs)), 1) if dbs else -120.0), (
        round(float(max(dbs)), 1) if dbs else -120.0)


def read_json(p, default=None):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return default


def read_text(p):
    try:
        return open(p, encoding="utf-8", errors="replace").read()
    except Exception:
        return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mix")
    ap.add_argument("stems")
    ap.add_argument("outdir")
    ap.add_argument("--strings", default="")
    ap.add_argument("--label", default="song")
    ap.add_argument("--jobs", type=int, default=6)
    a = ap.parse_args()

    mix = os.path.abspath(a.mix)
    stems_dir = os.path.abspath(a.stems)
    outdir = os.path.abspath(a.outdir)
    label = "".join(c if (c.isalnum() or c in "-_.") else "_" for c in a.label)
    os.makedirs(outdir, exist_ok=True)
    logdir = os.path.join(outdir, "_logs")
    os.makedirs(logdir, exist_ok=True)

    env = dict(os.environ)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("PYTHONUTF8", "1")

    # ---------- 看有哪些轨、谁在响 ----------
    stems = {}
    for nm in ["vocals", "drums", "bass", "other", "piano", "guitar"]:
        p = os.path.join(stems_dir, nm + ".wav")
        if os.path.isfile(p):
            stems[nm] = p
    if a.strings and os.path.isfile(a.strings):
        stems["strings"] = os.path.abspath(a.strings)
    if not stems:
        print("❌ 分轨目录里没有 wav：", stems_dir)
        raise SystemExit(2)

    t_all = time.time()
    dur, mix_med, _ = wav_info(mix)
    st_info = {}
    for nm, p in stems.items():
        _, med, mx = wav_info(p)
        st_info[nm] = {"path": p, "med_db": med, "max_db": mx}

    def db(nm):
        return st_info[nm]["med_db"] if nm in st_info else -200.0

    def audible(nm):
        """轨够不够响：比 mix 中位低不到 35 dB 才算「在」。清唱时乐器轨都 −80 dB 以下。"""
        return nm in st_info and st_info[nm]["med_db"] > mix_med - 35.0

    vocals_ok = audible("vocals")
    lead = "vocals" if vocals_ok else None
    if not lead:
        inst_c = [k for k in ("piano", "guitar", "strings", "other") if audible(k)]
        if inst_c:
            lead = max(inst_c, key=db)
    harm_c = [k for k in ("piano", "guitar", "other") if audible(k)]
    harmony = max(harm_c, key=db) if harm_c else None
    drums = "drums" if audible("drums") else None

    # 清唱/无鼓：上一轮留下的 chords.csv / harmony_frame / rhythm_motif 是过期垃圾 —— 清掉
    if not harmony:
        for p in (os.path.join(outdir, "chords.csv"), os.path.join(outdir, f"harmony_frame_{label}.json")):
            if os.path.isfile(p):
                os.remove(p)
    if not drums:
        for p in (os.path.join(outdir, f"rhythm_motif_{label}.json"), os.path.join(outdir, f"rhythm_motif_{label}.csv")):
            if os.path.isfile(p):
                os.remove(p)
    print(f"[31] {label}: {dur:.0f}s；mix {mix_med} dB；lead={lead}（vocals_ok={vocals_ok}）"
          f"；harmony={harmony}；drums={drums}；轨=" + ",".join(stems), flush=True)

    # ---------- 任务图 ----------
    tasks = []

    def add(name, script, args, deps=()):
        tasks.append({"name": name, "cmd": [PY, "-u", os.path.join(HERE, script)] + args,
                      "deps": list(deps), "out": None, "sec": None, "code": None})

    notes_ok = bool(lead)
    if notes_ok:
        add("notes", "03_notes_v2.py", [lead and stems[lead] or "", outdir])
    add("timbre", "20_timbre_track.py",
        [lead and stems[lead] or mix, outdir, "--win", "10", "--label", label]) if lead else None
    sargs = ["--dir", stems_dir, "--outdir", outdir, "--mix", mix]
    if a.strings and os.path.isfile(a.strings):
        sargs += ["--strings", os.path.abspath(a.strings)]
    add("structure", "11_structure_probe.py", sargs)
    add("color", "18_color_probe.py",
        [mix, os.path.join(outdir, f"color_{label}.json"), "--label", label, "--stems-dir", stems_dir])
    add("loudness", "38_loudness_probe.py", [mix, outdir, "--label", label])
    if harmony:
        add("chord", "12_chord_probe.py", [stems[harmony], outdir, "--win", "2"])
    if lead:
        add("articulation", "26_articulation.py", [stems[lead], "--label", label])
    if drums:
        add("rhythm", "27_rhythm_motif.py", [stems[drums], "--label", label, "--outdir", outdir])

    if notes_ok:
        notes_p = os.path.join(outdir, "notes_v2.jsonl")
        add("tension", "10_tension_curve.py", [notes_p, outdir], deps=["notes"])
        add("praat", "17_praat_intonation.py", [stems[lead], notes_p, outdir, "--label", label], deps=["notes"])
        add("motif", "21_motif_repeat.py", [notes_p, "--n", "4", "--top", "8"], deps=["notes"])
        add("phrase", "29_phrase_probe.py", [notes_p, "--label", label], deps=["notes"])
    if harmony:
        add("harmony", "25_harmony_frame.py",
            [os.path.join(outdir, "chords.csv"), "--label", label, "--outdir", outdir, "--block", "30"],
            deps=["chord"])
    if notes_ok and harmony:
        dargs = [label, mix, stems[lead], os.path.join(outdir, "notes_v2.jsonl"),
                 os.path.join(outdir, "tension.csv"), os.path.join(outdir, f"degree_{label}.json"),
                 "--color-json", os.path.join(outdir, f"color_{label}.json")]
        add("degree", "19_degree_probe.py", dargs, deps=["tension", "color"])
    card_deps = [d for d in ("notes", "tension", "chord", "structure") if any(t["name"] == d for t in tasks)]
    if notes_ok:
        add("card", "15_song_card.py", [outdir, "--win", "15"], deps=card_deps)

    # ---------- 调度（依赖满足才发，最多 jobs 路） ----------
    def run_task(t):
        t0 = time.time()
        try:
            r = subprocess.run(t["cmd"], cwd=HERE, env=env, capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=1800)
            code, out, err = r.returncode, r.stdout or "", r.stderr or ""
        except Exception as e:
            code, out, err = -1, "", repr(e)
        sec = time.time() - t0
        open(os.path.join(logdir, t["name"] + ".log"), "w", encoding="utf-8").write(
            (out or "") + "\n[STDERR]\n" + (err or ""))
        return code, out, err, sec

    max_workers = max(1, int(a.jobs))
    tasks2 = tasks
    by_name = {t["name"]: t for t in tasks2}
    pending = list(tasks2)
    running = {}
    finished, skipped = set(), set()
    results = {}
    with cf.ThreadPoolExecutor(max_workers=max_workers) as pool:
        while pending or running:
            issued = False
            for t in list(pending):
                deps = [d for d in t["deps"] if d in by_name]
                if any(d in skipped for d in deps):
                    pending.remove(t)
                    skipped.add(t["name"])
                    print(f"[31] 跳过 {t['name']}（依赖失败）", flush=True)
                    continue
                if all(d in finished for d in deps) and len(running) < max_workers:
                    pending.remove(t)
                    running[t["name"]] = pool.submit(run_task, t)
                    issued = True
            if not running:
                if pending and not issued:
                    # 还有依赖成环/永远不就绪的 → 跳过
                    for t in pending:
                        skipped.add(t["name"])
                    pending.clear()
                break
            done, _ = cf.wait(list(running.values()), return_when=cf.FIRST_COMPLETED)
            for nm in list(running):
                f = running[nm]
                if f in done:
                    code, out, err, sec = f.result()
                    t = by_name[nm]
                    results[nm] = {"code": code, "out": out, "err": err, "sec": sec}
                    t["out"], t["code"], t["sec"] = out, code, sec
                    del running[nm]
                    if code == 0:
                        finished.add(nm)
                    else:
                        skipped.add(nm)
                    print(f"[31] {nm:12s} {sec:6.1f}s exit {code}"
                          + ("" if code == 0 else "  " + (err or out).strip().splitlines()[-1][:120]), flush=True)

    total = time.time() - t_all

    # ---------- 汇总 ----------
    def L(nm):
        return (results.get(nm) or {}).get("out", "") or ""

    lines = []
    lines.append(f"dsh-ear · 全量分析（{label}，{dur:.0f}s；墙钟 {total:.0f}s；lead={lead or '-'}，和声轨={harmony or '-'}）")
    if lead and lead != "vocals":
        lines.append(f"⚠ 没有可用人声（vocals 太轻/不存在）→ 音符/音高/音色轨迹量的是主奏轨（{lead}）；钢琴等多声部用单声部 pyin，只当参考")
    if vocals_ok and not harmony and not drums:
        lines.append("⚠ 只有人声（清唱/阿卡贝拉）：鼓、低音、和声轨都没声——按清唱读（旋律/句法/连断/张力/音色照量；不量和声/节奏/鼓）")
    else:
        if not harmony:
            lines.append("⚠ 没有可用的和声轨（piano/guitar/other 都太轻）→ 和声框架/调性不量")
        if not drums:
            lines.append("⚠ 没有可用的鼓轨 → 节奏/鼓骨架不量")

    # 和声
    if "harmony" in finished:
        hl = [x.strip() for x in L("harmony").splitlines() if x.strip() and "====" not in x]
        lines.append("【和声框架】")
        lines += hl[:14]
    elif harmony:
        lines.append("【和声框架】（没跑成）")

    # 节奏
    rj = read_json(os.path.join(outdir, f"rhythm_motif_{label}.json"))
    if rj:
        top = rj.get("top") or []
        tops = " / ".join(f"{'-'.join(str(v) for v in cell)} ×{cnt}" for cell, cnt in top[:3])
        lines.append(f"【节奏】tempo {round(rj.get('tempo', 0), 1)} BPM；onset {rj.get('onsets')}；细胞 {tops}")
        cov = rj.get("coverage")
        if cov is not None:
            lines.append(f"        重复细胞覆盖 {round(float(cov) * 100)}%")

    # 句法
    if "phrase" in finished:
        pl = [x.strip() for x in L("phrase").splitlines() if x.strip() and "====" not in x][1:]
        lines.append("【句法】" + " ｜ ".join(pl))

    # articulation
    if "articulation" in finished:
        al = [x.strip() for x in L("articulation").splitlines() if x.strip() and "====" not in x][1:]
        lines.append("【articulation】" + " ｜ ".join(al))

    # 旋律/人声
    notes = read_json(os.path.join(outdir, "summary_v2.json"))
    if notes:
        lines.append(f"【旋律/人声】音符 {notes.get('notes')}｜中位 {notes.get('med_dur')}s｜"
                     f"p5 {notes.get('p5')}–p95 {notes.get('p95')}｜{notes.get('min')}–{notes.get('max')}")
        itn = read_json(os.path.join(outdir, f"praat_intonation_{label}.json"))
        a1 = (itn or {}).get("all") or {}
        if a1:
            lines.append(f"        Praat 逐音：|偏移|中位 {a1.get('abs_dev_med')}c；>15c {round(a1.get('frac_gt15', 0)*100)}%；"
                         f">25c {round(a1.get('frac_gt25', 0)*100)}%")

    # 程度
    dj = read_json(os.path.join(outdir, f"degree_{label}.json"))
    if dj:
        lines.append(f"【程度】mix 动态 {dj.get('mix_dyn_db')} dB｜lead 动态 {dj.get('vocal_dyn_db')} dB｜"
                     f"音符音量差 {dj.get('note_rms_dyn_db')} dB｜音高摆幅 {dj.get('vocal_pitch_span_st')} 半音｜"
                     f"张力 均 {dj.get('tension_mean')} p90 {dj.get('tension_p90')} max {dj.get('tension_max')}")

    # 色彩
    cj = read_json(os.path.join(outdir, f"color_{label}.json"))
    if cj:
        lines.append(f"【色彩】质心 {cj.get('centroid_med')} Hz｜平坦度 {cj.get('flatness_med')}｜"
                     f"2-4k {round((cj.get('band_2_4k') or 0)*100, 2)}%｜4-8k {round((cj.get('band_4_8k') or 0)*100, 2)}%｜"
                     f"chroma 熵 {cj.get('chroma_entropy')}｜onset {cj.get('onset_per_s')}/s｜动态 {cj.get('rms_dyn_db')} dB")

    # 响度（EBU R128 + 波形；2026-12-23 取长补短）
    lj = read_json(os.path.join(outdir, f"loudness_{label}.json"))
    if lj:
        bits = []
        if lj.get("integrated_lufs") is not None:
            bits.append(f"整体 {lj['integrated_lufs']} LUFS")
        if lj.get("lra_lu") is not None:
            bits.append(f"响度范围 {lj['lra_lu']} LU")
        if lj.get("true_peak_dbtp") is not None:
            bits.append(f"真峰值 {lj['true_peak_dbtp']} dBTP")
        if lj.get("momentary_max_lufs") is not None:
            bits.append(f"短时最大 {lj['momentary_max_lufs']} LUFS")
        if lj.get("rms_dbfs") is not None:
            bits.append(f"rms {lj['rms_dbfs']} dBFS")
        if lj.get("crest_db") is not None:
            bits.append(f"crest {lj['crest_db']} dB")
        if lj.get("clip_pct") is not None:
            bits.append(f"削波 {lj['clip_pct']}%")
        if lj.get("stereo_corr") is not None:
            bits.append(f"立体声相关 {lj['stereo_corr']}")
        if lj.get("side_mid_db") is not None:
            bits.append(f"side/mid {lj['side_mid_db']} dB")
        if bits:
            lines.append("【响度】" + "｜".join(bits))

    # 音色轨迹
    tj = read_json(os.path.join(outdir, f"timbre_track_{label}.json"))
    if tj and len(tj) >= 2:
        def mean_of(key, part):
            v = [x[key] for x in part if isinstance(x.get(key), (int, float))]
            return round(sum(v) / len(v), 2) if v else None
        k = max(1, len(tj) // 3)
        f_, l_ = tj[:k], tj[-k:]
        segs = " ｜ ".join(f"{kk} {mean_of(kk, f_)}→{mean_of(kk, l_)}"
                            for kk in ("centroid", "h1h2", "tilt", "hnr", "rms_db"))
        lines.append(f"【音色轨迹（前1/3→后1/3）】{segs}")

    # 动机
    if "motif" in finished:
        ml = [x.strip() for x in L("motif").splitlines() if x.strip() and "====" not in x]
        lines.append("【动机重复】" + " ｜ ".join(ml[:6]))

    # 织体（structure.csv）
    sp = os.path.join(outdir, "structure.csv")
    if os.path.isfile(sp):
        rows = list(csv.DictReader(open(sp, encoding="utf-8")))
        if rows:
            cols = [c for c in rows[0].keys() if c not in ("t0", "t1")]
            meds = {}
            for c in cols:
                vs = []
                for r in rows:
                    try:
                        vs.append(float(r[c]))
                    except Exception:
                        pass
                if vs:
                    vs.sort()
                    meds[c] = vs[len(vs) // 2]
            order = sorted([c for c in meds if c != "mix"], key=lambda c: -meds[c])[:7]
            loud = max((r for r in rows if r.get("mix") not in (None, "")), key=lambda r: float(r["mix"]), default=None)
            lines.append("【织体】中位 dB：" + " ｜ ".join(f"{c} {meds[c]:.1f}" for c in order)
                         + (f"｜最响 {loud['t0']}s（mix {float(loud['mix']):.1f}）" if loud else ""))
    lines.append(f"产物：{outdir}（card.txt / notes_v2.jsonl / chords.csv / structure.csv / 听感卡.txt …）")

    summary = "\n".join(lines)
    open(os.path.join(outdir, "analyze_summary.txt"), "w", encoding="utf-8").write(summary)
    json.dump({"label": label, "dur": dur, "seconds": round(total, 1), "lead": lead, "harmony": harmony,
               "drums": drums, "vocals_only": bool(vocals_ok and not harmony and not drums),
               "mix_med_db": mix_med, "stem_db": {k: v["med_db"] for k, v in st_info.items()},
               "steps": {k: {"code": v["code"], "sec": round(v["sec"], 1)} for k, v in results.items()},
               "skipped": sorted(skipped)},
              open(os.path.join(outdir, "analyze_summary.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("\n" + summary, flush=True)
    bad = [k for k, v in results.items() if v["code"] != 0]

    # 听感卡（前三层；不出结论）—— 2026-12-22 21:05 定
    lc = subprocess.run([PY, "-u", os.path.join(HERE, "36_listen_card.py"), outdir,
                         "--label", label, "--stems", stems_dir],
                        cwd=HERE, env=env, capture_output=True, text=True,
                        encoding="utf-8", errors="replace")
    if lc.returncode == 0:
        print("\n[31] 听感卡 -> " + os.path.join(outdir, "听感卡.txt"), flush=True)
    else:
        tail = ((lc.stderr or "") + "\n" + (lc.stdout or "")).strip().splitlines()
        print("[31] 听感卡失败：" + (tail[-1][:200] if tail else "?"), flush=True)

    if bad:
        print("[31] 失败的步骤：" + ", ".join(bad), flush=True)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
