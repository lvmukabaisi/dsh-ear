# -*- coding: utf-8 -*-
"""看视频元信息（标题/简介/稿件信息），不拉字幕。用法: python _vid_info.py BV...
"""
import json, os, re, sys, urllib.request

COOKIES = os.environ.get("BILI_COOKIES") or os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "_看视频实验4", "bili_cookies.txt"))
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def load_cookie():
    parts = []
    with open(COOKIES, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            seg = line.split("\t")
            if len(seg) >= 7:
                parts.append("%s=%s" % (seg[5], seg[6]))
    return "; ".join(parts)


def get(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Referer": "https://www.bilibili.com/",
        "Cookie": load_cookie(), "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


for bv in sys.argv[1:]:
    d = get("https://api.bilibili.com/x/web-interface/view?bvid=" + bv)
    print("=" * 70)
    print(bv, "code", d.get("code"), d.get("message", ""))
    if d.get("code") != 0:
        continue
    v = d["data"]
    print("title:", v.get("title"))
    print("owner:", (v.get("owner") or {}).get("name"), "mid", (v.get("owner") or {}).get("mid"))
    print("duration:", v.get("duration"), "play:", (v.get("stat") or {}).get("view"))
    print("pubdate:", v.get("pubdate"))
    print("desc:", (v.get("desc") or "")[:800])
    pages = v.get("pages") or []
    if len(pages) > 1:
        for p in pages:
            print("  part:", p.get("page"), p.get("part"), p.get("duration"), "cid", p.get("cid"))
