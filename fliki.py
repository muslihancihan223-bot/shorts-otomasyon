"""Fliki API yardimcisi: baglanti testi ve ses/dil listeleme.
Kullanim: python fliki.py sesler   (FLIKI_API_KEY ortam degiskeni gerekir)"""
import json, os, sys, time, urllib.request, urllib.parse

API = "https://api.fliki.ai/v1/"
KEY = os.environ.get("FLIKI_API_KEY", "").strip()

def get(path, **q):
    url = API + path + ("?" + urllib.parse.urlencode(q) if q else "")
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + KEY,
                                               "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read())
    return data.get("data", data) if isinstance(data, dict) else data

def post(path, body):
    req = urllib.request.Request(API + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError("HTTP %s %s" % (e.code, e.read()[:400]))
    return data.get("data", data) if isinstance(data, dict) else data


# Uyku formati ornegi: sakin masalci dili, "siz" hitabi, ansiklopedik -mistir ekleri yok.
ORNEK_TR = ("Gözlerinizi yavaşça kapatın ve nefesinizi bırakın. Şimdi sizi çok eski bir zamana, "
            "Ege'nin sessiz kıyılarına götürüyorum. Gece çökmüş, deniz neredeyse hiç kıpırdamıyor. "
            "Uzakta küçük bir gemi var, yelkenleri ay ışığında gümüş gibi parlıyor. Güvertede yorgun "
            "bir adam oturuyor; adı Odysseus. Yıllardır evine dönmeye çalışıyor ama denizler ona hep "
            "başka bir yol gösteriyor. Rüzgâr hafifçe esiyor, dalgalar teknenin kenarına usulca vuruyor. "
            "Odysseus gökyüzüne bakıyor ve yıldızları tek tek sayıyor... Her yıldız, geride bıraktığı "
            "bir anı gibi. Siz de onunla birlikte o yıldızlara bakın. Acele etmeye gerek yok. "
            "Bu gece deniz sakin, yolculuk uzun ve hikâye daha yeni başlıyor.")


def ses_dene():
    """Fliki'nin yalnizca ses ureten ucunu dener: ayni paragraf iki farkli hizda, ornek/ klasorune."""
    if not KEY:
        sys.exit("FLIKI_API_KEY bos")
    voice = os.environ.get("SES_ID", "67b344ca0efba34e631ca4f2")   # Doga (Ultra)
    os.makedirs("ornek", exist_ok=True)
    print("karakter:", len(ORNEK_TR))
    for hiz in (0.85, 1.0):
        t0 = time.time()
        try:
            r = post("generate/audio", {"content": ORNEK_TR, "voiceId": voice, "playbackRate": hiz, "format": "mp3"})
        except RuntimeError as e:
            print("[audio] hata (hiz %s): %s" % (hiz, e)); continue
        fid = r.get("fileId") or r.get("id")
        print("[audio] is:", fid, "| ham:", json.dumps(r)[:200])
        while time.time() - t0 < 420:
            st = get("generate/status", fileId=fid)
            durum = st.get("status")
            if durum == "success" and st.get("download"):
                yol = "ornek/doga_hiz_%s.mp3" % str(hiz).replace(".", "_")
                req = urllib.request.Request(st["download"], headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=120) as resp, open(yol, "wb") as f:
                    f.write(resp.read())
                print("[audio] hazir %.0f sn: %s (%d bayt) | durum:" % (time.time() - t0, yol, os.path.getsize(yol)),
                      json.dumps({k: v for k, v in st.items() if k != "download"})[:300])
                break
            if durum in ("failed", "error"):
                print("[audio] basarisiz:", st); break
            time.sleep(5)
        else:
            print("[audio] zaman asimi:", fid)


def tts_dene():
    """Anlik ses ucu (generate/text-to-speech): ayni paragraf iki hizda, ornek/ klasorune."""
    voice = os.environ.get("SES_ID", "67b344ca0efba34e631ca4f2")   # Doga (Ultra)
    os.makedirs("ornek", exist_ok=True)
    for hiz in (0.85, 1.0):
        t0 = time.time()
        try:
            r = post("generate/text-to-speech", {"content": ORNEK_TR, "voiceId": voice, "playbackRate": hiz,
                                                 "format": "mp3", "sampleRate": 48000})
        except RuntimeError as e:
            print("[tts] hata (hiz %s): %s" % (hiz, e)); continue
        print("[tts] yanit %.0f sn:" % (time.time() - t0), json.dumps({k: v for k, v in r.items() if k != "audio"})[:300])
        url = r.get("audio")
        if url:
            yol = "ornek/doga_hiz_%s.mp3" % str(hiz).replace(".", "_")
            if url.startswith("http"):
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=120) as resp, open(yol, "wb") as f:
                    f.write(resp.read())
            else:
                import base64
                open(yol, "wb").write(base64.b64decode(url.split(",")[-1]))
            print("[tts] kaydedildi:", yol, os.path.getsize(yol))


def durum():
    """FLIKI_IDLER (virgulle) islerinin ham durum yanitini yazar; hazirsa ornek/ klasorune indirir."""
    os.makedirs("ornek", exist_ok=True)
    for fid in filter(None, os.environ.get("FLIKI_IDLER", "").split(",")):
        req = urllib.request.Request(API + "generate/status?fileId=" + fid,
                                     headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            ham = json.loads(r.read())
        d = ham.get("data", ham) if isinstance(ham, dict) else ham
        print("[durum]", fid, json.dumps({k: v for k, v in (d or {}).items() if k != "download"})[:500],
              "| download var mi:", bool((d or {}).get("download")), "| ust anahtarlar:", list(ham)[:8])
        url = (d or {}).get("download") or (d or {}).get("file")
        if url:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=120) as resp, open("ornek/%s.mp3" % fid, "wb") as f:
                f.write(resp.read())
            print("[durum] indirildi:", fid, os.path.getsize("ornek/%s.mp3" % fid))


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
    {"sesler": sesler, "ses_dene": ses_dene, "durum": durum, "tts_dene": tts_dene}[sys.argv[1] if len(sys.argv) > 1 else "sesler"]()
