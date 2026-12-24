# -*- coding: utf-8 -*-
"""dsh-ear prototype 30 · 乐器识别（AudioSet 提示词，给白麒麟的「名词提示」）

思路：白麒麟听得见「什么乐器」，但不会主动说出来。插件把分轨 + 混音丢给一个
AudioSet 音频分类器（AST），每 10.24 秒一窗，多标签打分；把 top 标签按「人话」报出来，
当**提示**而不是结论（模型会错，尤其非西方乐器）。

用法:
  python 30_instruments.py --stems <stems 目录> [--mix <mix.wav>] [--strings <strings.wav>]
                           --outdir <目录> [--label song] [--top 4]
  （也支持 --extra name=path 多次）
产物: instruments_<label>.json（+ 屏幕摘要）

标签分四组（AudioSet 527 类里挑）：
  - 具体乐器（钢琴/吉他/小提琴/鼓组/合成器…）
  - 泛类乐器（拨弦/弓弦/管乐/打击…）—— 具体分不出来时兜底
  - 嗓音（女声/男声/合唱/无伴奏/念白…）
  - 风格/氛围词（Sad music / Tender music / Classical music …）—— 只从混音看，弱线索
"""
import os
# 沙箱里 os.mkdir(path, 0o700) 建出来的目录自己写不进 → 去掉 mode 再建（必须在 transformers 之前）
_orig_mkdir = os.mkdir
os.mkdir = lambda path, mode=0o777, *a, **k: _orig_mkdir(path, *a, **k)

import argparse
import json
import time
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))

# ---------- 标签词表（AudioSet） ----------
# 具体乐器：英文标签 → 中文
INSTRUMENT_ZH = {
    "Piano": "钢琴", "Electric piano": "电钢琴", "Keyboard (musical)": "键盘",
    "Organ": "风琴/管风琴", "Electronic organ": "电子琴", "Hammond organ": "哈蒙德电风琴",
    "Synthesizer": "合成器", "Harpsichord": "古钢琴",
    "Guitar": "吉他", "Electric guitar": "电吉他", "Acoustic guitar": "木吉他",
    "Bass guitar": "电贝斯", "Steel guitar, slide guitar": "滑棒/钢弦吉他",
    "Banjo": "班卓琴", "Sitar": "西塔琴", "Mandolin": "曼陀林", "Zither": "筝类（齐特琴）",
    "Harp": "竖琴", "Violin, fiddle": "小提琴", "Cello": "大提琴", "Double bass": "低音提琴",
    "Flute": "长笛", "Saxophone": "萨克斯", "Clarinet": "单簧管", "Harmonica": "口琴",
    "Accordion": "手风琴", "Bagpipes": "风笛", "Theremin": "特雷门琴",
    "Gong": "锣", "Tubular bells": "管钟", "Mallet percussion": "键盘打击乐",
    "Marimba, xylophone": "马林巴/木琴", "Vibraphone": "颤音琴", "Timpani": "定音鼓",
    "Drum kit": "架子鼓", "Drum machine": "鼓机", "Snare drum": "军鼓", "Bass drum": "底鼓",
    "Cymbal": "镲", "Hi-hat": "踩镲", "Cowbell": "牛铃", "Rattle (instrument)": "沙锤/响器",
    "Singing bowl": "颂钵", "French horn": "圆号", "Trumpet": "小号", "Trombone": "长号",
}
# 泛类（兜底）
GENERIC_ZH = {
    "Musical instrument": "乐器（泛）", "Plucked string instrument": "拨弦乐器（泛）",
    "Bowed string instrument": "弓弦乐器（泛）", "String section": "弦乐组",
    "Orchestra": "管弦乐队", "Brass instrument": "铜管（泛）",
    "Wind instrument, woodwind instrument": "木管（泛）", "Percussion": "打击乐（泛）",
    "Drum": "鼓（泛）", "Pizzicato": "拨奏", "Chant": "吟诵",
}
VOICE_ZH = {
    "Female singing": "女声演唱", "Male singing": "男声演唱", "Child singing": "童声",
    "Synthetic singing": "合成人声", "Singing": "演唱", "Choir": "合唱",
    "A capella": "无伴奏人声", "Vocal music": "声乐", "Lullaby": "摇篮曲",
    "Speech": "说话/念白", "Speech synthesizer": "合成语音",
}
STYLE_ZH = {
    "Pop music": "流行", "Rock music": "摇滚", "Classical music": "古典", "Jazz": "爵士",
    "Folk music": "民谣", "Electronic music": "电子", "Ambient music": "氛围",
    "Soundtrack music": "原声/配乐", "Video game music": "游戏配乐",
    "Background music": "背景音乐", "Theme music": "主题音乐", "Dance music": "舞曲",
    "Happy music": "欢快", "Sad music": "悲伤", "Tender music": "温柔",
    "Exciting music": "激昂", "Angry music": "愤怒", "Scary music": "惊悚",
    "Funny music": "诙谐", "New-age music": "新世纪", "Traditional music": "传统",
    "Music of Asia": "亚洲音乐", "Wedding music": "婚礼", "Christmas music": "圣诞",
    "Hip hop music": "嘻哈", "Soul music": "灵魂", "Gospel music": "福音",
    "Techno": "科技舞曲", "Trance music": "迷幻舞曲", "House music": "浩室",
    "Electronica": "电子乐", "Electronic dance music": "电子舞曲", "Drum and bass": "鼓打贝斯",
    "Swing music": "摇摆", "Carnatic music": "卡纳提克（南印古典）",
    "Music of Bollywood": "宝莱坞", "Independent music": "独立音乐",
    "Jingle (music)": "广告歌", "Lullaby": "摇篮曲",
}
INSTRUMENT_LABELS = set(INSTRUMENT_ZH)
GENERIC_LABELS = set(GENERIC_ZH)
VOICE_LABELS = set(VOICE_ZH) - {"Lullaby"}
STYLE_LABELS = set(STYLE_ZH)

