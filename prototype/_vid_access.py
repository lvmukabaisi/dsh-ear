# -*- coding: utf-8 -*-
"""批量查视频是否充电专属（is_upower_exclusive）/ duration / 标题。
用法: python _vid_access.py BV1 BV2 ...
"""
import json, os, sys, time, urllib.request

COOK = os.environ.get("BILI_COOKIES") or os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "_看视频实验4", "bili_cookies.txt"))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"


def cookie():
    parts = []
    for l in open(COOK, encoding="utf-8", errors="ignore"):
        l = l.strip()
        if not l or l.startswith("#"):
            continue
        s = l.split("\t")
        if len(s) >= 7:
            parts.append(s[5] + "=" + s[6])
    return "; ".join(parts)


C = cookie()
for bv in sys.argv[1:]:
    try:
        req = urllib.request.Request(
            "https://api.bilibili.com/x/web-interface/view?bvid=" + bv,
            headers={"User-Agent": UA, "Referer": "https://www.bilibili.com/", "Cookie": C})
        d = json.load(urllib.request.urlopen(req, timeout=30))
        if d.get("code") != 0:
            print(bv, "ERR", d.get("code"), d.get("message"))
            continue
        v = d["data"]
        print("%s | dur %4ds | excl=%s | %s" % (
            bv, v.get("duration", 0), v.get("is_upower_exclusive"), (v.get("title") or "")[:48]))
    except Exception as e:
        print(bv, "EXC", type(e).__name__, str(e)[:80])
    time.sleep(0.3)
