# -*- coding: utf-8 -*-
"""
Haftalik uzun video: "uyumadan once dinle" formatinda sakin mitoloji/tarih anlatimi (Cihan Muslihan, tr).

Akis:
  1) Konu: son 14 gunde en cok izlenen Short'un konusu (kanitlanmis merak). Veri yoksa yapay zeka secer.
     TOPIC ortam degiskeni verilirse o kullanilir.
  2) Kaynak: Ingilizce Wikipedia maddesinin tam metni.
  3) Yapay zeka once bolum plani, sonra her bolumu sakin bir Turkce anlatimla yazar. Her bolum kaynaga
     ve dilbilgisine gore denetlenir.
  4) Paragraf paragraf seslendirilir (yavas tempo, aralarda sessizlik), altina cok hafif ortam sesi eklenir.
  5) Her paragrafa yatay, yavaslatilmis, hafif karartilmis bir Pexels videosu; bolum basliklari ekrana gelir.
  6) Kapak gorseli, bolum zaman damgali aciklama ile yuklenir ve Cumartesi 21:00 (Istanbul) yayina planlanir.
DRY_RUN=1 ise yuklenmez.
"""
import os
import sys
import json
import re
import math
import asyncio
import subprocess
import time
import urllib.request
import urllib.parse
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

os.environ.setdefault("CHANNEL", "tr")
import make_video as mv   # ortak yardimcilar (yapay zeka, Pexels, ffprobe, durum)

ROOT = mv.ROOT
WORK = os.path.join(ROOT, "out_long")
os.makedirs(WORK, exist_ok=True)
SHORT_STATE = os.path.join(ROOT, mv.CFG["state"])

EN_STYLE = ("Write like a warm, gifted native English storyteller reading aloud at bedtime: simple past tense "
            "for events, the past continuous to paint scenes, gentle sensory detail drawn from the source, a mix "
            "of short and long sentences, natural spoken connectors (And so, Meanwhile, Years later). Never sound "
            "like an encyclopedia, a lecture or a list of dates. Address the listener as 'you' only in the intro "
            "and outro.")

LONG = {
    "tr": {
        "state": "state_long.json", "tz": "Europe/Istanbul", "weekday": 5, "hour": 21,   # Cumartesi 21:00
        "voices": [mv.CFG["voice"]], "rate": "-12%", "lang": "tr", "language": "Turkish",
        "fliki_voice": "67b344ca0efba34e631ca4f2",   # Doga (Ultra), Short'larla ayni anlatici
        "channel_desc": "'Cihan Muslihan', which tells mythology, legends and ancient history in Turkish",
        "topic_brief": ("rich, story-driven myths, epics or legends from ancient history, suitable for a calm "
                        "20-minute bedtime retelling for a Turkish audience (Greek, Norse, Egyptian, Mesopotamian, "
                        "Turkic, Anatolian or Roman). Prefer long articles with a clear narrative arc (journeys, "
                        "quests, origins of gods, legendary kings)"),
        "title_example": "Odysseus'un Eve Dönüş Yolculuğu",
        "story_example": "'Bu gece ... hikâyesini dinliyoruz' (for example 'Odysseia' or 'Gılgamış Destanı')",
        "intro_label": "Giriş", "outro_label": "Kapanış",
        "title_suffix": " | Uyumadan Önce Dinle", "badge": "UYUMADAN ÖNCE DİNLE",
        "playlist_title": "Uyumadan Önce Dinle | Mitoloji ve Tarih Uyku Hikâyeleri",
        "playlist_desc": ("Mitoloji, efsane ve antik tarihten sakin anlatımlı uzun hikâyeler. Uyumadan önce "
                          "açın, arka arkaya dinleyin. Her hafta yeni bölüm."),
    },
    "en": {
        "state": "state_long_en.json", "tz": "America/New_York", "weekday": 6, "hour": 20,  # Pazar 20:00 NY
        "voices": ["en-US-ChristopherNeural", "en-US-GuyNeural"], "rate": "-10%", "lang": "en",
        "fliki_voice": "64c3dc6bb09657c53fe4789d",   # Gregory (Ultra), Short'larla ayni anlatici
        "language": "English",
        "channel_desc": ("'Odd Origins', which tells the surprising true stories behind everyday things, "
                         "ancient wonders and lost civilizations in English"),
        "topic_brief": ("rich, story-driven histories of origins: how an everyday thing, food, custom, invention, "
                        "city, wonder or lost civilization came to be (for example History of tea, Silk Road, "
                        "Library of Alexandria, History of paper, Bronze Age collapse, Voynich manuscript), "
                        "suitable for a calm 20-minute bedtime telling for a global English audience. Prefer long "
                        "articles with a clear narrative arc across time"),
        "title_example": "The Long Journey of Tea Across the World",
        "story_example": "'Tonight we follow the story of ...' (for example 'tea' or 'the Silk Road')",
        "intro_label": "Introduction", "outro_label": "Goodnight",
        "title_suffix": " | Calm History for Sleep", "badge": "HISTORY FOR SLEEP",
        "playlist_title": "Calm History for Sleep | Odd Origins Bedtime Stories",
        "playlist_desc": ("Slow, calm retellings of the surprising true stories behind ancient wonders, lost "
                          "civilizations and everyday things. Press play, close your eyes. New story every week."),
    },
}[mv.CHANNEL]
STATE_FILE = os.path.join(ROOT, LONG["state"])
TZ = ZoneInfo(LONG["tz"])
PUBLISH_WEEKDAY = LONG["weekday"]
PUBLISH_HOUR = LONG["hour"]
VOICE = LONG["voices"][0]
VOICE_RATE = LONG["rate"]
# Fliki seslendirmesi: uyku formati icin yavas tempo (Cihan'a 9 Kasim'da 0,85 ve 1,0 ornekleri gonderildi; 0,85 secildi).
# Yalnizca ses ucu kullanilir (generate/text-to-speech, istek basina en fazla 3000 karakter, ~0,5 kredi/dk).
FLIKI_KEY = (os.environ.get("FLIKI_API_KEY") or "").strip()
FLIKI_RATE = 0.85
FLIKI_MAX_CHARS = 2800
FPS = 24
W, H = 1920, 1080
CHAPTERS = (10, 12)
CHAPTER_WORDS = "260 to 330"
MIN_CHAPTER_WORDS = 210
MIN_MINUTES = 18
PARA_PAUSE = 0.9
CHAPTER_PAUSE = 2.6
DRY_RUN = mv.DRY_RUN
FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


