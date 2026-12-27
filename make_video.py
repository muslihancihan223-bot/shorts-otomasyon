# -*- coding: utf-8 -*-
"""
Odd Origins - Genel kultur Shorts otomasyonu v7
Akis:
  1) Claude rastgele bir alandan genel kultur konulari onerir.
  2) Her konu icin Wikipedia kaynagi toplanir.
  3) Claude yalnizca kaynaga dayanarak senaryo yazar, ayri kontrol denetler.
  4) Her sahneye Pexels'ten gercek video bulunur; kareler konuya uygunluk icin denetlenir.
     Uygun video bulunamayan sahneye Claude ozgun illustrasyon cizer.
  5) Kalite kontrolu gecerse YouTube'a yuklenir ve sabit bir yayin saatine zamanlanir.
DRY_RUN=1 ise video uretilir ama yuklenmez.
"""
import os
import motion   # 24 Ara 2026: HyperFrames kanca animasyonu, ilerleme cubugu, -14 LUFS
import sys
import json
import re
import math
import time
import random
import base64
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
import asyncio
import subprocess
import urllib.request
import urllib.parse
import urllib.error

ROOT = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(ROOT, "out")
os.makedirs(WORK, exist_ok=True)

CLAUDE_MODELS = ["claude-sonnet-5-5", "claude-haiku-5-5"]
GEMINI_MODELS = ["gemini-flash-latest", "gemini-3.8-flash", "gemini-flash-lite-latest"]
RETRY_CODES = {408, 429, 500, 502, 503, 504, 529}
RETRY_WAITS = [20, 60]
# Calisma butcesi (dk): asilirsa yapay zeka cagrilari yeniden denenmez, is GitHub'in
# zaman asimiyla iptal edilmeden once anlasilir bir hatayla biter. 0 = sinirsiz.
RUN_START = time.time()
RUN_BUDGET = float(os.environ.get("RUN_BUDGET_MIN") or 0) * 60

def _budget_over():
    return RUN_BUDGET > 0 and time.time() - RUN_START > RUN_BUDGET

def _fliki_inline_wait():
    """Ayni calismada Fliki icin beklenecek sure. Yapay zeka asamasi uzadiysa kisaltilir;
    boylece is GitHub'in 30 dk sinirinda iptal edilmeden siparis state'e kaydedilir
    (iptal edilen iste "Commit state" adimi calismaz, siparis ve kredi bosa gider)."""
    if RUN_BUDGET <= 0:
        return FLIKI_INLINE_WAIT
    left = RUN_BUDGET + 3 * 60 - (time.time() - RUN_START)   # yukleme + commit icin pay
    return int(max(0, min(FLIKI_INLINE_WAIT, left)))

def _is_timeout(e):
    return isinstance(e, TimeoutError) or (
        isinstance(e, urllib.error.URLError) and isinstance(getattr(e, "reason", None), TimeoutError))

# ---------------------------------------------------------------- kanallar
# CHANNEL=en -> Odd Origins (Ingilizce genel kultur), CHANNEL=tr -> Cihan Muslihan (Turkce mitoloji/tarih)
_MODERN_SENSITIVE = [
    "shooting", "shot", "crash", "attack", "bomb", "suicide", "rape", "abuse", "arrest", "charged",
    "trial", "lawsuit", "election", "vote", "ballot", "president", "senate", "congress",
    "cancer", "injury", "injured", "hospital", "disease", "virus", "out for the season",
    "alito", "trump", "biden", "harris", "stock", "bitcoin", "crypto", "bill",
]
_STYLES_COMMON = [
    "cinematic painterly digital art, dramatic side lighting, muted earthy palette, atmospheric depth",
    "bold flat vector illustration, bright teal and coral palette, clean geometric shapes, strong central subject",
    "vintage engraving-inspired illustration, sepia and cream tones, fine line shading, aged paper texture",
    "low-poly 3D look, cool blue and violet palette, soft rim light, crisp facets",
    "warm watercolor-style illustration, soft washes of ochre, rust and sky blue, gentle gradients",
    "modern flat vector editorial illustration, deep navy background, warm gold accents, layered shapes",
]
CHANNELS = {
    "en": {
        "name": "Odd Origins", "lang": "en", "language": "English",
        "audience": "a global English-speaking audience",
        "voice": "en-US-ChristopherNeural", "rate": "+8%", "words": "90 to 125",
        # Fliki: Odd Origins kimligi; krediler biterse sistem kendiliginden ucretsiz yonteme doner
        "fliki": {"voiceId": "64c3dc6bb09657c53fe4789d",          # Gregory (Ultra, ABD erkek anlatici)
                  "artStyle": "cinematic",                          # her konuya uyan sinematik AI gorseller
                  "subtitlePresetId": "builtin-bold-outline",
                  "bgMusicVolume": 15, "generateSfx": True, "addPauses": True,
                  "monthly_cap": 62,
                  "words": "80 to 110", "scenes": "9 to 12"},   # 115 kelimede Fliki 59-64 sn verebiliyordu
        "state": "state.json", "tz": "America/New_York", "hours": (20,),   # 17 Aralik 2026, Cihan: gunde 2 -> 1 (GitHub dakikasi); NY 20:00 medyan 142, 13:00 medyan 39 izl.
        "blocked": ["dead", "death", "dies", "died", "killed", "kill", "murder", "war"] + _MODERN_SENSITIVE,
        "styles": _STYLES_COMMON,
        "categories": [
            "ancient civilizations", "world history curiosities", "famous inventions", "astronomy and space",
            "animals and nature", "world geography", "famous works of art",
            # 27 Aralik 2026 haftalik degisiklik: 3 hafta ust uste zayif giden 3 alan cikarildi (28 gun medyani ~96):
            # "the human body" (Yawn 6, Blood cells 21, Situs inversus 83; n=3 medyan 21), "physics in daily life"
            # (Tea leaf 21, Kaye 38; medyan 30), "explorers and discoveries" (Franklin 25, Pigeon 21; medyan 24).
            # Olcum: 3 Ocak'ta en medyani (20-26 Ara: 6) ve kalan alanlarin medyani.
            # "classic literature" 15 Kasim 2026'da cikarildi: bu alandan gelen 3 Short (Chained library,
            # Action Park, Frankenstein) 39-50 izlenmede kaldi (kanal ort. ~314). Etki 22 Kasim'da olculecek.
            # 20 Aralik 2026 haftalik degisiklik: matematik Short'lari kanalin en iyileri (Buffon 967, Reuleaux 836,
            # Mobius 283; 28 gun medyani ~100) ve 17 Aralik'tan beri tek yayin saati (01:00 UTC) oldugu icin saat
            # etkisi karismiyor. "mathematics in daily life" ikinci kez (2 kat agirlik). Olcum: 27 Aralik.
            "origins of everyday objects", "mathematics in daily life", "mathematics in daily life",
            "architecture wonders", "origins of words and languages",
            "history of food", "music history", "oceans and earth science",
            # 23 Kasim 2026, Cihan istegi: "inanilmaz ama gercek" konsepti (or. tum gezegenler Dunya ile Ay
            # arasina sigar). Iki kez agirlik: digerlerinin 2 kati sik secilir. Etki 30 Kasim olcumunde.
            "unbelievable but true facts", "mind-blowing scale comparisons in nature and space",
        ],
    },
    "tr": {
        "name": "Cihan Muslihan", "lang": "tr", "language": "Turkish",
        "audience": "a Turkish audience that loves mythology, legends and ancient history",
        "voice": "tr-TR-AhmetNeural", "rate": "+5%", "words": "70 to 105",
        # Fliki: Cihan'in en iyi giden eski mitoloji videolarinin (Okeanos, Kykloplar, Boğaç Han) ayarlari
        "fliki": {"voiceId": "67b344ca0efba34e631ca4f2",          # Doga (Ultra, erkek)
                  "artStyle": "goldenHour",                         # altin-turuncu sinematik AI gorseller
                  "subtitlePresetId": "builtin-bold-outline",       # beyaz, konusulan kelime sari
                  "bgMusicVolume": 15, "generateSfx": True, "addPauses": True,
                  "monthly_cap": 40,                                # aylik en fazla Fliki videosu
                  "words": "65 to 95", "scenes": "9 to 12"},
        "state": "state_tr.json", "tz": "Europe/Istanbul", "hours": (20,),
        # mitolojide savas/olum anlatinin parcasi; yalnizca modern hassas konular elenir
        "blocked": ["murder"] + _MODERN_SENSITIVE,
        "styles": _STYLES_COMMON[:3] + [
            "ancient Greek red-figure pottery style, terracotta and black, elegant silhouettes, ornamental borders",
            "epic fantasy concept art, stormy sky, glowing highlights, deep shadows, heroic scale",
            "byzantine mosaic-inspired illustration, gold tesserae, deep blue and crimson, stylized figures",
        ],
        "categories": [
            "Greek mythology gods and titans", "Greek mythology heroes", "Greek mythology monsters and creatures",
            "Norse mythology", "Turkic and Central Asian mythology", "Egyptian mythology",
            "Mesopotamian mythology and epics", "Roman history curiosities", "ancient Greek history",
            "Trojan War and Homeric epics", "Hittites and ancient Anatolia", "lost cities and ancient wonders",
            "legendary kings and queens of antiquity", "Book of Dede Korkut and Turkic epics",
            # 13 Aralik 2026 haftalik degisiklik: savas/kusatma konulu Short'lar dagitim almiyor (Alesia 2,
            # Arsimet pencesi 1, Arsimet isini 0, Truva Ati 3, Tyre 62 izl.), mitolojik varlik konulari iyi
            # (Kelpie 1155, Apkallu 951, Argos 552, Anzu 419; 6-12 Aralik medyani 479). "ancient battles and famous
            # last stands" cikarildi, yerine "mythical creatures" ikinci kez (2 kat agirlik). Olcum: 20 Aralik.
            "mythical creatures around the world", "mythical creatures around the world",
            # 6 Aralik 2026 haftalik degisiklik: filozof Short'lari 3/3 kanal ortalamasinin ustunde
            # (Diogenes 1.217, Sokrates 1.249, Pythagoras 570; ayni donem tr ort. ~300-470). Etki 13 Aralik'ta:
            # bu alandan gelen Short'lar (uploads[].category) kanal medyanina gore okunacak.
            "famous ancient philosophers and their surprising lives",
        ],
    },
}
CHANNEL = (os.environ.get("CHANNEL") or "en").strip().lower()
CFG = CHANNELS[CHANNEL]
STATE_FILE = os.path.join(ROOT, CFG["state"])
VOICE = CFG["voice"]                 # kanal kimligi icin her videoda ayni ses
CHANNEL_NAME = CFG["name"]
CATEGORIES = CFG["categories"]
ILLUSTRATION_STYLE = random.choice(CFG["styles"])   # bir videoda tek stil, videolar arasi cesitlilik
VOICE_RATE = CFG["rate"]
HOOK_SECONDS = 3.0

