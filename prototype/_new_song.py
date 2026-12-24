# -*- coding: utf-8 -*-
"""_new_song.py · 取歌一条：给 B 站 BV 号 → 元信息（先验）+ 音频流（+ 能拿的字幕）

用法:
  python _new_song.py BV号 [name] [--page N] [--no-subs] [--no-audio] [--force]

产物（都在 dsh-ear\\新歌\\）:
  <name>_src.m4a          最高码率的音频流（只下音频，不下视频；几 MB，不是几百 MB）
  meta_<name>.txt/.json   标题 / UP主 / 时长 / 发布 / 简介 / 分P（听之前先看这个）
  subtitle_<lan>.txt/.json  有字幕才下（AI 字幕也会有错字；画面硬字幕另说）

> 它只取，不接分析。"先听后看"：meta 可以听前看；**字幕/画面＝"看"，听完再翻**。
> 下完：ear_analyze(wav="新歌\\<name>_src.m4a", name="<name>") 一条走完。
"""
import argparse
import datetime
import json
import os
import subprocess
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
EARDIR = os.path.normpath(os.path.join(HERE, ".."))
SONG = os.path.join(EARDIR, "新歌")
COOKIES = os.path.normpath(os.path.join(EARDIR, "..", "_看视频实验4", "bili_cookies.txt"))

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def load_cookie():
    parts = []
    if os.path.exists(COOKIES):
        with open(COOKIES, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                seg = line.split("\t")
                if len(seg) >= 7:
                    parts.append("%s=%s" % (seg[5], seg[6]))
    return "; ".join(parts)


COOKIE = load_cookie()


def get_json(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Referer": "https://www.bilibili.com/",
        "Cookie": COOKIE, "Accept": "*/*", "Accept-Language": "zh-CN,zh;q=0.9"})
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.loads(r.read().decode("utf-8", "replace"))
    if d.get("code") != 0:
        raise SystemExit("API 失败 %s: %s" % (d.get("code"), d.get("message")))
    return d["data"]


def fetch(url, dst, timeout=120):
    total = 0
    with urllib.request.urlopen(urllib.request.Request(url, headers={
            "User-Agent": UA, "Referer": "https://www.bilibili.com/", "Cookie": COOKIE}),
            timeout=timeout) as r, open(dst, "wb") as f:
        while True:
            chunk = r.read(1 << 18)
            if not chunk:
                break
            f.write(chunk)
            total += len(chunk)
    return total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bvid")
    ap.add_argument("name", nargs="?", default="")
    ap.add_argument("--page", type=int, default=1)
    ap.add_argument("--no-subs", action="store_true")
    ap.add_argument("--no-audio", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()

    bv = a.bvid.strip()
    name = (a.name or bv).strip().lower()
    name = "".join(c if (c.isalnum() or c in "-_.") else "_" for c in name)
    os.makedirs(SONG, exist_ok=True)

    view = get_json("https://api.bilibili.com/x/web-interface/view?bvid=" + bv)
    pages = view.get("pages") or []
    pg = pages[a.page - 1] if pages else {"cid": view.get("cid"), "duration": view.get("duration"), "part": ""}
    cid = pg["cid"]
    owner = (view.get("owner") or {})
    pub = view.get("pubdate")
    try:
        pub_s = datetime.datetime.fromtimestamp(int(pub)).strftime("%Y-%m-%d %H:%M") if pub else ""
    except Exception:
        pub_s = str(pub or "")

    meta = {
        "bvid": bv, "page": a.page, "cid": cid,
        "title": view.get("title"), "owner": owner.get("name"), "owner_mid": owner.get("mid"),
        "duration": view.get("duration"), "pubdate": pub_s,
        "desc": view.get("desc") or "",
        "pages": [{"page": p.get("page"), "part": p.get("part"), "duration": p.get("duration"),
                   "cid": p.get("cid")} for p in pages],
    }
    json.dump(meta, open(os.path.join(SONG, "meta_%s.json" % name), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    lines = ["BV: %s（第 %d P）" % (bv, a.page),
             "标题: %s" % meta["title"],
             "UP: %s" % meta["owner"],
             "时长: %s 秒" % meta["duration"],
             "发布: %s" % pub_s]
    if len(pages) > 1:
        lines.append("分P: " + " / ".join("%s.%s(%ss)" % (p.get("page"), p.get("part"), p.get("duration")) for p in pages))
    lines.append("简介:")
    lines.append(meta["desc"][:1500])
    mtxt = os.path.join(SONG, "meta_%s.txt" % name)
    open(mtxt, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines[:5]))
    print("元信息 ->", mtxt)

    if not a.no_audio:
        out = os.path.join(SONG, name + "_src.m4a")
        if os.path.exists(out) and os.path.getsize(out) > 20000 and not a.force:
            print("音频已存在:", out)
        else:
            play = get_json("https://api.bilibili.com/x/player/playurl?bvid=%s&cid=%s&qn=80&fnval=4048&fourk=1"
                            % (bv, cid))
            dash = play.get("dash") or {}
            auds = list(dash.get("audio") or [])
            for k in ("dolby", "flac"):
                seg = dash.get(k)
                if isinstance(seg, dict) and seg.get("audio"):
                    auds.append(seg["audio"])
            if not auds:
                print("没有音频流（durl=%s）" % bool(play.get("durl")))
            else:
                au = max(auds, key=lambda x: x.get("bandwidth", 0))
                print("音频流: id=%s codec=%s %.1f kbps" % (au.get("id"), au.get("codecs"),
                                                          au.get("bandwidth", 0) / 1000))
                n = fetch(au["baseUrl"], out)
                print("音频 ->", out, "%.2f MB" % (n / 1e6))

    if not a.no_subs:
        subs_py = os.path.join(HERE, "_bili_subs.py")
        if os.path.exists(subs_py):
            print("--- 字幕（听之前别读） ---")
            r = subprocess.run([sys.executable, "-u", subs_py, bv, "--cid", str(cid), "--out", SONG],
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
            print((r.stdout or r.stderr or "").strip()[:1200])
        else:
            print("（没有 _bili_subs.py，跳过字幕）")

    print("下一步: ear_analyze(wav=\"新歌\\%s_src.m4a\", name=\"%s\")" % (name, name))


if __name__ == "__main__":
    main()