TR_STYLE = ("Address the listener politely and consistently as 'siz' (never 'sen'). Write mythological and "
            "historical names the way they are commonly written in Turkish mythology books (for example "
            "Kalypso, Polyphemos, Telemakhos, Penelope, Kikonlar, Lotosyiyenler, Phaiaklar, Athena, Poseidon), "
            "never in English spelling. " + mv.TR_NARRATION)
STYLE = TR_STYLE if LONG["lang"] == "tr" else EN_STYLE


def log(*a):
    print("[uzun]", *a, flush=True)


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------- zamanlama
def next_slot(now):
    """Simdiden en az 90 dk sonraki ilk Cumartesi 21:00 (Istanbul)."""
    earliest = (now + timedelta(minutes=90)).astimezone(TZ)
    day = earliest.date()
    while True:
        if day.weekday() == PUBLISH_WEEKDAY:
            slot = datetime(day.year, day.month, day.day, PUBLISH_HOUR, tzinfo=TZ)
            if slot >= earliest:
                return slot.astimezone(timezone.utc)
        day += timedelta(days=1)


def week_key(slot):
    y, w, _ = slot.astimezone(TZ).isocalendar()
    return "%d-W%02d" % (y, w)


# ---------------------------------------------------------------- youtube
def youtube():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials(None, refresh_token=os.environ["REFRESH_TOKEN"],
                        client_id=os.environ["CLIENT_ID"], client_secret=os.environ["CLIENT_SECRET"],
                        token_uri="https://oauth2.googleapis.com/token")
    return build("youtube", "v3", credentials=creds)


def best_recent_short(done_articles):
    """Son 14 gunde yuklenen Shorts icinde en cok izlenenin konusu."""
    uploads = load_json(SHORT_STATE, {}).get("uploads", [])
    cutoff = datetime.now(timezone.utc) - timedelta(days=14)
    recent = [u for u in uploads if mv.parse_slot(u.get("publish_at")) and
              cutoff <= mv.parse_slot(u["publish_at"]) <= datetime.now(timezone.utc) and
              u.get("article") not in done_articles]
    if not recent:
        return None
    try:
        yt = youtube()
        stats = {}
        for i in range(0, len(recent), 50):
            ids = ",".join(u["id"] for u in recent[i:i + 50])
            for v in yt.videos().list(part="statistics", id=ids).execute().get("items", []):
                stats[v["id"]] = int(v["statistics"].get("viewCount", 0))
    except Exception as e:
        log("istatistik alinamadi:", e)
        return None
    recent.sort(key=lambda u: stats.get(u["id"], 0), reverse=True)
    top = recent[0]
    log("en iyi Short: %s (%s izlenme)" % (top["article"], stats.get(top["id"], 0)))
    return top["article"] if stats.get(top["id"], 0) > 0 else None


def propose_topic(done_articles):
    data = mv.parse_json_block(mv.ask_ai(
        "Suggest 8 English Wikipedia article titles that are " + LONG["topic_brief"] + ".\n"
        "Do not suggest any of these: " + json.dumps(done_articles[-40:]) + "\n"
        'Return ONLY JSON: {"topics": ["Exact article title", "..."]}'))
    return [str(t).strip() for t in data.get("topics", []) if str(t).strip()]


def wikipedia_full(title):
    params = urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search", "gsrsearch": title,
        "gsrlimit": 1, "prop": "extracts|info", "inprop": "url", "explaintext": 1,
    })
    req = urllib.request.Request("https://en.wikipedia.org/w/api.php?" + params, headers={"User-Agent": mv.UA})
    data = json.loads(urllib.request.urlopen(req, timeout=30).read())
    pages = list((data.get("query") or {}).get("pages", {}).values())
    if not pages:
        return None
    text = pages[0].get("extract", "")
    # kaynakca ve benzeri bolumleri at
    text = re.split(r"\n==+ *(See also|References|Notes|Further reading|External links|Bibliography|Sources|Citations)\b", text)[0]
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) < 4000:
        return None
    return {"article": pages[0]["title"], "url": pages[0].get("fullurl", ""), "text": cut_at_sentence(text, 18000)}


def cut_at_sentence(text, limit):
    # Kaynagi kelime ortasinda kesme: denetci yarim kalan son cumleyi her seferinde sorun sayiyor
    # ve intro/outro asla onaylanmiyordu. Sinirdan onceki son paragraf/cumle sonunda kes.
    if len(text) <= limit:
        return text
    head = text[:limit]
    cut = head.rfind("\n\n")
    if cut < limit * 0.8:
        cut = max(head.rfind(m) for m in (". ", "! ", "? ", ".\n"))
        cut = cut + 1 if cut >= 0 else -1
    if cut < limit * 0.5:
        return head
    return head[:cut].rstrip()


# ---------------------------------------------------------------- senaryo
def SOURCE_BLOCK(src):
    # Kaynak metni acik sinirlarla ver: sinir yokken denetci, kaynagin son basligini (ornek "Tablet nine")
    # bolum metninin basligi saniyor ve dogru bolumleri "yanlis tablet" diye reddediyordu.
    return ("SOURCE TEXT (" + src["article"] + ", may be cut short):\n<<<SOURCE START>>>\n"
            + src["text"] + "\n<<<SOURCE END>>>")


