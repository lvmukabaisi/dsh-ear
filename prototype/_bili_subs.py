# -*- coding: utf-8 -*-
"""_bili_subs.py · 拉 B 站字幕（**优先于语音识别**；18:50：不要去语音转文字，直接扒原字幕）

用法: python _bili_subs.py <BV号> [--cid CID] [--out 目录] [--pick ai-zh]
流程: x/player/v2?bvid=&cid= → data.subtitle.subtitles[]（lan / subtitle_url）
      → 下载 subtitle_url 的 json（body: [{from,to,content}]）→ 存 subtitle_<lan>.json + .txt
注意: B站字幕可能是 AI 生成（lan=ai-zh）——也会错字；有画面硬字幕时，用它核字。
"""
import argparse
import json
import os
import urllib.request

import os as _os
_here = _os.path.dirname(_os.path.abspath(__file__))
COOKIES = _os.environ.get("BILI_COOKIES") or _os.path.normpath(
    _os.path.join(_here, "..", "..", "_看视频实验4", "bili_cookies.txt"))
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def cookie_header():
    try:
        lines = [l.strip().split("\t") for l in open(COOKIES, encoding="utf-8", errors="ignore") if l.strip() and not l.startswith("#")]
        return "; ".join(p[5] + "=" + p[6] for p in lines if len(p) >= 7)
    except Exception:
        return ""


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": "https://www.bilibili.com/",
                                               "Cookie": cookie_header()})
    return json.load(urllib.request.urlopen(req, timeout=30))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bvid")
    ap.add_argument("--cid", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--pick", default="ai-zh")
    a = ap.parse_args()
    cid = a.cid
    if not cid:
        d = get(f"https://api.bilibili.com/x/player/pagelist?bvid={a.bvid}")
        if d.get("code") != 0 or not d.get("data"):
            print("pagelist 失败", d.get("code")); return
        cid = str(d["data"][0]["cid"])
        print("cid", cid, "pages", len(d["data"]))
    d = get(f"https://api.bilibili.com/x/player/v2?bvid={a.bvid}&cid={cid}")
    subs = ((d.get("data") or {}).get("subtitle") or {}).get("subtitles") or []
    if not subs:
        print("没有字幕（CC/AI 都没有）→ 只能看画面硬字幕/或另想"); return
    print("字幕列表:", [(s.get("lan"), s.get("lan_doc")) for s in subs])
    s = next((x for x in subs if x.get("lan") == a.pick), subs[0])
    url = s["subtitle_url"]
    if url.startswith("//"):
        url = "https:" + url
    body = get(url).get("body") or []
    print("lan", s.get("lan"), "lines", len(body))
    outdir = a.out or "."
    os.makedirs(outdir, exist_ok=True)
    json.dump(body, open(os.path.join(outdir, f"subtitle_{s.get('lan')}.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    with open(os.path.join(outdir, f"subtitle_{s.get('lan')}.txt"), "w", encoding="utf-8") as fh:
        for x in body:
            fh.write("[%6.1f] %s\n" % (x["from"], x.get("content", "")))
    print("->", os.path.join(outdir, f"subtitle_{s.get('lan')}.txt"))
    for x in body[:40]:
        print("%6.1f  %s" % (x["from"], x.get("content", "")))


if __name__ == "__main__":
    main()
