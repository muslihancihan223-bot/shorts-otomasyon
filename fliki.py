"""Fliki API yardimcisi: baglanti testi ve ses/dil listeleme.
Kullanim: python fliki.py sesler   (FLIKI_API_KEY ortam degiskeni gerekir)"""
import json, os, sys, urllib.request, urllib.parse

API = "https://api.fliki.ai/v1/"
KEY = os.environ.get("FLIKI_API_KEY", "").strip()

def get(path, **q):
    url = API + path + ("?" + urllib.parse.urlencode(q) if q else "")
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + KEY,
                                               "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read())
    return data.get("data", data) if isinstance(data, dict) else data

def sesler():
    if not KEY:
        sys.exit("FLIKI_API_KEY bos")
    langs = get("languages")
    print("dil sayisi:", len(langs))
    for code in ("tr", "en"):
        lang = next((l for l in langs if str(l.get("code", "")).lower().startswith(code)
                     or str(l.get("name", "")).lower().startswith({"tr": "turk", "en": "engl"}[code])), None)
        if not lang:
            print("dil bulunamadi:", code, "| ornek kayit:", json.dumps(langs[:2])[:300]); continue
        print("\n## %s  languageId=%s" % (lang.get("name"), lang.get("_id")))
        dialects = get("dialects", languageId=lang["_id"])
        print("lehce ornegi:", json.dumps(dialects[:1])[:300], "| toplam:", len(dialects))
        dialects = [d for d in dialects if not d.get("languageId") or d.get("languageId") == lang["_id"]]
        for d in dialects:
            dn = str(d.get("name", ""))
            if code == "en" and not any(k in dn for k in ("US", "United States", "UK", "United Kingdom", "Brit")):
                continue
            try:
                voices = get("voices", languageId=lang["_id"], dialectId=d["_id"])
            except Exception as e:
                body = getattr(e, "read", lambda: b"")()[:200]
                print("ses listesi hatasi:", dn, e, body); continue
            print("\n### lehce: %s dialectId=%s | ses: %d" % (dn, d.get("_id"), len(voices)))
            for v in voices:
                st = ", ".join(s.get("style", "") for s in (v.get("styles") or []))
                print("- %s | %s | ultra=%s | id=%s | stiller: %s"
                      % (v.get("name"), v.get("gender"), v.get("isUltra"), v.get("_id"), st or "-"))

if __name__ == "__main__":
    {"sesler": sesler}[sys.argv[1] if len(sys.argv) > 1 else "sesler"]()