MIN_SECONDS = 20
MAX_SECONDS = 58
MIN_REAL_CLIP_RATIO = 0.55
MAX_REVISIONS = 3
MAX_SOURCE_OVERLAP = 0.12   # senaryonun kaynaktan birebir alinabilecek en yuksek orani
DRY_RUN = os.environ.get("DRY_RUN", "").lower() in ("1", "true", "yes")

# Hassas konular: yanlis bilgi riski yuksek oldugu icin en basta elenir
BLOCKED_WORDS = CFG["blocked"]
UA = "shorts-otomasyon/5.0"

# ---------------------------------------------------------------- turkce anlatim uslubu
TR_NARRATION = (
    "TURKISH NARRATION STYLE (very important): tell it like a gifted native oral storyteller (a 'masalci' "
    "or 'meddah'), never like an encyclopedia or a school textbook. Use the simple past (-di/-dı) for "
    "events, the past continuous (-iyordu) to paint scenes, and occasionally the present tense for vivid "
    "moments. Use the legend form (-miş) only now and then, e.g. 'Derler ki...'. NEVER end sentences with "
    "the formal copula endings -dır/-dir/-tır/-tir, -mıştır/-miştir or -maktadır/-mektedir (wrong: "
    "'dönmemiştir', 'bilinmektedir', 'kabul edilir ki ... olmuştur'). Mix short and long sentences, use "
    "natural spoken connectors (Ama, İşte o an, Sonra, Derken). Example of the desired voice (style only, "
    "do not reuse its content): \"Gece çökmüştü ve dağın tepesinde rüzgâr usulca esiyordu. Prometheus "
    "ateşin başında uzun süre bekledi. Elindeki rezene sapını yavaşça kora yaklaştırdı; kıvılcım titredi, "
    "sonra sessizce tutuştu. Kimse görmeden dağdan indi. Aşağıda, karanlıkta üşüyen insanlar vardı. Onlara "
    "ilk kez ışığı getirdi. Derler ki o geceden sonra hiçbir ocak eskisi gibi sönmedi.\"")

_TR_FORMAL_END = re.compile(r"(d[ıiuü]r|t[ıiuü]r)$")

def tr_style_problems(text, allowed=1):
    """Ansiklopedik '-dir/-mistir/-mektedir' cumle sonlarini sayar; fazlaysa duzeltme istegi dondurur."""
    bad = []
    for sent in re.split(r"(?<=[.!?…])\s+", text.strip()):
        words = re.findall(r"[a-zçğıöşüâîû']+", sent.lower())
        if words and (_TR_FORMAL_END.search(words[-1]) or re.search(r"(makta|mekte)d[ıi]r", sent.lower())):
            bad.append(sent.strip())
    if len(bad) > allowed:
        return ["Rewrite in natural oral storytelling Turkish (simple past -di, past continuous -iyordu, "
                "vivid present). These sentences use the encyclopedic -dır/-mıştır/-mektedir ending, which "
                "is forbidden: " + " | ".join(bad[:8])]
    return []

# ---------------------------------------------------------------- state
def load_state():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def save_state(st):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=2)

# ---------------------------------------------------------------- yapay zeka
def _post_json(url, headers, body, timeout=300):
    req = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"),
        headers=dict({"Content-Type": "application/json"}, **headers))
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())

def _with_retry(label, call, quick429=False):
    """Gecici hatalarda bekleyip yeniden dener, kalici hatada hemen birakir.
    quick429: kota dolunca beklemeden siradaki modele gec."""
    last_err = None
    for wait in RETRY_WAITS + [None]:
        try:
            return call()
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", "ignore")[:200]
            except Exception:
                pass
            print("[%s] hata: %s %s" % (label, e, detail))
            last_err = e
            if e.code not in RETRY_CODES or (quick429 and e.code == 429):
                break
        except Exception as e:
            print("[%s] hata: %s" % (label, e))
            last_err = e
            if quick429 and _is_timeout(e):
                # model yanit vermiyor: ayni modeli 5 dk daha beklemek yerine siradakine gec
                break
        if _budget_over():
            print("[%s] calisma suresi butcesi doldu, yeniden denenmeyecek" % label)
            break
        if wait:
            print("[%s] %d sn sonra yeniden denenecek" % (label, wait))
            time.sleep(wait)
    raise last_err

CLAUDE_OFF = False   # bakiye/anahtar sorunu gorulurse bu calismada Claude bir daha denenmez

def ask_claude(prompt, max_tokens=5000):
    """prompt metin veya Claude icerik listesi (metin + gorsel) olabilir."""
    global CLAUDE_OFF
    key = (os.environ.get("ANTHROPIC_API_KEY") or "").strip()
    if CLAUDE_OFF or not key:
        raise RuntimeError("Claude kullanilamiyor")
    for model in CLAUDE_MODELS:
        def call():
            data = _post_json(
                "https://api.anthropic.com/v1/messages",
                {"x-api-key": key, "anthropic-version": "2023-06-01"},
                {"model": model, "max_tokens": max_tokens,
                 "messages": [{"role": "user", "content": prompt}]})
            return "".join(b.get("text", "") for b in data["content"])
        try:
            text = _with_retry("claude " + model, call)
            print("[ai] model calisti:", model)
            return text
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 402, 403):
                # kredi bitti / anahtar gecersiz: diger Claude modelleri de calismaz
                CLAUDE_OFF = True
                print("[ai] Claude devre disi, ucretsiz Gemini kullanilacak")
                break
        except Exception:
            continue
    raise RuntimeError("Claude modelleri yanit vermedi")

def _gemini_parts(prompt):
    """Claude bicimindeki icerigi (metin veya metin+gorsel listesi) Gemini parcalarina cevirir."""
    if isinstance(prompt, str):
        return [{"text": prompt}]
    parts = []
    for c in prompt:
        if c.get("type") == "image":
            parts.append({"inline_data": {"mime_type": c["source"]["media_type"],
                                          "data": c["source"]["data"]}})
        else:
            parts.append({"text": c.get("text", "")})
    return parts

# Butun Gemini modelleri ayni anda 503 verirse (15 Aralik'ta tr videosu bu yuzden uretilemedi)
# vazgecmeden once beklenip liste bastan denenir. Beklemeler calisma basina bir kez kullanilir.
GEMINI_OUTAGE_WAITS = [120, 240]

def _is_outage(e):
    return (isinstance(e, urllib.error.HTTPError) and e.code >= 500) or _is_timeout(e)

def ask_gemini(prompt, max_tokens=8192):
    while True:
        try:
            return _ask_gemini_once(prompt, max_tokens)
        except RuntimeError as e:
            # yalnizca senaryo gibi metin istekleri: gorsel denetimi bu bekleme hakkini tuketmesin
            if not (isinstance(prompt, str) and GEMINI_OUTAGE_WAITS and _is_outage(e.__cause__)):
                raise
            wait = GEMINI_OUTAGE_WAITS[0]
            if RUN_BUDGET > 0 and time.time() - RUN_START + wait > RUN_BUDGET:
                raise
            GEMINI_OUTAGE_WAITS.pop(0)
            print("[gemini] butun modeller yogun, %d sn sonra bastan denenecek" % wait)
            time.sleep(wait)

def _ask_gemini_once(prompt, max_tokens):
    key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not key:
        raise RuntimeError("GEMINI_API_KEY yok")
    last_err = None
    for model in GEMINI_MODELS:
        url = ("https://generativelanguage.googleapis.com/v1beta/models/"
               + model + ":generateContent?key=" + key)
        def call():
            data = _post_json(url, {}, {
                "contents": [{"parts": _gemini_parts(prompt)}],
                "generationConfig": {"temperature": 0.7, "maxOutputTokens": max_tokens},
            })
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
            if not text.strip():
                raise RuntimeError("bos yanit (%s)" % data["candidates"][0].get("finishReason"))
            return text
        try:
            text = _with_retry("gemini " + model, call, quick429=(model != GEMINI_MODELS[-1]))
            print("[ai] model calisti:", model)
            return text
        except Exception as e:
            last_err = e
            continue
    raise RuntimeError("Gemini modelleri yanit vermedi") from last_err

GROQ_MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]
GROQ_OFF = False

def ask_groq(prompt, max_tokens=6000):
    """Groq ucretsiz katman: OpenAI'in acik modeli gpt-oss (yalnizca metin)."""
    global GROQ_OFF
    key = (os.environ.get("GROQ_API_KEY") or "").strip()
    if GROQ_OFF or not key or not isinstance(prompt, str):
        raise RuntimeError("Groq kullanilamiyor")
    for model in GROQ_MODELS:
        def call():
            data = _post_json(
                "https://api.groq.com/openai/v1/chat/completions",
                {"Authorization": "Bearer " + key},
                {"model": model, "max_completion_tokens": min(max_tokens, 4000), "temperature": 0.7,
                 "reasoning_effort": "medium",
                 "messages": [{"role": "user", "content": prompt}]})
            text = data["choices"][0]["message"].get("content") or ""
            if not text.strip():
                raise RuntimeError("bos yanit")
            return text
        try:
            text = _with_retry("groq " + model, call, quick429=(model != GROQ_MODELS[-1]))
            print("[ai] model calisti:", model)
            return text
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                GROQ_OFF = True
                print("[ai] Groq anahtari gecersiz, devre disi")
                break
        except Exception:
            continue
    raise RuntimeError("Groq modelleri yanit vermedi")

