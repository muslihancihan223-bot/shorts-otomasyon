# -*- coding: utf-8 -*-
"""Gunun trend konularini ceker.
Sira: Google Trends RSS -> Wikipedia en cok okunanlar -> None (facts.json yedegi make_video.py'de)
API key gerektirmez.
"""
import urllib.request
import urllib.parse
import json
import re
import datetime

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

# Konu disi / uygunsuz sonuclari elemek icin basit filtre
BLOCKLIST = ["porn", "sex", "nude", "onlyfans", "leak", "shooting", "suicide"]


def _clean(items):
    out = []
    for t in items:
        t = re.sub(r"<.*?>", "", t).strip()
        if not t or len(t) < 3:
            continue
        low = t.lower()
        if any(b in low for b in BLOCKLIST):
            continue
        if t not in out:
            out.append(t)
    return out


def google_trends(geo="US"):
    """Google Trends gunluk RSS beslemesi."""
    url = "https://trends.google.com/trending/rss?geo=" + geo
    req = urllib.request.Request(url, headers=UA)
    xml = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")
    titles = re.findall(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", xml)
    # ilk title kanal basligi olur, onu at
    titles = [t for t in titles if "trends" not in t.lower()]
    return _clean(titles)[:10]


def wikipedia_top():
    """Dunun en cok okunan Wikipedia sayfalari."""
    d = datetime.date.today() - datetime.timedelta(days=1)
    url = ("https://wikimedia.org/api/rest_v1/metrics/pageviews/top/"
           "en.wikipedia/all-access/%d/%02d/%02d" % (d.year, d.month, d.day))
    req = urllib.request.Request(url, headers=UA)
    data = json.loads(urllib.request.urlopen(req, timeout=20).read())
    arts = data["items"][0]["articles"]
    skip = ("Main_Page", "Special:", "Wikipedia:", "Portal:", "File:", "Help:")
    names = []
    for a in arts:
        n = a["article"]
        if n.startswith(skip):
            continue
        names.append(n.replace("_", " "))
    return _clean(names)[:10]


def get_trending_topics():
    """Trend listesi dondurur. Hicbiri calismazsa bos liste."""
    for fn in (google_trends, wikipedia_top):
        try:
            topics = fn()
            if topics:
                print("[trend] kaynak:", fn.__name__, "->", topics[:5])
                return topics
        except Exception as e:
            print("[trend] %s hata: %s" % (fn.__name__, e))
    return []


if __name__ == "__main__":
    print(get_trending_topics())
