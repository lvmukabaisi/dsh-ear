# -*- coding: utf-8 -*-
"""探 UP 主投稿列表（B 站 API）。用法: python _space_list.py <mid> [关键词]"""
import json, os, re, sys, time, hashlib, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
COOKIES = os.environ.get("BILI_COOKIES") or os.path.normpath(
    os.path.join(HERE, "..", "..", "_看视频实验4", "bili_cookies.txt"))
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


COOKIE = load_cookie()


def get(url, referer="https://space.bilibili.com/"):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Referer": referer, "Cookie": COOKIE,
        "Accept": "*/*", "Accept-Language": "zh-CN,zh;q=0.9",
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
    try:
        return json.loads(raw.decode("utf-8", "replace"))
    except Exception:
        return {"_raw": raw[:200].decode("utf-8", "replace")}


# WBI 签名（公开算法）
MIXIN = [46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
         27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
         37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4, 22,
         25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52]


def wbi_sign(params, img_key, sub_key):
    mixin = img_key + sub_key
    mixin = "".join(mixin[i] for i in MIXIN if i < len(mixin))[:32]
    p = dict(params)
    p["wts"] = int(time.time())
    p = {k: re.sub(r"[!'()*]", "", str(v)) for k, v in sorted(p.items())}
    query = urllib.parse.urlencode(p)
    w = hashlib.md5((query + mixin).encode()).hexdigest()
    return query + "&w_rid=" + w


def main():
    mid = sys.argv[1]
    kw = sys.argv[2] if len(sys.argv) > 2 else None
    # 1) 用户信息
    nav = get("https://api.bilibili.com/x/web-interface/nav", "https://www.bilibili.com/")
    print("nav code", nav.get("code"), "isLogin", (nav.get("data") or {}).get("isLogin"))
    wbi = (nav.get("data") or {}).get("wbi_img") or {}
    img = wbi.get("img_url", "").rsplit("/", 1)[-1].split(".")[0]
    sub = wbi.get("sub_url", "").rsplit("/", 1)[-1].split(".")[0]
    print("wbi keys", len(img), len(sub))

    # 2) 用户卡片
    d = get("https://api.bilibili.com/x/space/wbi/acc/info?mid=" + mid)
    print("acc/info code", d.get("code"), d.get("message", ""))
    if d.get("code") == 0:
        info = d["data"]
        print("name:", info.get("name"), "| sign:", (info.get("sign") or "")[:80], "| fans:", info.get("fans"))

    # 3) 投稿列表（wbi）
    import os as _os
    n_pages = int(_os.environ.get("SPACE_PAGES", "2"))
    for pn in range(1, n_pages + 1):
        params = {"mid": mid, "ps": 30, "pn": pn, "order": "pubdate", "tid": 0,
                  "platform": "web", "web_location": "1550101"}
        q = wbi_sign(params, img, sub)
        u = "https://api.bilibili.com/x/space/wbi/arc/search?" + q
        r = get(u)
        print("arc/search pn=%d code=%s msg=%s" % (pn, r.get("code"), r.get("message", "")))
        if r.get("code") != 0:
            print(str(r)[:300])
            break
        data = r["data"]
        page = data.get("page", {})
        print("  count:", page.get("count"), "ps:", page.get("ps"))
        vlist = (data.get("list") or {}).get("vlist") or []
        for v in vlist:
            title = re.sub(r"<[^>]+>", "", v.get("title", ""))
            print("  %s | %8s | %8s | %s" % (v.get("bvid"), v.get("length", ""), v.get("play"), title[:60]))
        if len(vlist) < 30:
            break
        time.sleep(1)
    if kw:
        u = "https://api.bilibili.com/x/web-interface/search/type?search_type=video&keyword=" + urllib.parse.quote(kw) + "&page=1"
        r = get(u, "https://search.bilibili.com/")
        print("search code", r.get("code"))
        for it in (r.get("data") or {}).get("result") or []:
            print("  S:", it.get("bvid"), "|", it.get("mid"), "|", re.sub(r"<[^>]+>", "", it.get("title", ""))[:50], "|", it.get("author"))


if __name__ == "__main__":
    main()