STEM_ZH = {"vocals": "人声", "drums": "鼓", "bass": "低音", "other": "其他",
           "piano": "钢琴", "guitar": "吉他", "strings": "弦乐"}

STYLE_CHOICES = ["sad", "tender", "classical", "ambient"]
TIER_ZH = {"known": "是什么", "maybe": "可能是什么——得查", "unknown": "不知道是什么"}


def tier_of(inst, gen, voc, nm):
    """三态：known / maybe / unknown（只看 top 具体/嗓音标签的平均置信度 mean）。
    - >= 0.25  ：敢叫名字（【是什么】）
    - 0.05-0.25：只是「可能」，得再听/查（【可能是什么——得查】）
    - < 0.05   ：认不出（【不知道是什么】）；有泛类就报族（拨弦/弓弦/打击…）
    阈值是拍的第一版；以后拿回测校准（不同资料/域会变，别写死进结论）。
    """
    if nm == "vocals":
        v = [x for x in voc if x["mean"] >= 0.05]
        if v:
            return ("known" if v[0]["mean"] >= 0.25 else "maybe"), v
    if not inst:
        return "unknown", []
    top = inst[0]
    if top["mean"] >= 0.25:
        return "known", inst
    if top["mean"] >= 0.05:
        return "maybe", inst
    return "unknown", inst[:2]


def fmt_cand(x, nm):
    if nm == "vocals":
        return f"{x['label']} {x['mean']:.2f}（{VOICE_ZH.get(x['label'], x['label'])}）"
    return f"{x['label']} {x['mean']:.2f}（{INSTRUMENT_ZH.get(x['label'], x['label'])}）"


def load_wav16k(path):
    import librosa
    y, sr = librosa.load(path, sr=16000, mono=True)
    return y