def make_outline(src):
    prompt = (
        "You are planning a calm, long-form bedtime retelling for the YouTube channel "
        + LONG["channel_desc"] + ". "
        "Listeners often fall asleep to these videos, so the story must flow gently in order.\n\n"
        + SOURCE_BLOCK(src) + "\n\n"
        "Plan %d to %d chapters that retell the story chronologically, using ONLY facts from the source. "
        "The source may be cut short: plan only events that actually appear in it and end the story "
        "where the source text ends, even if you know how it continues elsewhere. "
        "Skip scholarly debates and modern reception unless they are part of the story.\n"
        "Write all text in natural, flawless %s. %s\n"
        "- 'title': a calm, inviting YouTube title naming the story, max 70 characters, no emojis, "
        "no clickbait, in the style '%s'\n"
        "- 'intro': 2 or 3 soft sentences welcoming the listener and saying what tonight's story is\n"
        "- 'outro': 2 or 3 soft sentences closing the story and wishing a peaceful night\n"
        "- 'story_tr': the name of the story or subject, as it would appear in a sentence "
        "such as %s\n"
        "- for each chapter: 'heading' (2 to 5 words) and 'plan' (which source events it covers, detailed "
        "enough for about 300 words of narration; give every chapter a substantial share of the source events)\n"
        'Return ONLY JSON: {"title": "...", "story_tr": "...", "intro": "...", "outro": "...", '
        '"chapters": [{"heading": "...", "plan": "..."}]}' % (CHAPTERS[0], CHAPTERS[1], LONG["language"], STYLE, LONG["title_example"], LONG["story_example"]))
    # Yedek modeller zaman zaman bozuk yapi donduruyor (bolumler sozluk yerine ic ice liste):
    # bu durumda cokmek yerine plani yeniden iste.
    for attempt in range(3):
        data = mv.parse_json_block(mv.ask_ai(prompt, max_tokens=4000))
        if not isinstance(data, dict):
            data = {}
        chapters = [c for c in data.get("chapters") or [] if isinstance(c, dict) and c.get("heading") and c.get("plan")]
        if len(chapters) >= 4 and data.get("title"):
            data["chapters"] = chapters[:CHAPTERS[1]]
            return data
        log("bolum plani eksik/bozuk, yeniden isteniyor (deneme %d)" % (attempt + 1))
    raise RuntimeError("bolum plani eksik")


def chapter_prompt(src, outline, i, problems=None, previous=None):
    ch = outline["chapters"][i]
    others = "\n".join("%d. %s: %s" % (k + 1, c["heading"], c["plan"]) for k, c in enumerate(outline["chapters"]))
    p = ("You write chapter %d of a calm %s bedtime retelling of '%s' for the YouTube channel "
         "%s.\n\n%s\n\nFULL PLAN:\n%s\n\n"
         "Write ONLY chapter %d: '%s' covering: %s\n\n"
         "RULES:\n"
         "- %s words of narration in natural, grammatically flawless %s, as a warm native storyteller "
         "would speak it aloud. Calm, flowing sentences; gentle pacing; no exclamation marks. %s\n"
         "- Reach the word count by retelling the source events of this chapter in rich, unhurried detail "
         "(settings, what characters do and feel as the source describes), never by padding or repetition.\n"
         "- State only facts supported by the SOURCE TEXT. No invented names, dates, numbers or quotes. "
         "Where the source mentions different versions of a myth, you may say so softly.\n"
         "- Do not describe violence graphically; keep it soft and storybook-like.\n"
         "- Do not repeat what other chapters cover. Do not greet the listener or summarize the plan.\n"
         "- Split into 4 to 6 paragraphs. For each paragraph also give 'visual': a calm landscape stock "
         "video search phrase of 2 to 4 concrete English words that fits its mood and setting, such as "
         "'ancient ruins sunset', 'calm sea night', 'starry sky timelapse', 'candle flame dark', "
         "'misty mountains forest'. Only nature, sky, sea, landscapes, ancient ruins, fire or candles: "
         "no people, no animals in close-up, no modern objects, sports equipment or buildings. Vary them.\n"
         'Return ONLY JSON: {"paragraphs": [{"text": "...", "visual": "..."}]}'
         % (i + 1, LONG["language"], src["article"], LONG["channel_desc"], SOURCE_BLOCK(src), others, i + 1,
            ch["heading"], ch["plan"], CHAPTER_WORDS, LONG["language"], STYLE))
    if previous:
        p += ("\n\nYour previous draft was:\n" + json.dumps(previous, ensure_ascii=False)
              + "\n\nFix these problems and return the full JSON again:\n- " + "\n- ".join(problems))
    return p


def review_chapter(src, heading, text):
    if LONG["lang"] != "tr":
        return review_chapter_en(src, heading, text)
    verdict = mv.parse_json_block(mv.ask_ai(
        "You are a strict fact checker and Turkish editor for a calm mythology retelling.\n\n"
        + SOURCE_BLOCK(src) + "\n\nTEXT TO CHECK (section '" + heading + "' of our retelling; it is NOT part of "
        "any source section, ignore the source's own headings when judging where it belongs):\n"
        "<<<TEXT START>>>\n" + text + "\n<<<TEXT END>>>\n\n"
        "Reject only for serious problems: (1) a concrete claim the source contradicts or does not "
        "support (names, events, relationships, numbers); (2) grammar mistakes, misspelled or non-existent "
        "Turkish words, or unnatural Turkish that a native listener would notice; (3) graphic violence; "
        "(4) names written in English spelling instead of their common Turkish form, or addressing the "
        "listener as 'sen' instead of 'siz'.\n"
        "(5) encyclopedic or textbook tone instead of a warm oral storyteller's voice.\n"
        "Fair paraphrase and gentle storytelling language are acceptable.\n"
        'Return ONLY JSON: {"approved": true or false, "problems": ["specific fix with corrected wording", "..."]}'))
    if verdict.get("approved"):
        return []
    return [str(x) for x in verdict.get("problems", [])] or ["Improve accuracy and Turkish phrasing."]


