# -*- coding: utf-8 -*-
"""dsh-ear 34 · 训练中文乐器小模型（CTIS + FolkMusic 正类 + NONE 负类）

输入：`_data/cn_train/`（33_prep_cn_dataset.py 的产物：X.f16 / y.npy / split.npy / meta.json）
输出：`_data/cn_model/cn_model.pt`（state_dict + 归一化参数 + 类表）
       `_data/cn_model/train_log.json`

用法: python 34_train_cn_model.py [--data ...] [--out ...] [--epochs 12] [--batch 128]
"""
import argparse
import json
import os
import time

import numpy as np
import torch
import torch.nn as nn


class Net(nn.Module):
    def __init__(self, n_cls):
        super().__init__()
        def block(cin, cout):
            return nn.Sequential(
                nn.Conv2d(cin, cout, 3, padding=1), nn.BatchNorm2d(cout), nn.ReLU(inplace=True),
                nn.Conv2d(cout, cout, 3, padding=1), nn.BatchNorm2d(cout), nn.ReLU(inplace=True),
                nn.MaxPool2d(2),
            )
        self.b1 = block(1, 32)
        self.b2 = block(32, 64)
        self.b3 = block(64, 128)
        self.b4 = block(128, 192)
        self.b5 = block(192, 256)
        self.head = nn.Sequential(nn.AdaptiveAvgPool2d(1), nn.Flatten(), nn.Linear(256, n_cls))

    def forward(self, x):
        x = self.b1(x)
        x = self.b2(x)
        x = self.b3(x)
        x = self.b4(x)
        x = self.b5(x)
        return self.head(x)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "_data", "cn_train"))
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "_data", "cn_model"))
    ap.add_argument("--epochs", type=int, default=12)
    ap.add_argument("--batch", type=int, default=128)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--max-train", type=int, default=0, help=">0 只取前 N 条训练样本（试跑）")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    torch.manual_seed(a.seed); np.random.seed(a.seed)
    meta = json.load(open(os.path.join(a.data, "meta.json"), encoding="utf-8"))
    shape = tuple(meta["shape"]); n_cls = len(meta["classes"])
    X = np.memmap(os.path.join(a.data, "X.f16"), dtype=np.float16, mode="r", shape=shape)
    y = np.load(os.path.join(a.data, "y.npy")).astype(np.int64)
    split = np.load(os.path.join(a.data, "split.npy"))
    tr = np.where(split == 0)[0]
    va = np.where(split == 1)[0]
    if a.max_train and len(tr) > a.max_train:
        tr = tr[: a.max_train]
    print("N=%d train=%d val=%d classes=%d shape=%s" % (len(y), len(tr), len(va), n_cls, shape), flush=True)

    # 归一化（从训练样本采样）
    rng = np.random.default_rng(0)
    samp = rng.choice(tr, size=min(2000, len(tr)), replace=False)
    xs = np.asarray(X[samp], dtype=np.float32)
    mean, std = float(xs.mean()), float(xs.std()) + 1e-6
    print("mean %.2f std %.2f" % (mean, std), flush=True)

    class IdxDS(torch.utils.data.Dataset):
        def __init__(self, idx):
            self.idx = idx
        def __len__(self):
            return len(self.idx)
        def __getitem__(self, i):
            return int(self.idx[i])

    class_counts = np.bincount(y[tr], minlength=n_cls).astype(np.float64)
    w = 1.0 / np.maximum(class_counts, 1.0)
    sample_w = torch.tensor(w[y[tr]], dtype=torch.double)
    sampler = torch.utils.data.WeightedRandomSampler(sample_w, num_samples=len(tr), replacement=True)

    dev = "cuda" if torch.cuda.is_available() else "cpu"
    model = Net(n_cls).to(dev)
    nparam = sum(p.numel() for p in model.parameters())
    print("model params %.2fM dev=%s" % (nparam / 1e6, dev), flush=True)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=a.epochs, eta_min=1e-5)
    lossf = nn.CrossEntropyLoss(label_smoothing=0.05)

    def make_batch(idx):
        xb = torch.from_numpy(np.asarray(X[idx], dtype=np.float32))
        xb = (xb - mean) / std
        xb = xb.unsqueeze(1)
        return xb, torch.from_numpy(y[idx])

    def augment(xb):
        # SpecAugment：频带 / 时间带 随机遮 0
        B, _, F, T = xb.shape
        for i in range(B):
            if torch.rand(1).item() < 0.5:
                f = int(torch.randint(1, 9, (1,)).item())
                f0 = int(torch.randint(0, F - f, (1,)).item())
                xb[i, :, f0:f0 + f, :] = 0.0
            if torch.rand(1).item() < 0.5:
                t = int(torch.randint(1, 17, (1,)).item())
                t0 = int(torch.randint(0, T - t, (1,)).item())
                xb[i, :, :, t0:t0 + t] = 0.0
        return xb

    log = []
    best_acc = -1.0
    t0 = time.time()
    for ep in range(1, a.epochs + 1):
        model.train()
        it = torch.utils.data.DataLoader(IdxDS(tr), batch_size=a.batch, sampler=sampler, num_workers=0)
        total_loss = 0.0; nseen = 0
        for bi, idx in enumerate(it):
            idx = idx.numpy()
            xb, yb = make_batch(idx)
            xb = augment(xb).to(dev); yb = yb.to(dev)
            opt.zero_grad()
            out = model(xb)
            loss = lossf(out, yb)
            loss.backward()
            opt.step()
            total_loss += float(loss.item()) * len(yb); nseen += len(yb)
        sched.step()
        # val
        model.eval(); correct = 0; nval = 0; top5 = 0
        with torch.no_grad():
            for i in range(0, len(va), 256):
                idx = va[i:i + 256]
                xb, yb = make_batch(idx)
                out = model(xb.to(dev))
                pred = out.argmax(1).cpu()
                correct += int((pred == yb).sum()); nval += len(yb)
                top5 += int((torch.topk(out, 5, dim=1).indices.cpu() == yb[:, None]).any(1).sum())
        acc = correct / max(1, nval); a5 = top5 / max(1, nval)
        rec = {"epoch": ep, "loss": round(total_loss / max(1, nseen), 4), "val_acc": round(acc, 4),
               "val_top5": round(a5, 4), "sec": round(time.time() - t0, 1)}
        log.append(rec)
        print(json.dumps(rec), flush=True)
        if acc > best_acc and len(va) > 0 or ep == a.epochs:
            best_acc = max(best_acc, acc)
            torch.save({"state_dict": model.state_dict(), "n_cls": n_cls, "mean": mean, "std": std,
                        "classes": meta["classes"], "epoch": ep, "val_acc": acc, "shape": shape},
                       os.path.join(a.out, "cn_model.pt"))
            print("  saved best (val_acc %.4f)" % acc, flush=True)

    json.dump(log, open(os.path.join(a.out, "train_log.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("DONE best val_acc %.4f in %.0fs" % (best_acc, time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
