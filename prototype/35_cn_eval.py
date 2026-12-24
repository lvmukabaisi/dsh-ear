# -*- coding: utf-8 -*-
"""dsh-ear 35 · 用训练好的中文乐器小模型过一段 wav（2 秒窗，平均概率）

用法:
  python 35_cn_eval.py --model <cn_model.pt> --wav name=path [--wav ...] [--max-sec 30] [--offset 0] [--top 6]
输出: 每条：top 类 + 概率 + NONE 概率
"""
import argparse
import json
import os
import sys

import numpy as np
import torch

HERE = os.path.dirname(os.path.abspath(__file__))


def logmel(y):
    import librosa
    SR = 16000; SEG = 32000; N_MELS = 64; N_FFT = 1024; HOP = 256; FRAMES = 1 + SEG // HOP
    m = librosa.feature.melspectrogram(y=y, sr=SR, n_fft=N_FFT, hop_length=HOP, n_mels=N_MELS, fmin=30, fmax=7600)
    db = librosa.power_to_db(m, ref=np.max, top_db=80).astype(np.float32)
    if db.shape[1] < FRAMES:
        db = np.pad(db, ((0, 0), (0, FRAMES - db.shape[1])), mode="edge")
    return db[:, :FRAMES].astype(np.float16)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--wav", action="append", default=[], help="name=path")
    ap.add_argument("--max-sec", type=float, default=30.0)
    ap.add_argument("--offset", type=float, default=0.0)
    ap.add_argument("--top", type=int, default=6)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    import librosa
    ck = torch.load(a.model, map_location="cpu", weights_only=False)
    classes = ck["classes"]; mean, std = ck["mean"], ck["std"]; n_cls = ck["n_cls"]
    import importlib.util
    spec = importlib.util.spec_from_file_location("train34", os.path.join(HERE, "34_train_cn_model.py"))
    net_mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(net_mod)
    model = net_mod.Net(n_cls); model.load_state_dict(ck["state_dict"]); model.eval()
    dev = "cuda" if torch.cuda.is_available() else "cpu"; model.to(dev)
    none_id = next((c["id"] for c in classes if c["code"] == "NONE"), None)
    SEG = 32000
    rows_out = []
    for it in a.wav:
        name, p = (it.split("=", 1) if "=" in it else (os.path.splitext(os.path.basename(it))[0], it))
        y, sr = librosa.load(p, sr=16000, mono=True)
        if a.offset: y = y[int(a.offset * 16000):]
        if a.max_sec and len(y) > int(a.max_sec * 16000): y = y[:int(a.max_sec * 16000)]
        n = max(1, int(np.ceil(len(y) / SEG)))
        probs = np.zeros(n_cls)
        with torch.no_grad():
            for i in range(n):
                seg = y[i * SEG:(i + 1) * SEG]
                if len(seg) < SEG:
                    seg = np.pad(seg, (0, SEG - len(seg)))
                db = logmel(seg).astype(np.float32)
                x = torch.from_numpy((db - mean) / std).unsqueeze(0).unsqueeze(0).to(dev)
                out = model(x)[0].softmax(0).cpu().numpy()
                probs += out
        probs /= n
        order = probs.argsort()[::-1][:a.top]
        top = [(classes[i]["cname"], classes[i]["code"], round(float(probs[i]), 3)) for i in order]
        none_p = float(probs[none_id]) if none_id is not None else None
        rows_out.append({"name": name, "wav": p, "segs": n, "none_prob": round(none_p, 3) if none_p is not None else None, "top": top})
        print("== %s  (segs %d, NONE %.3f)" % (name, n, none_p if none_p is not None else -1))
        print("   " + " | ".join("%s %s %.3f" % (t[0], t[1], t[2]) for t in top), flush=True)
    if a.out:
        json.dump(rows_out, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