def ask_ai(prompt, max_tokens=5000, prefer=None):
    """Sira: Claude (bakiye varsa) -> Groq gpt-oss -> Gemini. prefer="gemini" ile denetim gibi
    ikinci goz isteyen adimlarda once Gemini denenir; boylece yazan ve denetleyen farkli modeller olur."""
    errors = []
    if os.environ.get("ANTHROPIC_API_KEY") and not CLAUDE_OFF:
        try:
            return ask_claude(prompt, max_tokens)
        except Exception as e:
            errors.append(str(e))
    order = [("groq", ask_groq, max_tokens), ("gemini", ask_gemini, max(max_tokens, 8192))]
    if prefer == "gemini":
        order.reverse()
    for name, fn, mt in order:
        try:
            return fn(prompt, mt)
        except Exception as e:
            errors.append("%s: %s" % (name, e))
    raise RuntimeError("Yapay zeka yanit vermedi: " + "; ".join(errors))

def parse_json_block(text):
    text = re.sub(r"```json|```", "", text).strip()
    start = text.find("{")
    if start < 0:
        raise ValueError("JSON bulunamadi")
    return json.JSONDecoder().raw_decode(text[start:])[0]

def ask_json(prompt, max_tokens=5000, prefer=None, tries=3):
    """ask_ai + parse_json_block; bozuk JSON gelirse onarmayi dener, olmazsa yeniden sorar."""
    last = None
    for n in range(tries):
        text = ask_ai(prompt, max_tokens=max_tokens, prefer=prefer)
        try:
            return parse_json_block(text)
        except ValueError as e:  # JSONDecodeError de ValueError
            last = e
            fixed = re.sub(r",\s*([}\]])", r"\1", re.sub(r"```json|```", "", text))
            try:
                return parse_json_block(fixed)
            except ValueError:
                print("[ai] bozuk JSON (%s), yeniden soruluyor %d/%d" % (e, n + 1, tries), flush=True)
    raise last

# ---------------------------------------------------------------- konu + kaynak
def is_blocked(topic):
    t = " " + topic.lower() + " "
    return any(re.search(r"\b" + re.escape(w) + r"\b", t) for w in BLOCKED_WORDS)

def wikipedia_context(topic):
    """Konu icin en uygun Wikipedia maddesinin ozetini getirir."""
    params = urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": topic, "gsrlimit": 1, "prop": "extracts|info",
        "inprop": "url", "exintro": 1, "explaintext": 1, "exchars": 2500,
    })
    req = urllib.request.Request(
        "https://en.wikipedia.org/w/api.php?" + params, headers={"User-Agent": UA})
    data = json.loads(urllib.request.urlopen(req, timeout=20).read())
    pages = list((data.get("query") or {}).get("pages", {}).values())
    if not pages or len(pages[0].get("extract", "")) < 300:
        return None
    return {"topic": topic, "article": pages[0]["title"],
            "url": pages[0].get("fullurl", ""), "text": pages[0]["extract"]}

LAST_CATEGORY = None   # haftalik analiz icin: hangi alandan gelen Short nasil gitti

def propose_topics(used):
    """Rastgele alandan genel kultur konusu ister. Donus: konu, Wikipedia basliklari."""
    global LAST_CATEGORY
    category = random.choice(CATEGORIES)
    LAST_CATEGORY = category
    print("[konu] alan:", category)
    data = ask_json(
        "Suggest 10 English Wikipedia article titles in the field of '" + category + "' that could "
        "become fascinating short videos for " + CFG["audience"] + ". Favor concrete subjects "
        "with a surprising story and strong visual possibilities. Avoid living people, politics, "
        "graphic violence, medical topics, and overused trivia.\n"
        "Do not suggest any of these: " + json.dumps(used[-60:]) + "\n"
        'Return ONLY JSON: {"topics": ["Exact article title", "..."]}')
    topics = [str(t).strip() for t in data.get("topics", []) if str(t).strip()]
    random.shuffle(topics)
    return topics

_STOP = {"the", "and", "of", "in", "on", "a", "an", "s", "de", "la", "le", "von", "van", "der"}

def _norm_words(s):
    import unicodedata
    s = unicodedata.normalize("NFKD", s.lower().replace("ı", "i"))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return {w for w in re.findall(r"[a-z0-9]+", s) if len(w) >= 3 and w not in _STOP}

def _title_matches(topic, article, text=""):
    """Bulunan Wikipedia maddesi konuyla eslesmeli: baslik en az bir anlamli kelimeyi paylasir
    ya da konunun butun anlamli kelimeleri maddenin girisinde gecer (or. corpse wax -> Adipocere)."""
    a = _norm_words(article)
    tw = _norm_words(topic)
    if any(w in a or any(x.startswith(w[:5]) for x in a) for w in tw):
        return True
    body = _norm_words(text)
    return bool(tw) and all(w in body for w in tw)

def collect_sources(topics, used):
    sources = []
    for topic in topics[:15]:
        if topic.lower() in used:
            print("[kaynak] daha once kullanildi, atlandi:", topic)
            continue
        if is_blocked(topic):
            print("[kaynak] hassas konu, atlandi:", topic)
            continue
        try:
            src = wikipedia_context(topic)
        except Exception as e:
            print("[kaynak] hata:", topic, e)
            continue
        if src and not _title_matches(topic, src["article"], src.get("text", "")):
            # yapay zeka var olmayan bir baslik uydurmus olabilir; arama genel bir maddeye
            # (or. "Turkic mythology") duserse video genel ve sikici olur, bu konuyu atla
            print("[kaynak] madde konuyla eslesmedi, atlandi:", topic, "->", src["article"])
            src = None
        if src:
            sources.append(src)
        if len(sources) >= 6:
            break
    return sources

# Short formatlari sirayla degisir: kanal tek bir sablondan cikmis gibi gorunmesin (YouTube "inauthentic
# content" / tekrarlayan icerik kurali kanalin butunune bakar). Hepsi ayni dogruluk kurallarina tabidir.
FORMATS = {
    "story": ("Classic story: build the whole Short around one surprising angle or tension in the facts, "
              "told as a short story with a clear turn."),
    "assumption": ("Expectation vs. reality: open with what a viewer would naturally assume about this subject "
                   "(framed as an assumption, e.g. 'You would think...'), then reveal what the source actually "
                   "shows. Never invent a 'myth' and never claim that people widely believe something unless the "
                   "source says so."),
    "three": ("Three surprises: give exactly three surprising facts from the source, each sharper than the last, "
              "with the strongest one at the end. Say 'first', 'second', 'and the strangest' (or natural "
              "equivalents) so the structure is clear."),
    "mystery": ("Open question: start from the most puzzling detail in the source, walk through what is known "
                "step by step, and end on what the evidence suggests (or what remains unknown if the source says so)."),
}
FORMAT_ORDER = ["story", "assumption", "three", "mystery"]


def pick_format(state):
    # 25 Kas: rotasyon kapatildi. 20-23 Kas formatli Short'larda izlenme ~900 -> ~200, izlenme orani
    # ~%77 -> ~%55 dustu; 19 Kas oncesi tek kalip (hikaye) ve yorum cumlesi olmayan senaryoya donuldu.
    return "classic"


