# -*- coding: utf-8 -*-
"""dsh-ear 33 · 造中文乐器分类训练集（CTIS + FolkMusic + 负类）

输出（--out，默认 dsh-ear/_data/cn_train）：
  X.f16       float16 [N, 64, 126]  （16k、2 秒、log-mel 64；n_fft 1024、hop 256；每段 ref=np.max）
  y.npy       int16 类（CTIS 0..218；新增类 219+；NONE=最后）
  split.npy   uint8 0=训练 1=验证
  groups.npy  int32 组（同一段录音/同一文件的片段同组，防泄露）
  src.npy     uint8 0=CTIS 1=FolkMusic 2=负类
  meta.json   classes / counts / params

用法:
  python 33_prep_cn_dataset.py --ctis-dir <.../ctis/default/train> --folk-dir <解压后的 FolkMusic>
       --songs <dsh-ear/新歌> --out <dsh-ear/_data/cn_train> [--workers 6]
"""
import argparse
import ast
import glob
import io
import json
import os
import random
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SR = 16000
SEG = 32000
N_MELS = 64
N_FFT = 1024
HOP = 256
FRAMES = 1 + SEG // HOP  # 126

# FolkMusic 的 15 种 → CTIS 中文名（能合并的合并；笛子/古琴在 CTIS 里没有同名类，另开新类）
FOLK_TO_CN = {
    "Erhu": "二胡", "Guzheng": "古筝", "Pipa": "琵琶", "Suona": "唢呐", "Yangqin": "扬琴",
    "Zhongruan": "中阮", "Sanxian": "三弦", "Liuqin": "柳琴", "Hulusi": "葫芦丝",
    "Dongxiao": "洞箫", "Ba": "F调巴乌", "Falling Qin": "吕剧坠琴", "Sheng": "传统笙",
    "Flute": "笛子", "Guqin": "古琴",
}
NEW_CN = ["笛子", "古琴"]


def decode16k(data_bytes):
    import soundfile as sf
    import librosa
    y, sr = sf.read(io.BytesIO(data_bytes), dtype="float32", always_2d=False)
    if y.ndim > 1:
        y = y.mean(axis=1)
    if sr != SR:
        y = librosa.resample(y, orig_sr=sr, target_sr=SR)
    return np.asarray(y, dtype=np.float32)


def logmel(y):
    import librosa
    m = librosa.feature.melspectrogram(y=y, sr=SR, n_fft=N_FFT, hop_length=HOP, n_mels=N_MELS, fmin=30, fmax=7600)
    db = librosa.power_to_db(m, ref=np.max, top_db=80).astype(np.float32)
    if db.shape[1] < FRAMES:
        db = np.pad(db, ((0, 0), (0, FRAMES - db.shape[1])), mode="edge")
    else:
        db = db[:, :FRAMES]
    return db.astype(np.float16)


def take_seg(y, start):
    if len(y) <= SEG:
        reps = int(np.ceil(SEG / max(1, len(y))))
        return np.tile(y, reps)[:SEG]
    start = max(0, min(int(start), len(y) - SEG))
    return y[start:start + SEG]


def ctis_worker(arg):
    shard_idx, path, per_clip, seed = arg
    from datasets import Dataset, Audio
    ds = Dataset.from_file(path).remove_columns(["mel"]).cast_column("audio", Audio(decode=False))
    rng = random.Random(seed + shard_idx)
    X, ys, splits, groups = [], [], [], []
    for i in range(len(ds)):
        row = ds[i]
        try:
            y = decode16k(row["audio"]["bytes"])
        except Exception as e:
            print("  skip %s[%d]: %r" % (os.path.basename(path), i, e), flush=True)
            continue
        lbl = int(row["label"])
        g = shard_idx * 100000 + i
        val = 1 if random.Random("ctis:%d" % g).random() < 0.1 else 0
        L = len(y)
        for k in range(per_clip):
            st = rng.randrange(max(1, L - SEG + 1)) if L > SEG else 0
            X.append(logmel(take_seg(y, st)))
            ys.append(lbl); splits.append(val); groups.append(g)
    if not X:
        return None
    return (np.stack(X), np.array(ys, np.int16), np.array(splits, np.uint8), np.array(groups, np.int32))