def review_chapter_en(src, heading, text):
    verdict = mv.parse_json_block(mv.ask_ai(
        "You are a strict fact checker and English editor for a calm bedtime history retelling.\n\n"
        + SOURCE_BLOCK(src) + "\n\nTEXT TO CHECK (section '" + heading + "' of our retelling; it is NOT part of "
        "any source section, ignore the source's own headings when judging where it belongs):\n"
        "<<<TEXT START>>>\n" + text + "\n<<<TEXT END>>>\n\n"
        "Reject only for serious problems: (1) a concrete claim the source contradicts or does not support "
        "(names, events, dates, numbers); (2) grammar mistakes or awkward English a native listener would "
        "notice; (3) graphic violence; (4) a dry encyclopedic or lecture tone instead of a warm storyteller's voice.\n"
        "Fair paraphrase and gentle storytelling language are acceptable.\n"
        'Return ONLY JSON: {"approved": true or false, "problems": ["specific fix with corrected wording", "..."]}'))
    if verdict.get("approved"):
        return []
    return [str(x) for x in verdict.get("problems", [])] or ["Improve accuracy and phrasing."]


def style_problems(text, allowed=1):
    return mv.tr_style_problems(text, allowed) if LONG["lang"] == "tr" else []


def write_chapter(src, outline, i):
    heading = outline["chapters"][i]["heading"]
    draft, problems, expansions = None, None, 0
    for attempt in range(mv.MAX_REVISIONS + 3):
        data = mv.parse_json_block(mv.ask_ai(chapter_prompt(src, outline, i, problems, draft), max_tokens=6000))
        paras = [{"text": re.sub(r"\s+", " ", str(p.get("text", ""))).strip(),
                  "visual": str(p.get("visual", "")).strip() or "ancient ruins sunset"}
                 for p in data.get("paragraphs", []) if str(p.get("text", "")).strip()]
        if len(paras) < 2:
            problems, draft = ["Return 4 to 6 non-empty paragraphs."], data
            continue
        n_words = sum(len(p["text"].split()) for p in paras)
        if n_words < MIN_CHAPTER_WORDS and expansions < 2:
            expansions += 1
            log("bolum %d cok kisa (%d kelime), genisletiliyor" % (i + 1, n_words))
            problems, draft = ["Too short: %d words. Expand to %s words by retelling this chapter's source "
                               "events in fuller, calmer detail." % (n_words, CHAPTER_WORDS)], {"paragraphs": paras}
            continue
        body = "\n\n".join(p["text"] for p in paras)
        problems = style_problems(body) or review_chapter(src, heading, body)
        log("bolum %d '%s': %d paragraf, %d kelime, sorun: %s" % (
            i + 1, heading, len(paras), sum(len(p["text"].split()) for p in paras), problems or "yok"))
        if not problems:
            return paras
        draft = {"paragraphs": paras}
    raise RuntimeError("bolum %d denetimi gecemedi: %s" % (i + 1, problems))


# ---------------------------------------------------------------- ses
def _fliki_tts_part(text, path, voice_id):
    import urllib.error
    body = {"content": text, "voiceId": voice_id, "playbackRate": FLIKI_RATE, "format": "mp3", "sampleRate": 48000}
    req = urllib.request.Request("https://api.fliki.ai/v1/generate/text-to-speech", data=json.dumps(body).encode(),
                                 method="POST", headers={"Authorization": "Bearer " + FLIKI_KEY,
                                                         "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            res = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError("Fliki HTTP %s %s" % (e.code, e.read()[:200]))
    url = (res.get("data", res) or {}).get("audio")
    if not url:
        raise RuntimeError("Fliki ses dondurmedi: %s" % json.dumps(res)[:200])
    dreq = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(dreq, timeout=180) as r, open(path, "wb") as f:
        f.write(r.read())


def _fliki_parts(text):
    """Metni cumle sinirlarindan FLIKI_MAX_CHARS'i asmayan parcalara boler."""
    if len(text) <= FLIKI_MAX_CHARS:
        return [text]
    parts, cur = [], ""
    for sent in re.split(r"(?<=[.!?…])\s+", text):
        if cur and len(cur) + 1 + len(sent) > FLIKI_MAX_CHARS:
            parts.append(cur)
            cur = sent
        else:
            cur = (cur + " " + sent).strip()
    if cur:
        parts.append(cur)
    return parts


def _fliki_tts(text, path, voice_id):
    parts = _fliki_parts(text)
    if len(parts) == 1:
        return _fliki_tts_part(text, path, voice_id)
    files = []
    for k, part in enumerate(parts):
        fp = path + ".p%02d.mp3" % k
        _fliki_tts_part(part, fp, voice_id)
        files.append(fp)
    lst = path + ".txt"
    mv.concat_list(files, lst)
    subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                           "-c:a", "libmp3lame", "-q:a", "2", path])


async def _tts_once(text, path, voice):
    if voice.startswith("fliki:"):
        await asyncio.to_thread(_fliki_tts, text, path, voice.split(":", 1)[1])
    else:
        import edge_tts
        await edge_tts.Communicate(text, voice, rate=VOICE_RATE).save(path)
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        raise RuntimeError("bos ses")