def make_story(sources, fmt="story"):
    blocks = []
    for i, s in enumerate(sources):
        blocks.append("[%d] TRENDING: %s\nARTICLE: %s\nSOURCE TEXT:\n%s"
                      % (i, s["topic"], s["article"], s["text"]))
    prompt = (
        "You write narration for '" + CHANNEL_NAME + "', a YouTube Shorts channel that teaches "
        "fascinating stories and general knowledge to " + CFG["audience"] + ". "
        "Write all viewer-facing text (scenes, hook_text, title, hashtags) in " + CFG["language"] + ".\n"
        "Below are candidate topics, each with reference text.\n\n"
        + "\n\n".join(blocks) + "\n\n"
        "Pick the ONE topic that makes the most fascinating and visually rich Short. "
        "Then write a narrated Short that leaves the viewer feeling they learned something real.\n\n"
        "ORIGINALITY RULES:\n"
        "- Do not summarize the article from start to finish. Find one surprising angle or "
        "tension in the facts and build the whole Short around that single idea.\n"
        "- Each scene must move that idea forward and connect to the previous one.\n"
        "- Use your own wording and interpretation. Never copy a phrase from the source.\n"
        "- Avoid generic openers and formulas; the structure should fit this particular story.\n"
        "\n"
        + (("FORMAT FOR THIS SHORT: " + FORMATS[fmt] + "\n\n") if fmt in FORMATS else "")
        + "ACCURACY RULES (most important):\n"
        "- State only facts supported by its SOURCE TEXT. Do not add outside facts, "
        "dates, numbers or quotes.\n"
        "- If the article is not clearly about the topic, do not choose it.\n"
        "- Refuse graphic violence, health advice, current politics, rumors, or the private life "
        "of a living person.\n"
        "- If no topic qualifies, return exactly {\"skip\": true}.\n\n"
        "STYLE RULES:\n"
        "- Line one is a curiosity hook that stops the scroll, true to the source. It must work in the "
        "first two seconds: a surprising claim, a strange contrast or a sharp question, never a slow intro.\n"
        "- 'hook_text' is the big on-screen text shown over the first seconds: a complete, punchy phrase "
        "of 3 to 7 words that makes people stop scrolling, true to the source, no hashtags or emojis.\n"
        "- " + _words() + " words in total, " + _scenes() + " scenes, each scene one short spoken sentence.\n"
        + (("- " + TR_NARRATION + "\n") if CFG["lang"] == "tr" else "") + _fliki_rules() +
        "- Natural, grammatically flawless spoken " + CFG["language"] + " as a native speaker would say it "
        "(check verb voice, suffixes and word order in the hook, title and every scene), no emojis, no clichés like 'did you know' or "
        "'in this video' (or their translations).\n"
        "- End by paying off the hook with a satisfying final fact, not a request to subscribe.\n"
        "- For each scene write an 'illustration' in English: one sentence describing a single simple, striking "
        "image that shows what that sentence says, with no text, no real person's likeness, no logos.\n"
        "- For each scene also write 'visual': a stock video search phrase of 2 to 4 concrete English "
        "words showing that scene's real subject or place, such as 'egyptian pyramids desert' or "
        "'ancient stone carving'. No people's names or abstract ideas. "
        "Every scene must have different imagery.\n\n"
        "Return ONLY valid JSON:\n"
        "{\n"
        '  "source_index": 0,\n'
        '  "hook_text": "short on-screen hook",\n'
        '  "title": "honest curiosity title naming the subject, max 70 characters, no hashtags",\n'
        '  "hashtags": ["#shorts", "#facts", "#relevanttag"],\n'
        '  "scenes": [{"text": "spoken sentence", "illustration": "image description", "visual": "stock search phrase"}],\n'
        '  "comment_question": "one short, open question for viewers in the comments about this story, in '
        + CFG["language"] + ', that invites an opinion or a guess (not yes/no, no emojis)"\n'
        "}"
    )
    story = _ask_story(prompt, sources)
    if not story:
        return None
    problems = review_story(story)
    for attempt in range(MAX_REVISIONS):
        if not problems:
            break
        print("[kontrol] senaryo duzeltiliyor (%d):" % (attempt + 1), problems)
        revised = _ask_story(
            prompt + "\n\nYour previous draft was:\n"
            + json.dumps({"source_index": story["source_index"], "hook_text": story.get("hook_text"),
                          "title": story["title"],
                          "hashtags": story.get("hashtags"), "scenes": story["scenes"]})
            + "\n\nFix these problems and return the full JSON again:\n- "
            + "\n- ".join(problems), sources)
        if not revised:
            return None
        story = revised
        problems = review_story(story)
    if problems:
        raise RuntimeError("senaryo kontrolu gecemedi: %s" % problems)
    print("[main] secilen konu:", story["source"]["topic"], "| kaynak:", story["source"]["article"],
          "| format:", fmt)
    story["format"] = fmt
    story["category"] = LAST_CATEGORY
    return add_series_closing(story)


# Seri kapanisi: izleyiciye kanalin devam eden bir seri oldugunu soyler (abone olmak icin sebep).
# Yapay zeka degil sabit metin; denetimden SONRA son sahneye eklenir ki her videoda ayni ve hatasiz olsun.
SERIES_CLOSING = {"en": "Tomorrow, another odd origin. Don't miss it.",
                  "tr": "Yarın başka bir kayıp efsane, kaçırma."}


def add_series_closing(story):
    closing = SERIES_CLOSING.get(CFG["lang"])
    scenes = story.get("scenes") or []
    if closing and scenes and not scenes[-1]["text"].rstrip().endswith(closing):
        scenes[-1]["text"] = scenes[-1]["text"].rstrip() + " " + closing
    return story

def source_overlap(script, source):
    """Senaryodaki 6 kelimelik dizilerin kaynakta birebir gecme orani."""
    def tokens(t):
        return re.findall(r"[a-z0-9']+", t.lower())
    a, b = tokens(script), tokens(source)
    grams = [tuple(a[i:i + 6]) for i in range(len(a) - 5)]
    if not grams:
        return 0.0
    known = {tuple(b[i:i + 6]) for i in range(len(b) - 5)}
    return sum(1 for g in grams if g in known) / float(len(grams))

def review_story(story):
    """Yayin oncesi denetim. Donus: sorun listesi (bossa onayli)."""
    script = " ".join(sc["text"] for sc in story["scenes"])
    source = story["source"]["text"]
    problems = []
    if CFG["lang"] == "tr":
        problems += tr_style_problems(script + " " + story.get("hook_text", ""), allowed=0)
    overlap = source_overlap(script, source)
    print("[kontrol] kaynakla birebir benzerlik: %%%d" % round(overlap * 100))
    if overlap > MAX_SOURCE_OVERLAP:
        problems.append("Too much wording is copied from the source. Rewrite in original words.")
    verdict = ask_json(
        "You are a strict fact checker and editor reviewing a YouTube Short before publication.\n\n"
        "SOURCE TEXT:\n" + source + "\n\nTITLE: " + story["title"] + "\nON-SCREEN HOOK: "
        + story.get("hook_text", "") + "\nSCRIPT:\n" + script + "\n\n"
        "Reject only for serious problems: (1) a concrete factual claim or title claim that the "
        "source contradicts or does not support, or a statement that would leave viewers with a "
        "false impression; (2) it reads like a plain article summary with no clear angle; "
        "(3) the hook or on-screen hook is false or the ending never pays it off; "
        "(4) it gives medical, legal, financial or political advice; "
        "(5) the title, on-screen hook or script has grammar mistakes or unnatural phrasing for a native "
        + CFG["language"] + " speaker (give the corrected wording).\n"
        "Natural storytelling, fair paraphrase and light figurative language are acceptable. "
        "Do not reject for nuance or word choice when the overall meaning is accurate.\n"
        'Return ONLY JSON: {"approved": true or false, "problems": ["specific fix", "..."]}',
        prefer="gemini")
    print("[kontrol] denetim:", verdict)
    if not verdict.get("approved"):
        problems.extend(str(x) for x in verdict.get("problems", [])) 
        if not verdict.get("problems"):
            problems.append("Editor rejected the script. Improve accuracy and the angle.")
    return problems

def _ask_story(prompt, sources, tries=2):
    """Yapay zekadan senaryo ister; yanit bozuk/yarim JSON ise ayni istegi bir kez daha dener.
    Denetim kurallari degismez, yalnizca okunamayan yanit yeniden istenir."""
    for i in range(tries):
        try:
            return _parse_story(ask_ai(prompt), sources)
        except (ValueError, KeyError, TypeError, AssertionError) as e:
            if i == tries - 1:
                raise
            print("[ai] senaryo yaniti okunamadi (%s), yeniden isteniyor" % e)

def _parse_story(text, sources):
    story = parse_json_block(text)
    if story.get("skip"):
        return None
    idx = int(story["source_index"])
    assert 0 <= idx < len(sources), "gecersiz kaynak"
    scenes = []
    for sc in story.get("scenes", []):
        text = str(sc.get("text", "")).strip()
        if text:
            scenes.append({"text": text,
                           "illustration": str(sc.get("illustration", "")).strip() or text,
                           "visual": str(sc.get("visual", "")).strip() or "cinematic landscape"})
    assert story.get("title") and len(scenes) >= 4, "senaryo eksik"
    story["scenes"] = scenes
    story["hook_text"] = re.sub(r"\s+", " ", str(story.get("hook_text") or "")).strip()[:60]
    story["source"] = sources[idx]
    story["source_index"] = idx
    story["comment_question"] = re.sub(r"\s+", " ", str(story.get("comment_question") or "")).strip()[:200]
    return story

# ---------------------------------------------------------------- tts
async def _tts_line(text, voice, mp3_path):
    import edge_tts
    words = []
    try:
        com = edge_tts.Communicate(text, voice, rate=VOICE_RATE, boundary="WordBoundary")
    except TypeError:
        com = edge_tts.Communicate(text, voice, rate=VOICE_RATE)
    with open(mp3_path, "wb") as f:
        async for chunk in com.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append({"start": chunk["offset"] / 1e7,
                              "dur": chunk["duration"] / 1e7,
                              "word": chunk["text"]})
    return words

def media_duration(path):
    out = subprocess.check_output([
        "ffprobe", "-v", "quiet", "-show_entries", "format=duration",
        "-of", "csv=p=0", path])
    return float(out.strip())

def concat_list(files, list_path):
    with open(list_path, "w", encoding="utf-8") as f:
        for s in files:
            f.write("file '%s'\n" % s.replace("'", r"'\''"))

def tts_scenes(scenes, voice, final_mp3):
    """Sahneleri seslendirir. Donus: kelimeler, sahne sureleri, toplam sure."""
    all_words, seg_files, durations = [], [], []
    offset = 0.0
    for i, sc in enumerate(scenes):
        seg = os.path.join(WORK, "line_%02d.mp3" % i)
        words = None
        for deneme in range(4):
            try:
                words = asyncio.run(_tts_line(sc["text"], voice, seg))
                break
            except Exception as e:
                print("[tts] sahne %d deneme %d hata: %s" % (i, deneme + 1, str(e)[:120]))
                if deneme == 3:
                    raise
                time.sleep(3 * (deneme + 1))
        dur = media_duration(seg)
        if not words:
            toks = sc["text"].split()
            step = dur / max(len(toks), 1)
            words = [{"start": j * step, "dur": step, "word": w} for j, w in enumerate(toks)]
        for w in words:
            all_words.append({"start": w["start"] + offset, "dur": w["dur"], "word": w["word"]})
        offset += dur
        durations.append(dur)
        seg_files.append(seg)
    lst = os.path.join(WORK, "segs.txt")
    concat_list(seg_files, lst)
    subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                           "-i", lst, "-c:a", "libmp3lame", "-b:a", "192k", final_mp3])
    return all_words, durations, media_duration(final_mp3)

# ---------------------------------------------------------------- altyazi
def upper_text(w):
    if CFG["lang"] == "tr":
        w = w.replace("i", "İ").replace("ı", "I")
    return w.upper()

