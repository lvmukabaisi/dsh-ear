# -*- coding: utf-8 -*-
"""dsh-ear prototype 14 · 两版调性/音高核对（instrumental 的 chroma）
用法: python 14_key_compare.py <stemA> <stemB> [--labels A B]
"""
import argparse
import numpy as np
import librosa

MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def key_rank(chroma):
    c = chroma - chroma.mean()
    out = []
    for i, n in enumerate(NAMES):
        out.append((float(np.corrcoef(c, np.roll(MAJOR, i))[0, 1]), n + " major"))
        out.append((float(np.corrcoef(c, np.roll(MINOR, i))[0, 1]), n + " minor"))
    out.sort(reverse=True)
    return out[:6]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--labels", nargs=2, default=["A", "B"])
    args = ap.parse_args()
    chromas = []
    for p, lab in ((args.a, args.labels[0]), (args.b, args.labels[1])):
        y, sr = librosa.load(p, sr=22050, mono=True)
        ch = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=2048)
        m = ch.mean(axis=1)
        m = m / m.sum()
        chromas.append(m)
        print("=" * 50)
        print(lab, "chroma mean:", {NAMES[i]: round(float(m[i]), 3) for i in range(12)})
        print("top keys:")
        for r, k in key_rank(m):
            print("   %.3f  %s" % (r, k))
    a, b = chromas
    an = (a - a.mean()) / (a.std() + 1e-9)
    bn = (b - b.mean()) / (b.std() + 1e-9)
    print("=" * 50)
    print("best chroma shift (semitone transposition):")
    sc = []
    for s in range(-6, 7):
        sc.append((float(np.dot(an, np.roll(bn, s)) / len(an)), s))
    sc.sort(reverse=True)
    print("  shift(+ means B rolls up? define: roll(B, s) best):", sc[:5])


if __name__ == "__main__":
    main()