def pick_voice():
    """Videonun tamami tek sesle okunur: once Short'lardaki Fliki anlaticisi, olmazsa ucretsiz ses.
    Calisan ilk sesi kisa bir denemeyle sec."""
    import time
    test = os.path.join(WORK, "voice_test.mp3")
    adaylar = (["fliki:" + LONG["fliki_voice"]] if FLIKI_KEY and LONG.get("fliki_voice") else []) + LONG["voices"]
    for voice in adaylar:
        for attempt in range(3 if not voice.startswith("fliki:") else 2):
            try:
                asyncio.run(_tts_once("Hello." if LONG["lang"] == "en" else "Merhaba.", test, voice))
                log("ses:", voice)
                return voice
            except Exception as e:
                log("ses denemesi basarisiz:", voice, e)
                time.sleep(5 * (attempt + 1))
    raise RuntimeError("hicbir ses calismadi")


async def _tts(text, path):
    """Secilen sesle okur; gecici hatalarda bekleyip ayni sesle tekrar dener (ses asla karismaz)."""
    last = None
    for attempt in range(6):
        try:
            await _tts_once(text, path, VOICE)
            return
        except Exception as e:
            last = e
            log("tts tekrar (%d): %s" % (attempt + 1, e))
            await asyncio.sleep(5 * (attempt + 1))
    raise RuntimeError("tts basarisiz: %s" % last)


def silence(path, seconds):
    subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                           "anullsrc=r=24000:cl=mono", "-t", "%.3f" % seconds, "-c:a", "pcm_s16le", path])


def build_audio(segments, out_path):
    """segments: [{'text', 'pause'}]. Her segment = konusma + sessizlik. Donus: segment sureleri."""
    wavs, durs = [], []
    for k, seg in enumerate(segments):
        mp3 = os.path.join(WORK, "v_%03d.mp3" % k)
        wav = os.path.join(WORK, "v_%03d.wav" % k)
        asyncio.run(_tts(seg["text"], mp3))
        subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-i", mp3, "-af",
                               "apad=pad_dur=%.3f" % seg["pause"], "-ar", "24000", "-ac", "1",
                               "-c:a", "pcm_s16le", wav])
        wavs.append(wav)
        durs.append(mv.media_duration(wav))
    lst = os.path.join(WORK, "voice.txt")
    mv.concat_list(wavs, lst)
    voice = os.path.join(WORK, "voice.wav")
    subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                           "-c:a", "pcm_s16le", voice])
    total = sum(durs)
    norm = os.path.join(WORK, "voice_norm.wav")
    subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-i", voice, "-af",
                           "loudnorm=I=-18:TP=-2:LRA=9", "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", norm])
    # cok hafif, alcak frekansli ortam sesi (yagmur/ruzgar hissi), baslangic ve bitiste yumusak gecis
    subprocess.check_call([
        "ffmpeg", "-y", "-loglevel", "error", "-i", norm,
        "-f", "lavfi", "-i", "anoisesrc=color=brown:amplitude=0.5:sample_rate=24000",
        "-filter_complex",
        "[1:a]lowpass=f=420,volume=0.035,afade=t=in:d=4,afade=t=out:st=%.2f:d=6[bg];"
        "[0:a][bg]amix=inputs=2:duration=first:normalize=0[m]" % max(total - 6, 0),
        "-map", "[m]", "-t", "%.3f" % total, "-c:a", "aac", "-b:a", "160k", "-ar", "48000", out_path])
    return durs


# ---------------------------------------------------------------- goruntu
def pexels_landscape(query, out_path, used_ids):
    key = (os.environ.get("PEXELS_API_KEY") or "").strip()
    if not key:
        return False
    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
    url = ("https://api.pexels.com/videos/search?query=" + urllib.parse.quote(query)
           + "&orientation=landscape&size=medium&per_page=15")
    try:
        req = urllib.request.Request(url, headers={"Authorization": key, "User-Agent": ua})
        vids = json.loads(urllib.request.urlopen(req, timeout=30).read()).get("videos", [])
    except Exception as e:
        log("pexels arama hatasi:", query, e)
        return False
    for v in [v for v in vids if v.get("id") not in used_ids][:6]:
        files = [f for f in v.get("video_files", [])
                 if (f.get("width") or 0) >= 1280 and (f.get("width") or 0) > (f.get("height") or 0)]
        if not files:
            continue
        fhd = sorted([f for f in files if f["width"] >= 1920], key=lambda f: f["width"])
        best = fhd[0] if fhd else max(files, key=lambda f: f["width"])
        try:
            dreq = urllib.request.Request(best["link"], headers={"User-Agent": ua})
            with urllib.request.urlopen(dreq, timeout=180) as r, open(out_path, "wb") as f:
                f.write(r.read())
            mv.media_duration(out_path)
            used_ids.add(v.get("id"))
            return True
        except Exception as e:
            log("pexels indirme hatasi:", e)
    return False


CALM_FALLBACKS = ["starry sky timelapse", "calm sea night", "misty mountains", "ancient ruins sunset",
                  "candle flame dark", "clouds timelapse sunset", "forest fog morning", "desert dunes night"]