def build_ass(words, path, hook=""):
    """3'erli kelime gruplari; konusulan kelime sari vurgulanir. Basta buyuk kanca yazisi."""
    header = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n"
              "WrapStyle: 0\nScaledBorderAndShadow: yes\n\n"
              "[V4+ Styles]\n"
              "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, "
              "BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV\n"
              "Style: Main,DejaVu Sans,80,&H00FFFFFF,&H00000000,&H96000000,-1,1,7,2,2,70,70,560\n"
              "Style: Hook,DejaVu Sans,94,&H00FFFFFF,&H28000000,&H00000000,-1,3,22,0,8,90,90,300\n\n"
              "[Events]\n"
              "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")

    def ts(t):
        cs = int(round(t * 100))
        return "%d:%02d:%02d.%02d" % (cs // 360000, cs % 360000 // 6000, cs % 6000 // 100, cs % 100)

    def clean(w):
        return upper_text(re.sub(r"[{}\\]", "", w))

    events = []
    for g in range(0, len(words), 3):
        grp = words[g:g + 3]
        for k, w in enumerate(grp):
            start = w["start"]
            if k + 1 < len(grp):
                end = grp[k + 1]["start"]
            elif g + 3 < len(words):
                end = min(words[g + 3]["start"], w["start"] + w["dur"] + 0.4)
            else:
                end = w["start"] + w["dur"] + 0.4
            if end <= start:
                end = start + 0.05
            parts = []
            for m, x in enumerate(grp):
                # konusulan kelime sari ve "pop" eder: buyuk baslar, 0.14 sn'de yerine oturur
                parts.append(("{\\c&H0000E5FF&\\fscx122\\fscy122\\t(0,140,\\fscx106\\fscy106)}%s"
                              "{\\c&H00FFFFFF&\\fscx100\\fscy100}" % clean(x["word"]))
                             if m == k else clean(x["word"]))
            events.append("Dialogue: 0,%s,%s,Main,,0,0,0,,%s" % (ts(start), ts(end), " ".join(parts)))
    hook = re.sub(r"[{}\\]", "", hook or "").strip()
    if hook:
        events.insert(0, "Dialogue: 1,%s,%s,Hook,,0,0,0,,{\\fad(0,350)}%s"
                      % (ts(0), ts(HOOK_SECONDS), upper_text(hook)))
    with open(path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(events) + "\n")

# ---------------------------------------------------------------- gorseller
def pexels_clip(query, out_path, min_dur, used_ids):
    key = (os.environ.get("PEXELS_API_KEY") or "").strip()
    if not key:
        return False
    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
    url = ("https://api.pexels.com/videos/search?query=" + urllib.parse.quote(query)
           + "&orientation=portrait&size=large&per_page=15")
    try:
        req = urllib.request.Request(url, headers={"Authorization": key, "User-Agent": ua})
        vids = json.loads(urllib.request.urlopen(req, timeout=30).read()).get("videos", [])
    except Exception as e:
        print("[pexels] arama hatasi:", query, e)
        return False
    vids = [v for v in vids if v.get("id") not in used_ids]
    # sahneyi dolduracak kadar uzun klipler one gelsin, ilk sonuclar daha alakali
    vids.sort(key=lambda v: 0 if (v.get("duration") or 0) >= min_dur else 1)
    for v in vids[:6]:
        files = [f for f in v.get("video_files", [])
                 if (f.get("height") or 0) >= 1280 and (f.get("height") or 0) > (f.get("width") or 0)
                 and "mp4" in (f.get("file_type") or "mp4")]
        if not files:
            continue
        # 1920 ve ustunun en kucugu; yoksa eldeki en yuksek cozunurluk
        hd = sorted([f for f in files if f["height"] >= 1920], key=lambda f: f["height"])
        best = hd[0] if hd else max(files, key=lambda f: f["height"])
        try:
            dreq = urllib.request.Request(best["link"], headers={"User-Agent": ua})
            with urllib.request.urlopen(dreq, timeout=120) as r, open(out_path, "wb") as f:
                f.write(r.read())
            media_duration(out_path)
            used_ids.add(v.get("id"))
            return True
        except Exception as e:
            print("[pexels] indirme hatasi:", e)
    return False

_STOP = {"a", "an", "the", "and", "or", "of", "in", "on", "up", "at", "to", "with", "from", "for", "by"}

def fallback_query(query):
    words = [w for w in query.split() if w.lower() not in _STOP]
    return " ".join(words[-2:]) if len(words) > 2 else "cinematic landscape"

SVG_FORBIDDEN = re.compile(r"<\s*(script|text|image|foreignObject|iframe)\b|href\s*=\s*['\"](?!#)|url\(\s*['\"]?(?!#)", re.I)

def make_illustration(scene, index, out_path):
    """Claude'a sahne icin SVG cizdirir ve PNG'ye cevirir. Basarisizsa False."""
    prompt = (
        "Draw one illustration as a complete, standalone SVG for a vertical video.\n"
        "IMAGE: " + scene["illustration"] + "\nSTYLE: " + ILLUSTRATION_STYLE + "\n"
        "Rules: viewBox='0 0 1080 1920' with a full background; keep the main subject in the upper "
        "two thirds because captions cover the lower area; draw with shapes, paths and gradients. "
        "Do not use text, raster images, external links or scripts. Keep the code under 15 KB. "
        "Make it detailed and polished, not a simple icon. Return ONLY the SVG code.")
    try:
        text = ask_ai(prompt, max_tokens=16000)
        m = re.search(r"<svg\b.*?</svg>", text, re.S | re.I)
        if not m:
            print("[cizim] sahne %d: SVG tamamlanmadi (%d karakter)" % (index + 1, len(text)))
            return False
        found = SVG_FORBIDDEN.search(m.group(0))
        if found:
            print("[cizim] sahne %d: izin verilmeyen oge: %s" % (index + 1, found.group(0)[:40]))
            return False
        svg = os.path.join(WORK, "art_%02d.svg" % index)
        with open(svg, "w", encoding="utf-8") as f:
            f.write(m.group(0))
        try:
            subprocess.check_call(["rsvg-convert", "-w", "1620", "-h", "2880", "-o", out_path, svg])
        except (OSError, subprocess.CalledProcessError):
            import cairosvg   # apt kurulumu basarisiz olursa yedek donusturucu
            cairosvg.svg2png(url=svg, write_to=out_path, output_width=1620, output_height=2880)
        return True
    except Exception as e:
        print("[cizim] sahne %d hata: %s" % (index + 1, e))
        return False

def frame_b64(path):
    """Gorsel veya klipten kucuk JPEG kare alir."""
    frame = path + ".jpg"
    seek = [] if path.endswith(".png") else ["-ss", "%.2f" % (media_duration(path) / 2)]
    subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error"] + seek + ["-i", path,
                           "-frames:v", "1", "-vf", "scale=-2:480", "-q:v", "5", frame])
    with open(frame, "rb") as f:
        return base64.b64encode(f.read()).decode("ascii")

def rejected_visuals(scenes, items):
    """Claude'a kareleri gosterir, sahneye uymayanlarin sira numaralarini dondurur."""
    content, indexes = [], []
    for i, (sc, item) in enumerate(zip(scenes, items)):
        if not item:
            continue
        try:
            data = frame_b64(item)
        except Exception as e:
            print("[gorsel] kare alinamadi:", i + 1, e)
            continue
        indexes.append(i)
        content.append({"type": "text", "text": "Scene %d narration: %s" % (i + 1, sc["text"])})
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                    "data": data}})
    if not content:
        return []
    content.append({"type": "text", "text":
        "Each image is the background for that scene of a general knowledge video. List scenes whose "
        "image is broken, empty, ugly, misleading, or unrelated to the subject of the narration, or "
        "which shows readable text, a book title or a logo. A modern city behind a story about the "
        "ancient world is unrelated. An image that shows a different animal, species, object or place "
        "than the one named in the narration (for example an anteater in a story about pangolins) is "
        "misleading and must be listed. Attractive imagery that clearly evokes the subject is acceptable. "
        'Return ONLY JSON: {"bad_scenes": [scene numbers]}'})
    try:
        bad = [int(x) - 1 for x in ask_json(content).get("bad_scenes", [])]
        return [i for i in indexes if i in bad]
    except Exception as e:
        print("[gorsel] kare kontrolu atlandi:", e)
        return []

def normalize_visual(item, last_item, index, target, out_path):
    """PNG'ye yavas hareket verir, videoyu dikey formata getirir."""
    common = ["-t", "%.3f" % target, "-an", "-c:v", "libx264", "-preset", "veryfast",
              "-crf", "18", "-pix_fmt", "yuv420p", out_path]
    base = ["ffmpeg", "-y", "-loglevel", "error"]
    if item and item.endswith(".png"):
        frames = int(math.ceil(target * 30)) + 2
        zoom = ("min(1+0.10*on/%d,1.10)" % frames) if index % 2 == 0 else ("max(1.10-0.10*on/%d,1)" % frames)
        vf = ("zoompan=z='%s':x='iw/2-(iw/zoom/2)':y='ih/3-(ih/zoom/3)':d=%d:s=1080x1920:fps=30,setsar=1"
              % (zoom, frames))
        subprocess.check_call(base + ["-i", item, "-vf", vf] + common)
        return
    vf = ("scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,"
          "crop=1080:1920,setsar=1,fps=30")
    if item:
        source = ["-stream_loop", "-1", "-i", item]
    elif last_item and not last_item.endswith(".png"):
        source = ["-stream_loop", "-1", "-ss", "2", "-i", last_item]
    elif last_item:
        source = ["-loop", "1", "-i", last_item]
    else:
        source = ["-f", "lavfi", "-i", "color=c=0x0d0d1a:s=1080x1920:r=30"]
    subprocess.check_call(base + source + ["-vf", vf] + common)