def rms_db(y):
    if y.size == 0:
        return -120.0
    return float(20 * np.log10(np.sqrt(np.mean(y.astype(np.float64) ** 2)) + 1e-12))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stems", default="")
    ap.add_argument("--mix", default="")
    ap.add_argument("--strings", default="")
    ap.add_argument("--extra", action="append", default=[], help="name=path")
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--label", default="song")
    ap.add_argument("--top", type=int, default=4)
    ap.add_argument("--model", default="MIT/ast-finetuned-audioset-10-10-0.4593")
    ap.add_argument("--win", type=float, default=10.24)
    ap.add_argument("--rel-db", type=float, default=30.0, help="轨比混音低这个 dB 以内算「有响」")
    ap.add_argument("--hf-home", default="", help="HF 缓存目录（默认环境变量 HF_HOME，或 prototype/../.hf-cache3）")
    a = ap.parse_args()

    if a.hf_home:
        os.environ["HF_HOME"] = a.hf_home
    else:
        os.environ.setdefault("HF_HOME", os.path.normpath(os.path.join(HERE, "..", ".hf-cache3")))
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

    os.makedirs(a.outdir, exist_ok=True)

    stems = {}
    if a.stems and os.path.isdir(a.stems):
        for nm in ["vocals", "drums", "bass", "other", "piano", "guitar"]:
            p = os.path.join(a.stems, nm + ".wav")
            if os.path.isfile(p):
                stems[nm] = p
    if a.strings and os.path.isfile(a.strings):
        stems["strings"] = a.strings
    for kv in a.extra:
        if "=" in kv:
            k, v = kv.split("=", 1)
            if os.path.isfile(v):
                stems[k] = v
    if not stems and not (a.mix and os.path.isfile(a.mix)):
        print("❌ 没有可分析的音频（给 --stems 目录 / --mix / --strings）")
        raise SystemExit(2)

    t0 = time.time()
    import torch
    from transformers import ASTFeatureExtractor, ASTForAudioClassification

    fe = ASTFeatureExtractor.from_pretrained(a.model)
    model = ASTForAudioClassification.from_pretrained(a.model).eval()
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(dev)
    print(f"[30] 模型 {a.model} on {dev}（载入 {time.time()-t0:.1f}s）", flush=True)

    win = float(a.win)
    n_win = lambda n: max(1, int(np.ceil(n / 16000.0 / win)))

    def classify_windows(y, nwin):
        """整条 y（16k）按 win 切窗 → 每窗返回 {label: prob}。"""
        out = []
        for i in range(nwin):
            s = int(round(i * win * 16000))
            e = int(round((i + 1) * win * 16000))
            seg = y[s:e]
            if len(seg) < 1600:
                break
            if len(seg) < int(16 * win):
                seg = np.pad(seg, (0, int(16 * win) - len(seg)))
            inp = fe(seg, sampling_rate=16000, return_tensors="pt")
            with torch.no_grad():
                logits = model(**{k: v.to(dev) for k, v in inp.items()}).logits[0]
            probs = torch.sigmoid(logits).float().cpu().numpy()
            out.append({model.config.id2label[j]: float(probs[j]) for j in range(len(probs))})
        return out

    res = {"label": a.label, "model": a.model, "device": dev, "win": win, "stems": {}, "mix": None}

    mix_db = None
    mix_tags = None
    if a.mix and os.path.isfile(a.mix):
        ym = load_wav16k(a.mix)
        nw = n_win(len(ym))
        mix_db = [rms_db(ym[int(i * win * 16000):int((i + 1) * win * 16000)]) for i in range(nw)]
        mix_probs = classify_windows(ym, nw)
        # 风格/氛围词（对混音）
        agg = {}
        for d in mix_probs:
            for lab in STYLE_LABELS:
                if lab in d:
                    agg.setdefault(lab, []).append(d[lab])
        st_top = sorted(agg.items(), key=lambda kv: -float(np.mean(kv[1])))[:6]
        mix_tags = [{"label": k, "zh": STYLE_ZH.get(k, ""), "mean": round(float(np.mean(v)), 3),
                     "max": round(float(np.max(v)), 3)} for k, v in st_top]
        res["mix"] = {"tags": mix_tags}
        print(f"[30] 混音 style: " + " | ".join(f"{x['label']} {x['mean']:.3f}" for x in mix_tags), flush=True)

    for nm, p in stems.items():
        t1 = time.time()
        y = load_wav16k(p)
        nw = n_win(len(y))
        wdb = [rms_db(y[int(i * win * 16000):int((i + 1) * win * 16000)]) for i in range(nw)]
        # 活跃：比混音中位低得不多（有混音就用混音；没混音用自己最响的窗 -25dB）
        if mix_db is not None:
            ref = float(np.median(mix_db))
            active = [i for i, v in enumerate(wdb) if v > ref - a.rel_db]
        else:
            ref = float(np.max(wdb)) if wdb else -120.0
            active = [i for i, v in enumerate(wdb) if v > ref - 25.0]
        # 分类只用活跃窗（太轻的窗不给模型喂，免得全是 Music）
        probs = []
        for i in active:
            s = int(round(i * win * 16000)); e = int(round((i + 1) * win * 16000))
            seg = y[s:e]
            seg = np.pad(seg, (0, max(0, int(16 * win) - len(seg))))
            inp = fe(seg, sampling_rate=16000, return_tensors="pt")
            with torch.no_grad():
                logits = model(**{k: v.to(dev) for k, v in inp.items()}).logits[0]
            pr = torch.sigmoid(logits).float().cpu().numpy()
            probs.append({model.config.id2label[j]: float(pr[j]) for j in range(len(pr))})

        def agg_labels(labelset):
            agg = {}
            for d in probs:
                for lab in labelset:
                    if lab in d:
                        agg.setdefault(lab, []).append(d[lab])
            arr = []
            for k, v in agg.items():
                arr.append({"label": k, "mean": round(float(np.mean(v)), 3),
                            "max": round(float(np.max(v)), 3)})
            arr.sort(key=lambda x: -x["mean"])
            return arr

        inst = agg_labels(INSTRUMENT_LABELS)
        gen = agg_labels(GENERIC_LABELS)
        voc = agg_labels(VOICE_LABELS)
        sty = agg_labels(STYLE_LABELS)
        tier, cand = tier_of(inst, gen, voc, nm)
        res["stems"][nm] = {
            "zh": STEM_ZH.get(nm, nm), "path": p, "windows": nw, "active": len(active),
            "active_frac": round(len(active) / nw, 3) if nw else 0,
            "median_db": round(float(np.median(wdb)), 1) if wdb else None,
            "top_instruments": inst[:8], "top_generic": gen[:5], "top_voice": voc[:5], "top_style": sty[:5],
            "tier": tier, "tier_zh": TIER_ZH[tier], "tier_candidates": cand[:5],
        }
        print(f"[30] {nm}: 活跃 {len(active)}/{nw} 窗 中位 {res['stems'][nm]['median_db']} dB "
              f"| inst: " + ", ".join(f"{x['label']} {x['mean']:.2f}" for x in inst[:4])
              + f"  ({time.time()-t1:.1f}s)", flush=True)

    out = os.path.join(a.outdir, f"instruments_{a.label}.json")
    json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # ---- 人话摘要（三态：是什么 / 可能是什么——得查 / 不知道是什么） ----
    lines = [f"dsh-ear · 乐器提示（AST/AudioSet，{win:.0f}s 窗；**三态**：是什么 / 可能是什么——得查 / 不知道是什么）"]
    order = ["vocals", "piano", "guitar", "strings", "other", "bass", "drums"]
    ok = lambda x, hi=0.02, hmax=0.08: (x["mean"] >= hi or x["max"] >= hmax)
    tier_tag = {"known": "【是什么】", "maybe": "【可能是什么——得查】", "unknown": "【不知道是什么】"}
    for nm in order + [k for k in stems if k not in order]:
        r = res["stems"].get(nm)
        if not r:
            continue
        if r["active"] == 0:
            lines.append(f"- {r['zh']}轨 {nm}：几乎没响")
            continue
        tier = r.get("tier", "unknown")
        cand = r.get("tier_candidates") or r.get("top_instruments") or []
        parts = [fmt_cand(x, nm) for x in cand if ok(x)][:a.top]
        if not parts:
            parts = [f"{x['label']} {x['mean']:.2f}（{GENERIC_ZH.get(x['label'], x['label'])}）"
                     for x in r["top_generic"] if ok(x, 0.02, 0.10)][:2]
        if not parts:
            parts = ["（没把握）"]
        if r["top_style"] and r["top_style"][0]["mean"] >= 0.05:
            parts += [f"风格:{x['label']} {x['mean']:.2f}" for x in r["top_style"][:2] if x["mean"] >= 0.05]
        lines.append(f"- {r['zh']}轨 {nm}（有响 {int(round(r['active_frac']*100))}%）：{tier_tag.get(tier, '')}" + " ｜ ".join(parts))
    if mix_tags:
        strong = [x for x in mix_tags if x["mean"] >= 0.03]
        lines.append("- 混音风格/氛围线索（弱）：" + (" ｜ ".join(
            f"{x['label']} {x['mean']:.2f}" + (f"（{x['zh']}）" if x.get("zh") else "")
            for x in (strong or mix_tags)[:5])))
    lines.append(f"产物：{out}")
    txt = "\n".join(lines)
    open(os.path.join(a.outdir, f"instruments_{a.label}.txt"), "w", encoding="utf-8").write(txt)
    print("\n" + txt, flush=True)


if __name__ == "__main__":
    main()
