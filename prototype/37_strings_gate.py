# -*- coding: utf-8 -*-
"""dsh-ear prototype 37 · 弦乐闸门（先让弦乐模型听一小段，再决定跑不跑全曲）

为什么：strings 模型很贵（124s 歌 ~60s；252s 歌 114s），而很多歌几乎没有弦乐
（纯音乐钢琴、唢呐版、干乐队……）。AST 撤了没法「看图」判，就让**同一个弦乐模型**听 3 段 8 秒。

做法：取 20% / 50% / 80% 处各 8 秒（中间 0.3s 静音）→ 跑 bs_roformer strings 模型 →
      1 秒窗里数「strings 输出在 mix 的 30 dB 以内」的比例（active）→
      active ≥ 40% 就 GATE: run，否则 GATE: skip。
回测（2026-12-22，9 支旧歌）：active 46%–100% → 判 run（宝船/不凡/心湖/Summer/卡芙卡，全曲弦乐都在 −19 dB 以内）；
      0%–33% → 判 skip（Playing Love 0% / 夏天唢呐 0% / 无中生有 29% / You're Beautiful 33%）——
      其中后两首全曲只有「点缀/几乎没有」弦乐，skip 是认了的取舍。

用法:
  python 37_strings_gate.py <mix.wav> --workdir DIR --script inference.py --cwd SEP_DIR
         --yaml YAML --ckpt CKPT [--threshold 40] [--no-run]
输出最后一行:  GATE: run active=46% diff=-33.5 dB
"""
import argparse
import json
import os
import subprocess
import sys
import time

import numpy as np
import soundfile as sf


def db1(x, sr):
    n = sr
    return np.array([20 * np.log10(np.sqrt(np.mean(x[i:i + n].astype("float64") ** 2)) + 1e-12)
                     for i in range(0, len(x) - n + 1, n)])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mix")
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--script", required=True)
    ap.add_argument("--cwd", required=True)
    ap.add_argument("--yaml", required=True)
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--threshold", type=float, default=40.0)
    ap.add_argument("--no-run", action="store_true")
    a = ap.parse_args()

    name = os.path.splitext(os.path.basename(a.mix))[0]
    ind = os.path.join(a.workdir, "in")
    outd = os.path.join(a.workdir, "out")
    os.makedirs(ind, exist_ok=True)
    os.makedirs(outd, exist_ok=True)
    for fn in os.listdir(ind):
        try:
            os.remove(os.path.join(ind, fn))
        except Exception:
            pass

    y, sr = sf.read(a.mix, dtype="float32", always_2d=True)
    y = y.mean(axis=1)
    dur = len(y) / sr
    if dur < 25:
        print("GATE: run active=n/a diff=n/a（歌太短，不闸）")
        return
    parts = []
    for frac in (0.2, 0.5, 0.8):
        s0 = int(max(0, min(dur - 8, frac * dur - 4)) * sr)
        parts.append(y[s0:s0 + int(8 * sr)])
    gap = np.zeros(int(0.3 * sr), dtype="float32")
    clip = np.concatenate([parts[0], gap, parts[1], gap, parts[2]])
    clip_p = os.path.join(ind, name + ".wav")
    sf.write(clip_p, clip, sr)

    if a.no_run:
        print("GATE: run active=n/a diff=n/a（--no-run）")
        return

    t = time.time()
    r = subprocess.run([sys.executable, os.path.join(a.cwd, a.script) if not os.path.isabs(a.script) else a.script,
                        "--model_type", "bs_roformer", "--config_path", a.yaml,
                        "--start_check_point", a.ckpt, "--input_folder", ind,
                        "--store_dir", outd, "--device_ids", "0"],
                       cwd=a.cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    stp = os.path.join(outd, name, "strings.wav")
    if not os.path.isfile(stp):
        tail = (r.stderr or r.stdout or "").strip().splitlines()[-1:] or ["?"]
        print("GATE: run active=n/a diff=n/a（探针失败，保守跑全曲：%s）" % tail[0][:120])
        return
    s, _ = sf.read(stp, dtype="float32")
    n = min(len(clip), len(s))
    yd, sd = db1(clip[:n], sr), db1(s[:n], sr)
    d = sd - yd
    active = float((d > -30).mean())
    res = {"active": round(active * 100, 1), "diff": round(float(np.median(d)), 1),
           "elapsed": round(time.time() - t, 1), "threshold": a.threshold}
    json.dump(res, open(os.path.join(a.workdir, "gate.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    verdict = "run" if active * 100 >= a.threshold else "skip"
    print("GATE: %s active=%.0f%% diff=%.1f dB (%.0fs)" % (verdict, active * 100, float(np.median(d)), time.time() - t))


if __name__ == "__main__":
    main()