def build_visuals(scenes, durations):
    """Oncelik gercek video; uymayan sahneye illustrasyon. Donus: video, gorsel sayisi."""
    used_ids, items = set(), []
    for i, dur in enumerate(durations):
        raw = os.path.join(WORK, "raw_%02d.mp4" % i)
        ok = pexels_clip(scenes[i]["visual"], raw, dur, used_ids)
        print("[gorsel] sahne %d: %s -> %s" % (i + 1, scenes[i]["visual"], "video bulundu" if ok else "yok"))
        items.append(raw if ok else None)

    # uymayan videolara bir kez baska video denenir
    bad = rejected_visuals(scenes, items)
    print("[gorsel] uygun bulunmayan sahneler:", [i + 1 for i in bad])
    for i in bad:
        alt = os.path.join(WORK, "alt_%02d.mp4" % i)
        items[i] = alt if pexels_clip(scenes[i]["visual"], alt, durations[i], used_ids) else None
    for i in rejected_visuals(scenes, items):
        items[i] = None

    # hala bos olan sahnelere once daha genis bir video aramasi
    for i, x in enumerate(items):
        if not x:
            q = fallback_query(scenes[i]["visual"])
            wide = os.path.join(WORK, "wide_%02d.mp4" % i)
            if pexels_clip(q, wide, durations[i], used_ids):
                print("[gorsel] sahne %d genis arama: %s -> video bulundu" % (i + 1, q))
                items[i] = wide
    for i in rejected_visuals(scenes, items):
        if items[i] and "wide_" in items[i]:
            items[i] = None

    # hala bos olan sahnelere illustrasyon cizilir
    def draw(i):
        path = os.path.join(WORK, "art_%02d.png" % i)
        for attempt in range(2):
            if make_illustration(scenes[i], i, path):
                return path
        return None

    missing = [i for i, x in enumerate(items) if not x]
    print("[cizim] cizilecek sahneler:", [i + 1 for i in missing])
    if missing:
        with ThreadPoolExecutor(max_workers=1 if CLAUDE_OFF else 3) as pool:
            for i, new in zip(missing, pool.map(draw, missing)):
                items[i] = new
        for i in rejected_visuals(scenes, items):
            if i in missing:
                print("[cizim] sahne %d yetersiz" % (i + 1))
                items[i] = None

    normalized, real, last_item = [], 0, None
    for i, dur in enumerate(durations):
        seg = os.path.join(WORK, "scene_%02d.mp4" % i)
        target = dur + (0.6 if i == len(scenes) - 1 else 0)
        normalize_visual(items[i], last_item, i, target, seg)
        if items[i]:
            real += 1
            last_item = items[i]
        normalized.append(seg)
    lst = os.path.join(WORK, "scenes.txt")
    concat_list(normalized, lst)
    joined = os.path.join(WORK, "scenes.mp4")
    subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                           "-i", lst, "-c", "copy", joined])
    return joined, real

# ---------------------------------------------------------------- render

# ---------------------------------------------------------------- fliki
FLIKI_KEY = os.environ.get("FLIKI_API_KEY", "").strip()
FLIKI_API = "https://api.fliki.ai/v1/"
FLIKI_INLINE_WAIT = 12 * 60          # ayni calismada bekleme
FLIKI_MAX_AGE = 6 * 3600             # bekleyen siparis bundan eskiyse vazgecilir

def fliki_profile(state):
    """Bu calismada Fliki kullanilacaksa profili dondurur, yoksa None (ucretsiz yonteme donulur)."""
    prof = CFG.get("fliki")
    if not prof or not FLIKI_KEY or os.environ.get("NO_FLIKI"):
        return None
    usage = state.get("fliki_usage") or {}
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    if usage.get("month") == month and usage.get("count", 0) >= prof.get("monthly_cap", 0):
        print("[fliki] aylik sinir doldu (%d), ucretsiz yonteme geciliyor" % usage["count"])
        return None
    return prof

def _words():
    prof = CFG.get("fliki") if FLIKI_KEY else None
    return (prof or {}).get("words") or CFG["words"]

def _scenes():
    prof = CFG.get("fliki") if FLIKI_KEY else None
    return (prof or {}).get("scenes") or "6 to 9"

def _fliki_rules():
    """Fliki her sahne cumlesinden bir yapay zeka gorseli uretir; senaryo buna gore yazilir."""
    if not (CFG.get("fliki") and FLIKI_KEY):
        return ""
    rules = ("- Each scene sentence becomes ONE AI-generated image, so every sentence must name a concrete, "
             "visible subject (a figure, creature, place or object) and stay under 14 words. Avoid abstract "
             "sentences with nothing to show.\n"
             "- Structure: scene 1 is a mysterious hook that withholds the name; the name is revealed in scene "
             "2 or 3 as its own short sentence (e.g. 'Adı Okeanos.'); the middle builds the story with one "
             "surprising turn; the last scene pays off the hook and echoes the first line so the video loops.\n")
    if CFG["lang"] == "tr":
        rules += ("- Hashtags: 3 to 5 relevant Turkish tags such as #mitoloji #yunanmitolojisi #tarih plus "
                  "#shorts; never unrelated trending tags like #motivation.\n")
    return rules

