# -*- coding: utf-8 -*-
"""dsh-ear 22 · 「重唱/和声」的一个粗探针（看人声轨里有没有「旋律以外的第三个音」）

想法：单声部的人声，泛音只在八度(2f)、五度(3f)、大三元(5f)…这些音级上；
      若有一条「和声」声部（不同的音级），人声轨的 chroma 里会出现「不在泛音列上」的音级。
做法：按 notes_v2 的每个音符窗，取 vocal 的 chroma（cqt，帧平均）；
      melody 的音级 pc → 看 (pc+3)（小三度）/ (pc+4)（大三度）/ (pc+7)（五度）的 chroma 占比；
      third = max((pc+3),(pc+4))。对全部音符取中位。
      另：以「该音最高 3 个音级之外的」其余能量 → non_top3。
用法: python 22_harmony_probe.py <vocals.wav> <notes_v2.jsonl> [--label x]
注意：这是**很粗的探针**——泛音、混响、分离残留都会让它有数；只做「同批歌里横向看」。
"""
import argparse
import json
import numpy as np
import librosa


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("notes")
    ap.add_argument("--label", default="x")
    a = ap.parse_args()
    y, sr = librosa.load(a.wav, sr=22050, mono=True)
    ch = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=2048)
    times = librosa.frames_to_time(np.arange(ch.shape[1]), sr=sr, hop_length=2048)
    ns = [json.loads(l) for l in open(a.notes, encoding="utf-8") if l.strip()]
    third, fifth, top2, non_top3 = [], [], [], []
    for nt in ns:
        m = (times >= nt["start"]) & (times <= nt["end"] + 0.02)
        if m.sum() < 1:
            continue
        v = ch[:, m].mean(axis=1)
        s = v.sum() + 1e-12
        pc = int(nt["midi"]) % 12
        t3 = max(v[(pc + 3) % 12], v[(pc + 4) % 12]) / s
        f5 = v[(pc + 7) % 12] / s
        third.append(float(t3))
        fifth.append(float(f5))
        order = np.argsort(v)[::-1]
        top2.append(float((v[order[0]] + v[order[1]]) / s))
        non_top3.append(float(1 - v[order[:3]].sum() / s))
    print("=" * 60)
    print(a.label, "notes", len(ns))
    print("  third(中位) %.3f   fifth(中位) %.3f   top2 %.3f   non_top3 %.3f" % (
        np.median(third), np.median(fifth), np.median(top2), np.median(non_top3)))
    print("  third p75 %.3f  p90 %.3f" % (np.percentile(third, 75), np.percentile(third, 90)))


if __name__ == "__main__":
    main()