def ass_ts(t):
    cs = int(round(t * 100))
    return "%d:%02d:%02d.%02d" % (cs // 360000, cs % 360000 // 6000, cs % 6000 // 100, cs % 100)


def heading_ass(path, text, seconds):
    text = mv.upper_text(re.sub(r"[{}\\]", "", text))
    with open(path, "w", encoding="utf-8") as f:
        f.write("[Script Info]\nScriptType: v4.00+\nPlayResX: %d\nPlayResY: %d\nScaledBorderAndShadow: yes\n\n"
                "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, "
                "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV\n"
                "Style: H,DejaVu Serif,74,&H00E6F3FB,&H00000000,&H64000000,-1,1,3,2,5,120,120,0\n\n"
                "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
                "Dialogue: 0,%s,%s,H,,0,0,0,,{\\fad(900,900)}%s\n"
                % (W, H, ass_ts(0.6), ass_ts(min(seconds - 0.2, 6.5)), text))


def render_segment(src_clip, frames, out_path, heading=None, fade_in=True):
    """Klibi yavaslatir, karartir, dongu ile doldurur; istenirse bolum basligini yakar."""
    dur = frames / float(FPS)
    vf = ("setpts=1.6*PTS,scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,"
          "eq=brightness=-0.05:saturation=0.85,fps=%d" % (W, H, W, H, FPS))
    if fade_in:
        vf += ",fade=t=in:st=0:d=0.8"
    vf += ",fade=t=out:st=%.3f:d=0.8" % max(dur - 0.8, 0)
    if heading:
        ass = out_path + ".ass"
        heading_ass(ass, heading, dur)
        vf += ",ass=" + ass
    if src_clip:
        inp = ["-stream_loop", "-1", "-i", src_clip]
    else:
        inp = ["-f", "lavfi", "-i", "color=c=0x0b1220:s=%dx%d:r=%d" % (W, H, FPS)]
    subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error"] + inp + [
        "-vf", vf, "-frames:v", str(frames), "-an", "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "23", "-pix_fmt", "yuv420p", "-r", str(FPS), out_path])


def build_video(segments, durs, out_path):
    used, clips, last = set(), [], None
    for k, seg in enumerate(segments):
        clip = os.path.join(WORK, "c_%03d.mp4" % k)
        ok = pexels_landscape(seg["visual"], clip, used) or \
            pexels_landscape(CALM_FALLBACKS[k % len(CALM_FALLBACKS)], clip, used)
        if ok:
            last = clip
        clips.append(clip if ok else last)
        log("gorsel %d/%d: %s -> %s" % (k + 1, len(segments), seg["visual"], "var" if ok else "yok"))
    parts, cum = [], 0.0
    for k, (seg, d) in enumerate(zip(segments, durs)):
        start_f, end_f = int(round(cum * FPS)), int(round((cum + d) * FPS))
        cum += d
        part = os.path.join(WORK, "p_%03d.mp4" % k)
        render_segment(clips[k], end_f - start_f, part, seg.get("heading"))
        parts.append(part)
    lst = os.path.join(WORK, "parts.txt")
    mv.concat_list(parts, lst)
    subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                           "-c", "copy", out_path])
    return clips


def make_thumbnail(clip, title, out_path):
    from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance
    frame = os.path.join(WORK, "thumb_src.jpg")
    try:
        subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-ss", "3", "-i", clip,
                               "-frames:v", "1", "-vf", "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720", frame])
        img = Image.open(frame).convert("RGB")
    except Exception:
        img = Image.new("RGB", (1280, 720), (11, 18, 32))
    img = ImageEnhance.Brightness(img).enhance(0.55).filter(ImageFilter.GaussianBlur(1.2))
    shade = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(shade).rectangle([0, 360, 1280, 720], fill=(5, 8, 16, 150))
    img = Image.alpha_composite(img.convert("RGBA"), shade).convert("RGB")
    d = ImageDraw.Draw(img)
    font_path = next((p for p in FONT_CANDIDATES if os.path.exists(p)), None)

    def font(size):
        return ImageFont.truetype(font_path, size) if font_path else ImageFont.load_default()

    words, lines, cur = title.split(), [], ""
    f = font(78)
    for w in words:
        test = (cur + " " + w).strip()
        if d.textlength(test, font=f) > 1120 and cur:
            lines.append(cur)
            cur = w
        else:
            cur = test
    lines.append(cur)
    lines = lines[:3]
    y = 690 - len(lines) * 92 - 20
    for ln in lines:
        d.text((80, y), ln, font=f, fill=(251, 243, 226), stroke_width=3, stroke_fill=(0, 0, 0))
        y += 92
    tag = font(38)
    d.rounded_rectangle([80, 60, 80 + d.textlength(LONG["badge"], font=tag) + 48, 124],
                        radius=14, fill=(242, 181, 68))
    d.text((104, 70), LONG["badge"], font=tag, fill=(20, 20, 28))
    img.save(out_path, quality=92)