def folk_worker(arg):
    files, name_to_id, seed, idx0 = arg
    out = []
    for j, (p, inst) in enumerate(files):
        try:
            import librosa
            y, sr = librosa.load(p, sr=SR, mono=True)
        except Exception as e:
            print("  skip folk", p, repr(e)[:80], flush=True)
            continue
        rng = random.Random(seed + idx0 + j)
        st = rng.randrange(max(1, len(y) - SEG + 1)) if len(y) > SEG else 0
        g = 9000000 + idx0 + j
        val = 1 if random.Random("folk:%d" % g).random() < 0.1 else 0
        out.append((logmel(take_seg(y, st)), name_to_id[FOLK_TO_CN[inst]], val, g))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ctis-dir", default=os.path.join(HERE, "..", "_data", "ctis", "default", "train"))
    ap.add_argument("--folk-dir", default=os.path.join(HERE, "..", "_data", "FolkMusic"))
    ap.add_argument("--songs", default=os.path.join(HERE, "..", "新歌"))
    ap.add_argument("--out", default=os.path.join(HERE, "..", "_data", "cn_train"))
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--ctis-per-clip", type=int, default=2)
    ap.add_argument("--folk-cap-per-class", type=int, default=40)
    ap.add_argument("--neg-max", type=int, default=2000)
    ap.add_argument("--neg-holdout", default="", help="逗号分隔的歌曲标签：这些歌的混音/分轨/人声整组当验证（不参与训练）")
    ap.add_argument("--no-folk", action="store_true")
    ap.add_argument("--no-neg", action="store_true")
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    t0 = time.time()
    os.makedirs(a.out, exist_ok=True)

    # ---- 类表 ----
    space_app = os.path.join(HERE, "..", "models", "ctis_space", "app.py")
    src = open(space_app, encoding="utf-8").read()
    trans = None
    for n in ast.parse(src).body:
        if isinstance(n, ast.Assign) and any(getattr(t, "id", None) == "TRANSLATE" for t in n.targets):
            trans = ast.literal_eval(n.value)
    codes = list(trans.keys())
    classes = [{"id": i, "code": c, "cname": trans[c][0], "pinyin": trans[c][1], "src": "ctis"} for i, c in enumerate(codes)]
    name_to_id = {}
    for c in classes:
        name_to_id.setdefault(c["cname"], c["id"])
    for cn in NEW_CN:
        if cn not in name_to_id:
            name_to_id[cn] = len(classes)
            classes.append({"id": len(classes), "code": "F_" + cn, "cname": cn, "pinyin": "", "src": "folk"})
    none_id = len(classes)
    classes.append({"id": none_id, "code": "NONE", "cname": "NONE", "pinyin": "none", "src": "none"})
    n_cls = len(classes)

    # ---- CTIS：按 shard 并行 ----
    shards = sorted(glob.glob(os.path.join(a.ctis_dir, "data-*.arrow")))
    print("CTIS shards:", len(shards), flush=True)
    from concurrent.futures import ProcessPoolExecutor, as_completed
    jobs = [(i, p, a.ctis_per_clip, a.seed) for i, p in enumerate(shards)]
    parts = []
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        futs = {ex.submit(ctis_worker, j): j[0] for j in jobs}
        for k, f in enumerate(as_completed(futs)):
            r = f.result()
            if r is not None:
                parts.append(r)
            print("  ctis shard %d/%d done (%.0fs)" % (k + 1, len(jobs), time.time() - t0), flush=True)

    X = [p[0] for p in parts]
    Y = [p[1] for p in parts]
    S = [p[2] for p in parts]
    G = [p[3] for p in parts]
    SRC = [np.zeros(len(p[1]), np.uint8) for p in parts]

    # ---- FolkMusic：目录里找 <instrument>/... ----
    if not a.no_folk and os.path.isdir(a.folk_dir):
        allf = [p for p in glob.glob(os.path.join(a.folk_dir, "**", "*"), recursive=True)
                if p.lower().endswith((".mp3", ".wav", ".flac"))]
        print("folk files:", len(allf), flush=True)
        known = set(FOLK_TO_CN)
        by_cls = {}
        for p in allf:
            parts_ = p.replace("\\", "/").split("/")
            inst = next((x for x in parts_ if x in known), None)
            if inst is None:
                # 有的压缩包可能用中文/拼音目录名，试一下
                continue
            by_cls.setdefault(inst, []).append(p)
        print("  folk per instrument:", {k: len(v) for k, v in by_cls.items()}, flush=True)
        fl = []
        rng = random.Random(a.seed)
        for inst, files in by_cls.items():
            rng.shuffle(files)
            files = files[: a.folk_cap_per_class]
            fl += [(p, inst) for p in files]
        print("  folk sampled:", len(fl), flush=True)
        if fl:
            chunk = max(1, len(fl) // a.workers)
            jobs2 = [(fl[i:i + chunk], name_to_id, a.seed, i) for i in range(0, len(fl), chunk)]
            with ProcessPoolExecutor(max_workers=a.workers) as ex:
                for k, res in enumerate(ex.map(folk_worker, jobs2)):
                    if res:
                        X.append(np.stack([r[0] for r in res]))
                        Y.append(np.array([r[1] for r in res], np.int16))
                        S.append(np.array([r[2] for r in res], np.uint8))
                        G.append(np.array([r[3] for r in res], np.int32))
                        SRC.append(np.ones(len(res), np.uint8))
                    print("  folk part %d done (%.0fs)" % (k + 1, time.time() - t0), flush=True)
    else:
        print("folk: skip (no dir or --no-folk)", flush=True)

    # ---- 负类：混音 + 西洋/分离轨 + 人声 ----
    if not a.no_neg and os.path.isdir(a.songs):
        import librosa
        root = a.songs
        neg_files = []
        for p in sorted(glob.glob(os.path.join(root, "*.wav"))):
            neg_files.append(("mix:" + os.path.basename(p), p))
        for tag in ["yab", "summer", "pl", "kafka_pv", "bw2007", "bw2021"]:
            d = os.path.join(root, "sep", "htdemucs6s", tag)
            for p in sorted(glob.glob(os.path.join(d, "*.wav"))):
                neg_files.append(("stem:" + tag + "/" + os.path.basename(p), p))
        for tag in ["yab", "xinhu", "wzsy", "bufan", "baochuan", "suona", "pl"]:
            p = os.path.join(root, "sep", "htdemucs6s", tag, "vocals.wav")
            if os.path.isfile(p):
                neg_files.append(("voc:" + tag, p))
        print("neg files:", len(neg_files), flush=True)
        rng = random.Random(a.seed)
        negX, negY, negS, negG = [], [], [], []
        per_file = max(1, a.neg_max // max(1, len(neg_files)))
        for gi, (name, p) in enumerate(neg_files):
            try:
                y, sr = librosa.load(p, sr=SR, mono=True)
            except Exception as e:
                print("  skip neg", name, repr(e)[:80], flush=True)
                continue
            L = len(y)
            if L <= SEG:
                starts = [0]
            else:
                starts = [rng.randrange(0, L - SEG + 1) for _ in range(per_file)]
            hold = [t.strip() for t in a.neg_holdout.split(",") if t.strip()]
            val = 1 if (any(t in name for t in hold) or random.Random("neg:%s" % name).random() < 0.1) else 0
            for st in starts:
                negX.append(logmel(take_seg(y, st))); negY.append(none_id); negS.append(val); negG.append(8000000 + gi)
            if len(negX) >= a.neg_max:
                break
        if negX:
            X.append(np.stack(negX)); Y.append(np.array(negY, np.int16)); S.append(np.array(negS, np.uint8))
            G.append(np.array(negG, np.int32)); SRC.append(np.full(len(negX), 2, np.uint8))
        print("neg segs:", len(negX), flush=True)

    # ---- 合并保存 ----
    Xa = np.concatenate(X).astype(np.float16)
    Ya = np.concatenate(Y).astype(np.int16)
    Sa = np.concatenate(S).astype(np.uint8)
    Ga = np.concatenate(G).astype(np.int32)
    Srca = np.concatenate(SRC).astype(np.uint8)
    N = len(Ya)
    Xa.tofile(os.path.join(a.out, "X.f16"))
    np.save(os.path.join(a.out, "y.npy"), Ya)
    np.save(os.path.join(a.out, "split.npy"), Sa)
    np.save(os.path.join(a.out, "groups.npy"), Ga)
    np.save(os.path.join(a.out, "src.npy"), Srca)

    counts = np.bincount(Ya, minlength=n_cls).tolist()
    meta = {
        "shape": [N, N_MELS, FRAMES], "sr": SR, "classes": classes, "none_id": none_id,
        "counts": counts, "split_train": int((Sa == 0).sum()), "split_val": int((Sa == 1).sum()),
        "params": vars(a),
    }
    json.dump(meta, open(os.path.join(a.out, "meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("DONE N=%d train=%d val=%d classes=%d (%.0fs)" % (N, (Sa == 0).sum(), (Sa == 1).sum(), n_cls, time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
