# -*- coding: utf-8 -*-
"""dsh-ear prototype 38 · 响度（EBU R128 + 波形统计）

2026-12-23：取长补短（同类插件 dsh-music-ear / dsh-better-ears 都在量这一组）。
之前听感卡的「多响」只有 rms_dyn_db（1 秒窗 p95−p5）——那是**动态**，不是**响度**：
  - 响度：整体多响（绝对刻度，LUFS，K 加权）
  - 起伏：LRA（响度范围）
  - 打没打到顶：真峰值 dBTP、削波占比
  - 宽不宽：立体声相关、side/mid

量法：
  - 响度用 ffmpeg 的 ebur128 滤镜（不重新发明 LUFS）：Integrated / LRA / True peak / 短时最大（M 峰）
  - 波形层用 numpy 分块读（不整首进内存）：rms / sample peak / crest / 削波 / 立体声相关 / side-mid

用法: python 38_loudness_probe.py <mix.wav> <outdir> [--label NAME] [--ffmpeg ffmpeg]
输出: <outdir>/loudness_<label>.json + 一行摘要
"""
import argparse
import json
import os
import re
import shutil
import subprocess


def ebur128(wav, ffmpeg="ffmpeg"):
    """ffmpeg ebur128=peak=true → {integrated_lufs, lra_lu, true_peak_dbtp, momentary_max_lufs}"""
    exe = ffmpeg or "ffmpeg"
    if not (shutil.which(exe) or os.path.isfile(exe)):
        return {}, "ffmpeg 找不到（%s）—— 响度（LUFS/LRA/真峰值）没量" % exe
    cmd = [exe, "-hide_banner", "-nostats", "-i", wav,
           "-filter_complex", "ebur128=peak=true", "-f", "null", "-"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=600)
    except Exception as e:
        return {}, "ebur128 跑挂了：%r" % e
    err = r.stderr or ""
    out = {}
    summ = err.split("Summary:")[-1] if "Summary:" in err else err
    for key, pat in (("integrated_lufs", r"\bI:\s*(-?[\d.]+)\s*LUFS"),
                     ("lra_lu", r"\bLRA:\s*([\d.]+)\s*LU"),
                     ("true_peak_dbtp", r"Peak:\s*(-?[\d.]+)\s*dBFS")):
        m = re.search(pat, summ)
        if m:
            out[key] = float(m.group(1))
    ms = [float(x) for x in re.findall(r"\bM:\s*(-?[\d.]+)", err)]
    if ms:
        out["momentary_max_lufs"] = max(ms)
    if r.returncode != 0 and not out:
        return out, "ebur128 退出码 %d" % r.returncode
    return out, ""


def waveform_stats(path):
    """numpy 分块：rms / sample peak / crest / 削波 / 立体声相关 / side-mid"""
    import numpy as np
    import soundfile as sf
    with sf.SoundFile(path) as f:
        sr, ch = f.samplerate, f.channels
        frames = f.frames
        block = max(1, int(sr * 4))
        sumsq = 0.0
        nall = 0
        peak = 0.0
        clip = 0
        sLR = sL = sR = sMid = sSide = 0.0
        while True:
            x = f.read(block, dtype="float32", always_2d=True)
            if len(x) == 0:
                break
            xd = x.astype("float64")
            sumsq += float(np.sum(xd ** 2))
            nall += int(xd.size)
            peak = max(peak, float(np.abs(xd).max()))
            clip += int(np.sum(np.abs(xd) >= 0.999))
            if ch == 2:
                L, R = xd[:, 0], xd[:, 1]
                sLR += float(np.sum(L * R))
                sL += float(np.sum(L * L))
                sR += float(np.sum(R * R))
                mid, side = (L + R) / 2.0, (L - R) / 2.0
                sMid += float(np.sum(mid * mid))
                sSide += float(np.sum(side * side))
        dur = frames / float(sr) if sr else 0.0
    res = {"dur": round(dur, 2), "sr": sr, "channels": ch}
    if nall:
        rms = float(np.sqrt(sumsq / nall))
        res["rms_dbfs"] = round(20 * np.log10(rms + 1e-12), 2)
        res["sample_peak_dbfs"] = round(20 * np.log10(peak + 1e-12), 2)
        res["crest_db"] = round(res["sample_peak_dbfs"] - res["rms_dbfs"], 2)
        res["clip_pct"] = round(clip / nall * 100.0, 4)
    if ch == 2 and sL > 0 and sR > 0:
        res["stereo_corr"] = round(sLR / float(np.sqrt(sL * sR)), 3)
        if sMid > 0:
            res["side_mid_db"] = round(10 * float(np.log10((sSide + 1e-12) / (sMid + 1e-12))), 2)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("outdir")
    ap.add_argument("--label", default="song")
    ap.add_argument("--ffmpeg", default="ffmpeg")
    a = ap.parse_args()
    label = "".join(c if (c.isalnum() or c in "-_.") else "_" for c in a.label)
    os.makedirs(a.outdir, exist_ok=True)

    res = {"label": label}
    try:
        res.update(waveform_stats(a.wav))
    except Exception as e:
        print("⚠ 波形统计失败：%r" % e)
    lufs, warn = ebur128(a.wav, a.ffmpeg)
    res.update(lufs)
    if warn:
        print("⚠ " + warn)

    outp = os.path.join(a.outdir, "loudness_%s.json" % label)
    json.dump(res, open(outp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    bits = []
    if res.get("integrated_lufs") is not None:
        bits.append("整体 %.1f LUFS" % res["integrated_lufs"])
    if res.get("lra_lu") is not None:
        bits.append("响度范围 %.1f LU" % res["lra_lu"])
    if res.get("true_peak_dbtp") is not None:
        bits.append("真峰值 %.1f dBTP" % res["true_peak_dbtp"])
    if res.get("momentary_max_lufs") is not None:
        bits.append("短时最大 %.1f LUFS" % res["momentary_max_lufs"])
    if res.get("rms_dbfs") is not None:
        bits.append("rms %.1f dBFS" % res["rms_dbfs"])
    if res.get("crest_db") is not None:
        bits.append("crest %.1f dB" % res["crest_db"])
    if res.get("clip_pct") is not None:
        bits.append("削波 %.4f%%" % res["clip_pct"])
    if res.get("stereo_corr") is not None:
        bits.append("立体声相关 %.2f" % res["stereo_corr"])
    if res.get("side_mid_db") is not None:
        bits.append("side/mid %.1f dB" % res["side_mid_db"])
    print("=" * 60)
    print("【响度】" + "｜".join(bits))
    print("->", outp)


if __name__ == "__main__":
    main()