def chapters_text(segments, durs):
    lines, cum = [], 0.0
    for seg, d in zip(segments, durs):
        if seg.get("chapter_title"):
            t = int(cum)
            stamp = "%d:%02d:%02d" % (t // 3600, t % 3600 // 60, t % 60) if t >= 3600 else "%d:%02d" % (t // 60, t % 60)
            lines.append("%s %s" % (stamp, seg["chapter_title"]))
        cum += d
    return "\n".join(lines)


def long_uploads_status():
    ch = youtube().channels().list(part="status", mine=True).execute()["items"][0]
    return ch.get("status", {}).get("longUploadsStatus")


def upload_long(path, thumb, title, desc, tags, slot):
    from googleapiclient.http import MediaFileUpload
    yt = youtube()
    body = {"snippet": {"title": title[:100], "description": desc[:4900], "tags": tags,
                        "categoryId": "27", "defaultLanguage": LONG["lang"], "defaultAudioLanguage": LONG["lang"]},
            "status": {"privacyStatus": "private", "publishAt": mv.format_slot(slot),
                       "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}}
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(path, mimetype="video/mp4", resumable=True,
                                                        chunksize=16 * 1024 * 1024))
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            log("yukleniyor: %%%d" % int(status.progress() * 100))
    vid = resp["id"]
    items = yt.videos().list(part="status", id=vid).execute().get("items", [])
    st = items[0]["status"] if items else {}
    if not items or st.get("uploadStatus") in ("rejected", "failed", "deleted"):
        mv.stop("YouTube yuklenen uzun videoyu kabul etmedi (%s): durum=%s red=%s hata=%s" % (
            vid, st.get("uploadStatus"), st.get("rejectionReason"), st.get("failureReason")))
    try:
        yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(thumb, mimetype="image/jpeg")).execute()
        log("kapak gorseli yuklendi")
    except Exception as e:
        log("kapak gorseli yuklenemedi (kanal dogrulamasi gerekebilir):", str(e)[:200])
    return vid


def sleep_playlist(yt):
    """Kanalin uyku hikayeleri listesi: basliga gore bulunur, yoksa herkese acik olarak olusturulur."""
    req = yt.playlists().list(part="snippet", mine=True, maxResults=50)
    while req is not None:
        resp = req.execute()
        for p in resp.get("items", []):
            if p["snippet"]["title"] == LONG["playlist_title"]:
                return p["id"], False
        req = yt.playlists().list_next(req, resp)
    body = {"snippet": {"title": LONG["playlist_title"], "description": LONG["playlist_desc"],
                        "defaultLanguage": LONG["lang"]},
            "status": {"privacyStatus": "public"}}
    pid = yt.playlists().insert(part="snippet,status", body=body).execute()["id"]
    log("oynatma listesi olusturuldu:", pid)
    return pid, True


def add_to_sleep_playlist(video_ids):
    """Uzun videolari listeye ekler (zaten olanlari atlar). Hata yayini durdurmaz."""
    try:
        yt = youtube()
        pid, new = sleep_playlist(yt)
        # yeni olusturulan liste API'de birkac saniye "bulunamadi" doner; bos oldugu zaten belli
        have, req = set(), (None if new else yt.playlistItems().list(part="contentDetails", playlistId=pid, maxResults=50))
        if new:
            time.sleep(10)
        while req is not None:
            resp = req.execute()
            have |= {i["contentDetails"]["videoId"] for i in resp.get("items", [])}
            req = yt.playlistItems().list_next(req, resp)
        for vid in video_ids:
            if vid in have:
                continue
            # en yeni hikaye listenin basinda: izleyici listeyi acinca son bolumden baslasin
            yt.playlistItems().insert(part="snippet", body={"snippet": {
                "playlistId": pid, "position": 0,
                "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute()
            log("listeye eklendi:", vid)
        return pid
    except Exception as e:
        log("oynatma listesi guncellenemedi:", str(e)[:300])
        return None


# ---------------------------------------------------------------- ana akis
def main():
    state = load_json(STATE_FILE, {"done": [], "uploads": []})
    now = datetime.now(timezone.utc)
    slot = next_slot(now)
    key = week_key(slot)
    if "--playlist" in sys.argv:
        # tek seferlik/elle: state'teki tum uzun videolari (eskiden yeniye) listeye ekle
        ids = [u["id"] for u in state.get("uploads", []) if u.get("id")]
        pid = add_to_sleep_playlist(ids)
        if not pid:
            sys.exit(1)
        mv.summary("### Uyku listesi\nhttps://www.youtube.com/playlist?list=%s (%d video)" % (pid, len(ids)))
        return
    if "--check" in sys.argv:
        need = DRY_RUN or key not in [u.get("week") for u in state.get("uploads", [])]
        log("hafta %s, yayin %s, uretim gerekli: %s" % (key, mv.format_slot(slot), need))
        if need and os.environ.get("REFRESH_TOKEN"):
            # 15 dakikadan uzun videolar yalnizca dogrulanmis kanallarda kalir; dogrulanmamis kanalda
            # yukleme "basarili" gorunur ama YouTube videoyu sonradan kaldirir.
            izin = long_uploads_status()
            log("kanal uzun video izni:", izin)
            if izin != "allowed":
                msg = ("Kanal 15 dakikadan uzun video yukleyemiyor (longUploadsStatus=%s). "
                       "Kanal sahibi youtube.com/verify adresinden telefonla dogrulama yapmali." % izin)
                if not DRY_RUN:
                    out = os.environ.get("GITHUB_OUTPUT")
                    if out:
                        with open(out, "a") as f:
                            f.write("need=false\n")
                    # Her 6 saatte bir hata e-postasi gondermesin: uyari olarak kaydet ve sessizce cik.
                    # Gunluk teknik kontrol bu uyariyi gorup Cihan'a hatirlatir.
                    print("::warning::" + msg)
                    mv.summary("### Uzun video atlandi\n" + msg)
                    sys.exit(0)
                log("UYARI (deneme modu, devam ediliyor):", msg)
        out = os.environ.get("GITHUB_OUTPUT")
        if out:
            with open(out, "a") as f:
                f.write("need=%s\n" % ("true" if need else "false"))
        return

    done = state.get("done", [])
    candidates = []
    if os.environ.get("TOPIC"):
        candidates.append(os.environ["TOPIC"].strip())
    best = best_recent_short(done)
    if best:
        candidates.append(best)
    candidates += propose_topic(done)
    src = None
    for c in candidates:
        if c in done or mv.is_blocked(c):
            continue
        try:
            src = wikipedia_full(c)
        except Exception as e:
            log("kaynak hatasi:", c, e)
        if src and src["article"] not in done:
            break
        src = None
    if not src:
        mv.stop("uzun video icin uygun kaynak bulunamadi")
    log("konu:", src["article"], "| kaynak uzunlugu:", len(src["text"]))

    outline = make_outline(src)
    for part in ("intro", "outro"):
        for attempt in range(3):
            probs = style_problems(outline[part], allowed=0) or review_chapter(src, part, outline[part])
            if not probs:
                break
            log("%s duzeltiliyor: %s" % (part, probs))
            outline[part] = mv.parse_json_block(mv.ask_ai(
                "Rewrite this short " + LONG["language"] + " " + part + " for a calm bedtime retelling of " + src["article"]
                + ", fixing these problems:\n- " + "\n- ".join(probs) + "\n\nText:\n" + outline[part]
                + "\n\n" + STYLE + '\nReturn ONLY JSON: {"text": "..."}')).get("text", outline[part]).strip()
        else:
            raise RuntimeError(part + " denetimi gecemedi")
    log("baslik:", outline["title"], "| bolumler:", [c["heading"] for c in outline["chapters"]])
    segments = [{"text": outline["intro"].strip(), "visual": "starry sky timelapse",
                 "pause": CHAPTER_PAUSE, "chapter_title": LONG["intro_label"]}]
    for i, ch in enumerate(outline["chapters"]):
        paras = write_chapter(src, outline, i)
        for j, p in enumerate(paras):
            seg = {"text": p["text"], "visual": p["visual"],
                   "pause": CHAPTER_PAUSE if j == len(paras) - 1 else PARA_PAUSE}
            if j == 0:
                seg["heading"] = ch["heading"]
                seg["chapter_title"] = ch["heading"]
            segments.append(seg)
    segments.append({"text": outline["outro"].strip(), "visual": "calm sea night", "pause": 4.0,
                     "chapter_title": LONG["outro_label"]})
    with open(os.path.join(WORK, "script.txt"), "w", encoding="utf-8") as f:
        f.write(outline["title"] + "\n\n" + "\n\n".join(
            ("## " + s["chapter_title"] + "\n" if s.get("chapter_title") else "") + s["text"] for s in segments))
    words = sum(len(s["text"].split()) for s in segments)
    log("toplam %d paragraf, %d kelime" % (len(segments), words))

    global VOICE
    VOICE = pick_voice()
    audio = os.path.join(WORK, "audio.m4a")
    try:
        durs = build_audio(segments, audio)
    except Exception as e:
        if not VOICE.startswith("fliki:"):
            raise
        # Fliki yarida kesildi (kredi bitti vb.): sesler karismasin diye tum anlatimi ucretsiz sesle bastan oku
        log("Fliki seslendirmesi yarida kaldi, ucretsiz sesle bastan okunuyor:", e)
        global FLIKI_KEY
        FLIKI_KEY = ""
        VOICE = pick_voice()
        durs = build_audio(segments, audio)
    total = sum(durs)
    log("ses suresi: %.1f dk" % (total / 60))
    if total < MIN_MINUTES * 60:
        mv.stop("uzun video cok kisa: %.1f dk" % (total / 60))

    video = os.path.join(WORK, "video.mp4")
    clips = build_video(segments, durs, video)
    final = os.path.join(WORK, "final.mp4")
    subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-i", audio, "-map", "0:v",
                           "-map", "1:a", "-c", "copy", "-shortest", "-movflags", "+faststart", final])
    log("video hazir: %.1f dk, %.0f MB" % (mv.media_duration(final) / 60, os.path.getsize(final) / 1e6))

    thumb = os.path.join(WORK, "thumb.jpg")
    make_thumbnail(next((c for c in clips[len(clips) // 3:] if c), clips[0]), outline["title"], thumb)

    title = outline["title"].strip()
    full_title = (title + LONG["title_suffix"])[:100]
    story_tr = (outline.get("story_tr") or title).strip()
    if LONG["lang"] == "en":
        desc = ("%s\n\nTonight we follow the story of %s, told slowly and calmly. Close your eyes, get comfortable "
                "and let the story carry you.\n\nChapters:\n%s\n\n"
                "Source: %s (%s), licensed under CC BY-SA.\nNarration script written with AI and checked "
                "against the source. Footage: Pexels.\n\n#historyforsleep #sleepstory #history #oddorigins"
                % (outline["intro"].strip(), story_tr, chapters_text(segments, durs), src["article"], src["url"]))
        tags = ["history for sleep", "sleep story", "bedtime story", "calm history", "history documentary",
                src["article"], "origins", "odd origins", "fall asleep", "relaxing"]
    else:
        desc = ("%s\n\nBu gece %s hikâyesini sakin bir anlatımla dinliyoruz. Gözlerinizi kapatın, rahatça "
            "uzanın ve hikâyenin sizi alıp götürmesine izin verin.\n\nBölümler:\n%s\n\n"
            "Kaynak: %s (%s), CC BY-SA lisanslı.\nAnlatım metni yapay zekâ ile hazırlanmış ve kaynağa göre "
            "denetlenmiştir. Görüntüler: Pexels.\n\n#mitoloji #uykuhikayesi #tarih #uyumadanöncedinle"
            % (outline["intro"].strip(), story_tr, chapters_text(segments, durs), src["article"], src["url"]))
        tags = ["mitoloji", "uyku hikayesi", "uyumadan önce dinle", "sesli hikaye", "tarih", "efsane",
            src["article"], "yunan mitolojisi", "masal", "uyku"]

    if DRY_RUN:
        log("DENEME MODU, yuklenmedi:", full_title)
        print(desc)
        mv.summary("### Uzun deneme videosu hazir\n**%s** (%.1f dk)\n\n%s" % (full_title, total / 60, desc))
        return

    vid = upload_long(final, thumb, full_title, desc, tags, slot)
    log("yuklendi: https://youtu.be/%s | yayin (UTC): %s" % (vid, mv.format_slot(slot)))
    mv.summary("### Uzun video yuklendi\n[%s](https://youtu.be/%s) - %.1f dk, yayin %s UTC"
               % (full_title, vid, total / 60, mv.format_slot(slot)))
    state.setdefault("done", []).append(src["article"])
    state.setdefault("uploads", []).append({"id": vid, "week": key, "article": src["article"],
                                            "title": full_title, "publish_at": mv.format_slot(slot)})
    save_json(STATE_FILE, state)
    add_to_sleep_playlist([vid])


if __name__ == "__main__":
    main()
