# -*- coding: utf-8 -*-
"""dsh-ear prototype 10 · 关系层（第一版）：期待/张力曲线（从音符表算）

思路（都还是「猜」，要拿人听来校）：
  张力 = 跳进（大跳→意外） + 音区（离开中位越高/越低→紧张） + 短音（急） + 响度（高→用力）
  期待 = 重复（前一个音程重复→预期内，低意外）；新音程→意外高
  用 8 秒滑动窗平滑，画成一条曲线（不是切段，是连续的）。

用法: python 10_tension_curve.py <notes.jsonl> <outdir> [--win 8]
产出: tension.csv / tension.png / 摘要（最高 8 个峰、最低 8 个谷）
"""
import os
import json
import argparse
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("notes")
    ap.add_argument("outdir")
    ap.add_argument("--win", type=float, default=8.0)
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)

    notes = [json.loads(l) for l in open(a.notes, encoding="utf-8") if l.strip()]
    n = len(notes)
    t = np.array([x["start"] for x in notes])
    m = np.array([x["midi"] for x in notes], dtype=float)
    d = np.array([x["dur"] for x in notes], dtype=float)
    r = np.array([x["rms_db"] for x in notes], dtype=float)

    # 逐音张力项
    e = np.array([x["end"] for x in notes])
    # 静音/换段落之后的一步要「重置」：不拿它跟前一句的尾音比跳进/惊喜
    new_phrase = np.zeros(n, dtype=bool)
    new_phrase[0] = True
    for i in range(1, n):
        if t[i] - e[i - 1] > 1.0:
            new_phrase[i] = True

    leap = np.zeros(n)
    for i in range(1, n):
        if not new_phrase[i]:
            leap[i] = np.minimum(abs(m[i] - m[i - 1]), 12) / 12.0
    med = np.median(m)
    register = np.clip(np.abs(m - med) / 12.0, 0, 1)
    short = np.clip(0.4 - d, 0, 0.4) / 0.4
    loud = np.clip((r - np.median(r)) / 12.0, -1, 1)
    # 期待：歌里已有的音程重复 → 低意外；新音程 → 高（换段落后的第一个音不算）
    surprise = np.zeros(n)
    seen = {}
    for i in range(1, n):
        if new_phrase[i]:
            continue
        key = int(np.sign(m[i] - m[i - 1]) * round(abs(m[i] - m[i - 1])))
        surprise[i] = 0.0 if seen.get(key, 0) > 0 else 1.0
        seen[key] = seen.get(key, 0) + 1

    # 逐音综合（都是猜，先给个权重）
    tension = 0.35 * leap + 0.25 * register + 0.20 * short + 0.20 * loud + 0.25 * surprise
    # 时间轴上按 1 秒重采样，再 8 秒滑窗平均（连续，不切段）
    t0, t1 = 0.0, float(t[-1] + 1)
    grid = np.arange(t0, t1, 1.0)
    curve = np.full(len(grid), np.nan)
    for i, g in enumerate(grid):
        sel = (t >= g - a.win / 2) & (t < g + a.win / 2)
        if sel.sum() >= 2:
            curve[i] = tension[sel].mean()
    ok = ~np.isnan(curve)
    if ok.sum() < 5:
        print("太少数据，算不了")
        return

    with open(os.path.join(a.outdir, "tension.csv"), "w", encoding="utf-8") as fh:
        fh.write("t,curve\n")
        for g, c in zip(grid, curve):
            if not np.isnan(c):
                fh.write(f"{g:.1f},{c:.3f}\n")

    fig, ax = plt.subplots(2, 1, figsize=(16, 7), dpi=110, sharex=True)
    ax[0].scatter(t, m, s=6, color="#2c3e50"); ax[0].set_ylabel("midi")
    ax[0].set_title("音符轮廓 + 张力曲线（8s 窗）")
    ax[1].plot(grid[ok], curve[ok], color="#c0392b")
    ax[1].set_ylabel("tension (0-1)"); ax[1].set_xlabel("time (s)")
    fig.tight_layout(); fig.savefig(os.path.join(a.outdir, "tension.png")); plt.close(fig)

    # 峰/谷
    pairs = sorted([(float(c), float(g)) for g, c in zip(grid, curve) if not np.isnan(c)], reverse=True)
    print("top tension peaks:", [f"{g:.0f}s:{c:.2f}" for c, g in pairs[:8]])
    print("lowest points     :", [f"{g:.0f}s:{c:.2f}" for c, g in pairs[-8:]])
    print("mean tension", round(float(np.nanmean(curve)), 3), "->", a.outdir)


if __name__ == "__main__":
    main()