def _fliki(method, path, body=None):
    req = urllib.request.Request(
        FLIKI_API + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": "Bearer " + FLIKI_KEY, "Content-Type": "application/json",
                 "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError("Fliki %s %s: HTTP %s %s" % (method, path, e.code, e.read()[:300]))

def fliki_submit(scenes, prof, title):
    """Onayli senaryoyu Fliki'ye gonderir; dosya kimligini dondurur."""
    script = "\n".join(re.sub(r"\s+", " ", sc["text"]).strip() for sc in scenes)
    job = {"workflowType": "script", "workflowFormat": "video", "content": script,
           "voiceId": prof["voiceId"], "aspectRatio": "9:16", "resolution": "1080p",
           "visuals": "ai", "artStyle": prof["artStyle"], "sceneBreakdown": "lineBreak",
           # 23 Kas 2026: slayt gorunumu yerine hareketli gorseller (Cihan istegi). Ek kredi yok.
           "imageAnimationPreset": prof.get("animation", "Mix"),
           "subtitlePresetId": prof["subtitlePresetId"], "highlightSubtitles": True,
           "bgMusicVolume": prof["bgMusicVolume"], "generateSfx": prof["generateSfx"],
           "addPauses": prof["addPauses"], "fileName": title[:80], "shouldExport": True}
    res = _fliki("POST", "generate/video", {"file": "Otomasyon " + CHANNEL_NAME, "payload": [job]})
    files = ((res.get("data") or {}).get("filesCreated") or [])
    if not res.get("success", True) or not files:
        raise RuntimeError("Fliki is olusturmadi: %s" % json.dumps(res)[:300])
    print("[fliki] is baslatildi:", files[0], "| editor: https://app.fliki.ai/editor/" + files[0])
    return files[0]

def fliki_wait(file_id, out_mp4, max_wait):
    """Dosya hazirsa indirir ve "ready" dondurur; surede bitmezse "wait"; Fliki hata verirse "failed"."""
    t0, last = time.time(), None
    while True:
        try:
            st = _fliki("GET", "generate/status?fileId=" + urllib.parse.quote(file_id))
            d = st.get("data") or st
        except RuntimeError as e:
            print("[fliki] durum okunamadi:", e)
            d = {}
        status = d.get("status")
        if status != last:
            print("[fliki] durum: %s %s" % (status, d.get("progress") or ""))
            last = status
        if status == "success" and d.get("download"):
            req = urllib.request.Request(d["download"], headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=300) as r, open(out_mp4, "wb") as f:
                f.write(r.read())
            print("[fliki] video indirildi")
            return "ready"
        if status in ("error", "canceled"):
            print("[fliki] uretim basarisiz:", json.dumps(d)[:300])
            return "failed"
        if time.time() - t0 >= max_wait:
            return "wait"
        time.sleep(20)

def fliki_count(state):
    usage = state.get("fliki_usage") or {}
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    if usage.get("month") != month:
        usage = {"month": month, "count": 0}
    usage["count"] = usage.get("count", 0) + 1
    state["fliki_usage"] = usage

def render(video, mp3, ass, out_mp4, dur, hook=None):
    """hook: hareketli kanca kareleri. Kanca + ilerleme cubugu altyaziyla ayni kodlamada eklenir."""
    total = dur + 0.3
    inputs = ["-i", video, "-i", mp3] + (["-framerate", "30", "-i", hook] if hook else [])
    chain, last = motion.overlay_filters("0:v", 2 if hook else None, total)
    chain.append("[%s]ass=%s[vo]" % (last, ass))
    subprocess.run([
        "ffmpeg", "-nostdin", "-y", "-loglevel", "error"] + inputs + [
        "-t", "%.2f" % total, "-filter_complex", ";".join(chain),
        "-map", "[vo]", "-map", "1:a",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-pix_fmt", "yuv420p", "-r", "30",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out_mp4], check=True, timeout=900)

# ---------------------------------------------------------------- yayin saati
# GitHub cron'u saatlerce gecikebildigi icin yayin saatini YouTube belirler.
# Saatler ABD Dogu saatine gore; yaz/kis saati gecisi otomatik izlenir.
PUBLISH_TZ = ZoneInfo(CFG["tz"])
PUBLISH_HOURS = CFG["hours"]        # en: NY 20:00 (kis TR 04:00), tr: Istanbul 20:00
MIN_LEAD = timedelta(minutes=20)    # YouTube'un videoyu islemesi icin pay
# Kuyruk: siradaki bos yayin saati bundan daha uzaktaysa bu calisma video uretmez.
# Workflow 3 saatte bir calisir. ~2 gunluk tampon: yapay zeka servisleri (Gemini kota/503)
# saatlerce cevap vermese bile yayin saatinden once 10+ yeniden deneme firsati olur.
# (12 Kasim'da 26 saatlik tamponla EN kanalinda bir yayin saati bos kalmisti.)
QUEUE_AHEAD = timedelta(hours=50)

def next_publish_slot(now, last_slot=None):
    """Simdiden yeterince ileride olan, daha once alinmamis ilk yayin saatini verir."""
    earliest = now + MIN_LEAD
    if last_slot and last_slot >= earliest:
        earliest = last_slot + timedelta(minutes=1)
    day = earliest.astimezone(PUBLISH_TZ).date()
    while True:
        for hour in PUBLISH_HOURS:
            slot = datetime(day.year, day.month, day.day, hour,
                            tzinfo=PUBLISH_TZ).astimezone(timezone.utc)
            if slot >= earliest:
                return slot
        day += timedelta(days=1)

def format_slot(slot):
    return slot.strftime("%Y-%m-%dT%H:%M:%SZ")

def parse_slot(text):
    if not text:
        return None
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)

# ---------------------------------------------------------------- youtube
def upload(video_path, title, description, tags, publish_at):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    creds = Credentials(
        None,
        refresh_token=os.environ["REFRESH_TOKEN"],
        client_id=os.environ["CLIENT_ID"],
        client_secret=os.environ["CLIENT_SECRET"],
        token_uri="https://oauth2.googleapis.com/token",
    )
    yt = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": title[:100],
            "description": description,
            "tags": [t.lstrip("#") for t in tags],
            "categoryId": "27",
            "defaultLanguage": CFG["lang"],
            "defaultAudioLanguage": CFG["lang"],
        },
        "status": {
            "privacyStatus": "private",   # publishAt yalnizca private videoda gecerli
            "publishAt": format_slot(publish_at),
            "selfDeclaredMadeForKids": False,
            # Fliki gorselleri antik yerleri gercekci gosterebiliyor: YouTube'un "yapay/degistirilmis
            # icerik" beyani acik (guvenli taraf; aciklamada da yapay zeka notu var)
            "containsSyntheticMedia": True,
        },
    }
    media = MediaFileUpload(video_path, mimetype="video/mp4", resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
    print("[youtube] yuklendi:", "https://youtube.com/shorts/" + resp["id"])
    return resp["id"]

# ---------------------------------------------------------------- ana akis
def summary(text):
    """GitHub'daki calisma ozetine okunur bir not yazar."""
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(text + "\n")

# Bekleyen Fliki siparisi teslim alinip yuklendikten sonra kuyruk hala bos kaliyorsa ayni
# calisma bir sonraki videoyu da baslatir. GitHub cron'u gunde ~3 kez calistigi ve Fliki
# videosu cogu zaman iki calismada tamamlandigi icin, aksi halde en kanalinin gunde 2 yayini
# yetismiyor ve tampon eriyordu (23 Kasim: en kuyrugu 0'a indi).
IKINCI_VIDEO = False

def _devam_et():
    global IKINCI_VIDEO
    if DRY_RUN or _budget_over():
        return False
    IKINCI_VIDEO = True
    print("[main] bekleyen video yuklendi, kuyruk icin ikinci video deneniyor")
    return True

def stop(reason):
    print("[main] VIDEO YUKLENMEDI:", reason)
    summary("### Video yuklenmedi\n" + reason)
    # ilk video yuklendiyse is kirmizi bitmesin: yoksa state commit adimi atlanir ve
    # yuklenen videonun yayin saati kaydi kaybolur.
    sys.exit(0 if IKINCI_VIDEO else 1)

class SureHatasi(Exception):
    """Ucretsiz yontemle uretilen ses/video Shorts sure sinirinin disinda kaldi."""

def build_free(scenes, mp4):
    """Ucretsiz yontem: edge-tts + Pexels/illustrasyon + ffmpeg."""
    mp3 = os.path.join(WORK, "voice.mp3")
    ass = os.path.join(WORK, "subs.ass")
    words, durations, dur = tts_scenes(scenes, VOICE, mp3)
    if MAX_SECONDS < dur <= MAX_SECONDS * FLIKI_MAX_SPEEDUP:
        # Sinirdan en fazla %10 uzun ses: ayni metni biraz daha hizli bir kez yeniden seslendir.
        # Altyazi zamanlari da yeni sesten gelir; sure siniri asagida yine denetlenir.
        global VOICE_RATE
        base = int(VOICE_RATE.rstrip("%"))
        fast = math.ceil(((100 + base) * dur / (MAX_SECONDS - 1.0)) - 100)
        print("[main] ses %.1f sn, hiz %s -> %+d%% ile yeniden seslendiriliyor" % (dur, VOICE_RATE, fast))
        old, VOICE_RATE = VOICE_RATE, "%+d%%" % fast
        try:
            words, durations, dur = tts_scenes(scenes, VOICE, mp3)
        finally:
            VOICE_RATE = old
    print("[main] ses: %s, %.1f sn, %d sahne" % (VOICE, dur, len(scenes)))
    print("[main] stil:", ILLUSTRATION_STYLE[:40])
    if not MIN_SECONDS <= dur <= MAX_SECONDS:
        raise SureHatasi("video suresi uygun degil: %.1f sn" % dur)
    return words, durations, dur, mp3, ass

LAST_HOOK = None   # produce_free'in hazirladigi hareketli kanca kareleri (publish kullanir)

def produce_free(story, mp4):
    global LAST_HOOK
    words, durations, dur, mp3, ass = build_free(story["scenes"], mp4)
    # Hareketli kanca hazirsa eski duz kanca yazisi altyaziya eklenmez (iki kez gorunmesin)
    LAST_HOOK = motion.hook_frames(story.get("hook_text", ""), HOOK_SECONDS, WORK)
    build_ass(words, ass, "" if LAST_HOOK else story.get("hook_text", ""))
    video, real = build_visuals(story["scenes"], durations)
    if real < math.ceil(len(story["scenes"]) * MIN_REAL_CLIP_RATIO):
        stop("yeterli gorsel bulunamadi: %d/%d" % (real, len(story["scenes"])))
    try:
        render(video, mp3, ass, mp4, dur, LAST_HOOK)
    except Exception as e:
        # hareket katmanlari sorun cikarirsa eski yol: duz kanca yazisi altyazida
        print("[hareket] katmanli kodlama basarisiz, eski yontemle devam:", e)
        if LAST_HOOK:
            build_ass(words, ass, story.get("hook_text", ""))
        LAST_HOOK = None
        render(video, mp3, ass, mp4, dur)
FLIKI_MAX_SPEEDUP = 1.10   # sinirdan biraz uzun Fliki videosu en fazla %10 hizlandirilip sigdirilir

def _fliki_fit(mp4, dur):
    """Sinirdan biraz uzun (or. 59 sn) Fliki videosunu goruntu+sesi birlikte hafifce hizlandirarak
    MAX_SECONDS altina indirir; boylece harcanan kredi bosa gitmez ve ucretsiz yeniden uretim gerekmez.
    Altyazilar videoya gomulu oldugu icin senkron bozulmaz. Basarisizsa False."""
    target = MAX_SECONDS - 0.5
    factor = dur / target
    if factor > FLIKI_MAX_SPEEDUP:
        return False
    tmp = mp4 + ".fit.mp4"
    try:
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-i", mp4,
            "-filter_complex", "[0:v]setpts=PTS/%.5f[v];[0:a]atempo=%.5f[a]" % (factor, factor),
            "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", tmp],
            check=True)
        new = media_duration(tmp)
    except Exception as e:
        print("[fliki] hizlandirma basarisiz:", e)
        return False
    if not MIN_SECONDS <= new <= MAX_SECONDS:
        print("[fliki] hizlandirma sonrasi sure yine uygun degil: %.1f sn" % new)
        return False
    os.replace(tmp, mp4)
    print("[fliki] %.1f sn -> %.1f sn (x%.3f hizlandirildi)" % (dur, new, factor))
    return True

def fliki_ok(mp4):
    dur = media_duration(mp4)
    print("[fliki] video suresi: %.1f sn" % dur)
    if MAX_SECONDS < dur and _fliki_fit(mp4, dur):
        return True
    if not MIN_SECONDS <= dur <= MAX_SECONDS:
        print("[fliki] sure uygun degil, kullanilmayacak")
        return False
    return True

def publish(story, mp4, engine, state, priority=None):
    scenes = story["scenes"]
    hashtags = story.get("hashtags") or []
    if "#shorts" not in [h.lower() for h in hashtags]:
        hashtags.insert(0, "#shorts")
    title = re.sub(r"\s+", " ", str(story["title"])).strip()[:90]
    if len(title) <= 92:
        title += " #shorts"
    src = story["source"]
    if CFG["lang"] == "tr":
        credit = ("Anlatım metni, seslendirme ve görseller yapay zekâ ile hazırlanmıştır." if engine == "fliki"
                  else "Anlatım metni ve bazı görseller yapay zekâ ile hazırlanmıştır. Görüntüler: Pexels.")
        desc_tpl = ("%s\n\n%s - mitoloji, efsaneler ve antik tarih.\n\nKaynak: %s (%s), CC BY-SA lisanslı.\n"
                    + credit + "\n\n%s")
    else:
        credit = ("Narration script, voice and visuals are AI-generated." if engine == "fliki"
                  else "Narration script and some illustrations are AI-generated. Footage: Pexels.")
        desc_tpl = ("%s\n\n%s - learn something real every day.\n\nSource: %s (%s), licensed under CC BY-SA.\n"
                    + credit + "\n\n%s")
    desc = desc_tpl % (" ".join(s["text"] for s in scenes), CHANNEL_NAME, src["article"], src["url"],
                       " ".join(hashtags))
    global LAST_HOOK
    if engine == "fliki":
        motion.finish(mp4, motion.hook_frames(story.get("hook_text", ""), HOOK_SECONDS, WORK))
    else:
        # ucretsiz yol: kanca ve ilerleme cubugu render() icinde eklendi, burada yalnizca ses
        motion.finish(mp4, video_done=True)
    LAST_HOOK = None
    print("[main] uretim yontemi:", engine, "| baslik:", title)
    print("[main] Metin:", " ".join(s["text"] for s in scenes))
    if DRY_RUN:
        print("[main] DENEME MODU, yuklenmedi.")
        summary("### Deneme videosu hazir (%s)\n**%s**\n\n%s" % (engine, title, " ".join(s["text"] for s in scenes)))
        return
    slot = next_publish_slot(datetime.now(timezone.utc), parse_slot(state.get("last_publish_at")))
    print("[main] yayin saati (UTC):", format_slot(slot))
    video_id = upload(mp4, title, desc, hashtags, slot)
    state["last_publish_at"] = format_slot(slot)
    summary("### Video yuklendi (%s)\n[%s](https://youtube.com/shorts/%s)\n\nKonu: %s | Kaynak: %s"
            % (engine, title, video_id, src["topic"], src["article"]))
    state["pending"] = None
    if priority:
        state["oncelikli"] = [t for t in state.get("oncelikli", []) if t != priority]
    state["used_topics"] = (state.get("used_topics", []) + [src["topic"]])[-60:]
    # uzun video secimi ve Fliki/ucretsiz karsilastirmasi icin
    state["uploads"] = (state.get("uploads", []) + [{
        "id": video_id, "topic": src["topic"], "article": src["article"],
        "url": src["url"], "publish_at": format_slot(slot), "engine": engine,
        "format": story.get("format"), "question": story.get("comment_question") or None,
        "category": story.get("category") or ("oncelikli" if priority else None)}])[-60:]
    save_state(state)
    print("[main] tamamlandi.")

