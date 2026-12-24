# -*- coding: utf-8 -*-
"""dsh-ear prototype 32 · CTIS 中国乐器识别（ccmusic-database/CTIS，200+ 类）

模型：HF `ccmusic-database/CTIS`（MIT）的 `swin_t_mel_.../save.pt` 等；
预处理照 HF Space 的 app.py（wav2mel：去静音 → 2 秒一段 → mel 图 → 224×224）。
模型是「单件乐器、约 3 秒录音」训练的 → 拿整首歌/混音来猜要打折看。

用法:
  python 32_ctis_probe.py <wav> --outdir <dir> [--label name]
      [--model-name swin_t_mel_2024-12-06_09-05-01] [--top 10] [--max-sec 60] [--offset 0]
产物: ctis_<label>.json / .txt
"""
import argparse
import ast
import importlib.util
import json
import os
import sys
import time
import types

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE_RATE = 44100


def load_translate(space_dir):
    """从 Space 的 app.py 里把 TRANSLATE（代码→[中文, 拼音]）抠出来，顺序就是类别顺序。"""
    src = open(os.path.join(space_dir, "app.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "TRANSLATE" for t in node.targets):
            return ast.literal_eval(node.value)
    raise SystemExit("app.py 里找不到 TRANSLATE")


def build_model(space_dir, model_root, model_name, cls_num):
    # model.py 顶部 `from utils import MODEL_DIR, EN_US` → 塞个假 utils
    stub = types.ModuleType("utils")
    stub.MODEL_DIR = model_root
    stub.EN_US = False
    sys.modules["utils"] = stub
    spec = importlib.util.spec_from_file_location("ctis_model", os.path.join(space_dir, "model.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    # 不连 HF 的 monetjoe/cv_backbones：我们只跑已下载的 swin_t（input size 224）
    mod.EvalNet._model_info = lambda self, m_ver: (m_ver, 224)
    t = time.time()
    net = mod.EvalNet(model_name, cls_num)
    print("[32] 模型载入 %.1fs (%s)" % (time.time() - t, model_name), flush=True)
    net.model.eval()
    return net


def circular_padding(spec, end):
    size = len(spec)
    if end <= size:
        return spec
    num_padding = end - size
    num_repeat = num_padding // size + int(num_padding % size != 0)
    padding = np.tile(spec, num_repeat)
    return np.concatenate((spec, padding))[:end]


def wav2spec_jpgs(wav_path, outdir, spec="mel", max_sec=0.0, offset=0.0, width=2, top_db=40):
    import librosa
    import librosa.display
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    os.makedirs(outdir, exist_ok=True)
    for f in os.listdir(outdir):
        if f.endswith(".jpg"):
            os.remove(os.path.join(outdir, f))
    y, sr = librosa.load(wav_path, sr=SAMPLE_RATE)
    if offset and offset > 0:
        y = y[int(offset * sr):]
    if max_sec and max_sec > 0:
        y = y[: int(max_sec * sr)]
    non_silents = librosa.effects.split(y, top_db=top_db)
    if len(non_silents):
        y = np.concatenate([y[s:e] for s, e in non_silents])
    if len(y) == 0:
        raise SystemExit("音频是空的")
    if len(y) % (width * sr) != 0:
        count = len(y) // (width * sr) + 1
        y = circular_padding(y, count * width * sr)
    if spec == "cqt":
        cqt_spec = librosa.cqt(y=y, sr=sr)
        log_spec = librosa.power_to_db(np.abs(cqt_spec) ** 2, ref=np.max)
    elif spec == "chroma":
        chroma_spec = librosa.feature.chroma_stft(y=y, sr=sr)
        log_spec = librosa.power_to_db(np.abs(chroma_spec) ** 2, ref=np.max)
    else:
        mel_spec = librosa.feature.melspectrogram(y=y, sr=sr)
        log_spec = librosa.power_to_db(mel_spec, ref=np.max)
    dur = librosa.get_duration(y=y, sr=sr)
    total_frames = log_spec.shape[1]
    step = int(width * total_frames / dur)
    count = int(total_frames / step)
    if count < 1:
        count = 1
        step = total_frames
    begin = int(0.5 * (total_frames - count * step))
    end = begin + step * count
    files = []
    for i in range(begin, end, step):
        fig = plt.figure()
        librosa.display.specshow(log_spec[:, i:i + step])
        plt.axis("off")
        p = os.path.join(outdir, f"c_{i}.jpg")
        plt.savefig(p, bbox_inches="tight", pad_inches=0.0)
        plt.close(fig)
        files.append(p)
    return files, round(dur, 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--label", default="")
    ap.add_argument("--model-name", default="swin_t_mel_2024-12-06_09-05-01")
    ap.add_argument("--model-root", default=os.path.normpath(os.path.join(HERE, "..", "models", "ctis")))
    ap.add_argument("--space-dir", default=os.path.normpath(os.path.join(HERE, "..", "models", "ctis_space")))
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--max-sec", type=float, default=60.0)
    ap.add_argument("--offset", type=float, default=0.0)
    ap.add_argument("--examples", type=float, default=0, help="（调试）只跑前 N 个 2 秒段")
    a = ap.parse_args()
    label = a.label or os.path.splitext(os.path.basename(a.wav))[0]
    os.makedirs(a.outdir, exist_ok=True)

    trans = load_translate(a.space_dir)
    classes = list(trans.keys())
    t0 = time.time()
    net = build_model(a.space_dir, a.model_root, a.model_name, len(classes))
    import torch
    from torchvision import transforms
    from PIL import Image

    transform = transforms.Compose([
        transforms.Resize([224, 224]),
        transforms.ToTensor(),
        transforms.Normalize((0.5, 0.5, 0.5), (0.5, 0.5, 0.5)),
    ])
    tmp = os.path.join(a.outdir, "_ctis_tmp")
    spec = a.model_name.split("_")[-3]
    files, dur = wav2spec_jpgs(a.wav, tmp, spec=spec, max_sec=a.max_sec, offset=a.offset)
    if a.examples:
        files = files[: int(a.examples)]
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    net.model.to(dev)
    sums = np.zeros(len(classes), dtype=np.float64)
    votes = {}
    per_chunk = []
    t1 = time.time()
    with torch.no_grad():
        for p in files:
            img = transform(Image.open(p).convert("RGB")).unsqueeze(0).to(dev)
            logits = net.model(img)[0].float().cpu().numpy()
            e = np.exp(logits - logits.max())
            prob = e / e.sum()
            sums += prob
            top = int(prob.argmax())
            votes[top] = votes.get(top, 0) + 1
            per_chunk.append((top, float(prob[top])))
    n = max(1, len(files))
    mean = sums / n
    order = mean.argsort()[::-1][: a.top]
    rows = []
    for idx in order:
        code = classes[idx]
        zh, py = trans[code][0], trans[code][1]
        rows.append({"code": code, "zh": zh, "pinyin": py,
                     "mean": round(float(mean[idx]), 4),
                     "votes": int(votes.get(int(idx), 0))})
    res = {"label": label, "wav": os.path.abspath(a.wav), "model": a.model_name,
           "segments": int(len(files)), "dur_used": dur, "seconds": round(time.time() - t0, 1),
           "top": rows, "per_chunk_top": [[classes[i], round(p, 3)] for i, p in per_chunk]}
    json.dump(res, open(os.path.join(a.outdir, f"ctis_{label}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    lines = [f"dsh-ear · CTIS 中国乐器识别（{a.model_name}，2s 段 × {len(files)}，用时 {time.time()-t0:.1f}s）",
             f"wav: {os.path.basename(a.wav)}  用掉 {dur}s"]
    for r in rows[: min(8, len(rows))]:
        lines.append(f"  {r['zh']} ({r['pinyin']}) {r['code']}  mean {r['mean']:.3f}  votes {r['votes']}")
    txt = "\n".join(lines)
    open(os.path.join(a.outdir, f"ctis_{label}.txt"), "w", encoding="utf-8").write(txt)
    print(txt, flush=True)


if __name__ == "__main__":
    main()