def youtube_client():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials(None, refresh_token=os.environ["REFRESH_TOKEN"], client_id=os.environ["CLIENT_ID"],
                        client_secret=os.environ["CLIENT_SECRET"], token_uri="https://oauth2.googleapis.com/token")
    return build("youtube", "v3", credentials=creds)


def post_questions(state):
    """Yayina girmis (public) Short'lara kanal hesabindan bir soru yorumu birakir (etkilesim icin).
    Durum tutmaz: videoda kanalin kendi yorumu varsa atlar. Hata yayini asla durdurmaz."""
    if DRY_RUN or not os.environ.get("REFRESH_TOKEN"):
        return
    now = datetime.now(timezone.utc)
    todo = [u for u in state.get("uploads", []) if u.get("question") and parse_slot(u.get("publish_at"))
            and now - timedelta(days=3) <= parse_slot(u["publish_at"]) <= now]
    if not todo:
        return
    try:
        yt = youtube_client()
        me = yt.channels().list(part="id", mine=True).execute()["items"][0]["id"]
        st = {v["id"]: v["status"].get("privacyStatus") for v in yt.videos().list(
            part="status", id=",".join(u["id"] for u in todo)).execute().get("items", [])}
        for u in todo:
            if st.get(u["id"]) != "public":
                continue
            threads = yt.commentThreads().list(part="snippet", videoId=u["id"], maxResults=100,
                                               order="time").execute().get("items", [])
            if any(th["snippet"]["topLevelComment"]["snippet"].get("authorChannelId", {}).get("value") == me
                   for th in threads):
                continue
            yt.commentThreads().insert(part="snippet", body={"snippet": {"channelId": me, "videoId": u["id"],
                "topLevelComment": {"snippet": {"textOriginal": u["question"]}}}}).execute()
            print("[yorum] soru birakildi:", u["id"], "|", u["question"])
    except Exception as e:
        print("[yorum] soru yorumu birakilamadi:", str(e)[:300])


def main():
    state = load_state()
    mp4 = os.path.join(WORK, "final.mp4")
    post_questions(state)

    # Deneme: var olan bir Fliki dosyasini indirip kontrol et (kredi harcamaz)
    test_id = os.environ.get("FLIKI_FILE_ID", "").strip()
    if DRY_RUN and test_id:
        res = fliki_wait(test_id, mp4, FLIKI_INLINE_WAIT)
        if res != "ready":
            stop("Fliki dosyasi hazir degil: %s" % res)
        fliki_ok(mp4)
        summary("### Fliki dosyasi indirildi\n%s" % test_id)
        return

    # 1) Onceki calismadan bekleyen Fliki siparisi varsa once onu teslim al
    pend = state.get("fliki_pending")
    if pend and FLIKI_KEY:
        age = time.time() - pend.get("created", 0)
        res = fliki_wait(pend["file_id"], mp4, 60)
        if res == "ready" and fliki_ok(mp4):
            state["fliki_pending"] = None
            publish(pend["story"], mp4, "fliki", state, pend.get("priority"))
            if not _devam_et():
                return
        elif res == "wait" and age < FLIKI_MAX_AGE:
            print("[fliki] siparis hala hazirlaniyor (%d dk), sonraki calismada tekrar bakilacak" % (age // 60))
            summary("### Fliki siparisi bekleniyor\n%s" % pend["file_id"])
            return
        else:
            print("[fliki] siparis kullanilamadi (%s), ayni senaryo ucretsiz yontemle uretiliyor" % res)
            state["fliki_pending"] = None
            try:
                produce_free(pend["story"], mp4)
            except SureHatasi as e:
                # Senaryo iki yontemde de sure sinirina sigmadi. Kaydi silmezsek her calisma ayni
                # senaryoyu tekrar dener ve kanal kilitlenir; kaydi birakip yeni senaryo uretilir.
                print("[fliki] bekleyen senaryo kullanilamadi (%s), kayit silinip yeni senaryo uretiliyor" % e)
                summary("### Bekleyen senaryo atlandi\n%s" % e)
                save_state(state)
            else:
                publish(pend["story"], mp4, "ucretsiz", state, pend.get("priority"))
                if not _devam_et():
                    return

    if not DRY_RUN:
        now = datetime.now(timezone.utc)
        nxt = next_publish_slot(now, parse_slot(state.get("last_publish_at")))
        if nxt - now > QUEUE_AHEAD:
            print("[main] kuyruk dolu, siradaki bos yayin saati:", format_slot(nxt))
            summary("### Kuyruk dolu\nSiradaki bos yayin saati (UTC): %s" % format_slot(nxt))
            return
    used = [t.lower() for t in state.get("used_topics", [])]

    # Oncelikli konular: veriyle kanitlanmis konular (or. baska kanalda iyi gidenler) siradan once
    # ve "kullanildi" kontrolu olmadan yeniden uretilir. Basariyla yuklenince listeden duser.
    sources, priority = [], None
    for p in list(state.get("oncelikli", [])):
        try:
            src = wikipedia_context(p)
        except Exception as e:
            print("[oncelik] kaynak hatasi:", p, e)
            src = None
        if src:
            priority, sources = p, [src]
            print("[oncelik] kanitlanmis konu yeniden uretiliyor:", p)
            break
    if not sources:
        try:
            topics = propose_topics(state.get("used_topics", []))
        except Exception as e:
            stop("konu uretilemedi: %s" % e)
        print("[main] konu adaylari:", topics)
        sources = collect_sources(topics, used)
    if not sources:
        stop("kaynagi olan uygun konu bulunamadi")

    try:
        story = make_story(sources, pick_format(state))
    except Exception as e:
        stop("senaryo uretilemedi: %s" % e)
    if not story:
        if priority:
            # kanitlanmis konu bu sefer tutmadiysa kanali kilitlemesin: listeden cikar
            state["oncelikli"] = [t for t in state.get("oncelikli", []) if t != priority]
            save_state(state)
        stop("yapay zeka uygun konu bulamadi")

    # 2) Fliki: siparis ver, bir sure bekle; bitmezse siparisi kaydet, sonraki calisma teslim alir
    prof = fliki_profile(state)
    if prof:
        try:
            file_id = fliki_submit(story["scenes"], prof, story["title"])
            fliki_count(state)
            inline = _fliki_inline_wait()
            if inline < FLIKI_INLINE_WAIT:
                print("[fliki] calisma suresi az, en fazla %d sn beklenecek" % inline)
            res = fliki_wait(file_id, mp4, inline)
            if res == "ready" and fliki_ok(mp4):
                publish(story, mp4, "fliki", state, priority)
                return
            if res == "wait":
                if DRY_RUN:
                    print("[fliki] DENEME: video %d dk icinde bitmedi, dosya kimligi: %s" % (FLIKI_INLINE_WAIT // 60, file_id))
                    summary("### Fliki deneme siparisi\nDosya: %s (FLIKI_FILE_ID ile teslim alinabilir)" % file_id)
                    return
                lite = dict(story, source={k: v for k, v in story["source"].items() if k != "text"})
                state["fliki_pending"] = {"file_id": file_id, "story": lite, "priority": priority,
                                          "created": time.time()}
                save_state(state)
                print("[fliki] video hazirlaniyor, siparis kaydedildi:", file_id)
                summary("### Fliki siparisi verildi\n%s" % file_id)
                return
        except Exception as e:
            print("[fliki] HATA, ucretsiz yonteme geciliyor:", e)
            summary("### Fliki kullanilamadi\n%s" % e)

    if IKINCI_VIDEO:
        # Bu calisma zaten bir video yukledi; ucretsiz uretim 30 dk is sinirini asip
        # state commit'ini (ve ilk yuklemenin kaydini) riske atmasin. Sonraki calisma uretir.
        print("[main] ikinci video Fliki ile hazirlanamadi, sonraki calismaya birakildi")
        return
    try:
        produce_free(story, mp4)
    except SureHatasi as e:
        stop(str(e))
    publish(story, mp4, "ucretsiz", state, priority)

def queue_needs_video():
    state = load_state()
    if state.get("fliki_pending"):
        return True, datetime.now(timezone.utc)
    now = datetime.now(timezone.utc)
    nxt = next_publish_slot(now, parse_slot(state.get("last_publish_at")))
    return nxt - now <= QUEUE_AHEAD, nxt

if __name__ == "__main__":
    if "--check" in sys.argv:
        # Workflow on kontrolu: kuyruk doluysa agir kurulumlar hic yapilmaz
        need, nxt = queue_needs_video()
        print("[kontrol] %s | siradaki bos yayin saati: %s | uretim gerekli: %s"
              % (CHANNEL, format_slot(nxt), need))
        out = os.environ.get("GITHUB_OUTPUT")
        if out:
            with open(out, "a") as f:
                f.write("need=%s\n" % ("true" if need or DRY_RUN else "false"))
        sys.exit(0)
    try:
        main()
    except Exception as e:
        if not IKINCI_VIDEO:
            raise
        print("[main] ikinci video uretilemedi, ilk yukleme korunuyor:", e)
