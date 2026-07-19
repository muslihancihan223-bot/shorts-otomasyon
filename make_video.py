# -*- coding: utf-8 -*-
"""
Shorts Otomasyon v2 - Trend konulu mini-hikaye (kisa film) sistemi
Akis:
  1) state.json'da bekleyen Part 2 var mi? Varsa onu uret (aksam videosu).
  2) Yoksa trending.py ile gunun trend konusunu al.
  3) Gemini ile hook -> gerilim -> cliffhanger yapisinda senaryo uret (JSON).
     Senaryo uzunsa Gemini 2 bolume boler: Part 1 simdi, Part 2 state.json'a.
  4) edge-tts seslendirme (en-US-ChristopherNeural) + kelime zamanlamali ASS altyazi.
  5) Pexels dikey arkaplan (yoksa koyu gradyan) + ffmpeg 1080x1920 render.
  6) YouTube'a public upload (kategori 27).
Yedekler: trend yoksa / Gemini hata verirse eski facts.json davranisina doner.
"""
import os
import sys
import json
import re
import math
import random
import asyncio
import datetime
import subprocess
import urllib.request
import urllib.parse
import urllib.error

ROOT = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(ROOT, "state.json")
FACTS_FILE = os.path.join(ROOT, "facts.json")
WORK = os.path.join(ROOT, "out")
os.makedirs(WORK, exist_ok=True)

VOICE = "en-US-ChristopherNeural"
MAX_PART_WORDS = 135   # ~55 saniye konusma
GEMINI_MODELS = [
    "gemini-2.5-flash",
    "gemini-2.0-flash",
    "gemini-flash-latest",
    "gemini-1.5-flash",
]

# ---------------------------------------------------------------- state
def load_state():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"pending": None}

def save_state(st):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=2)

# ---------------------------------------------------------------- gemini
def gemini(prompt):
    key = os.environ["GEMINI_API_KEY"]
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.9, "maxOutputTokens": 1200},
    }
    last_err = None
    for model in GEMINI_MODELS:
        url = ("https://generativelanguage.googleapis.com/v1beta/models/"
               + model + ":generateContent?key=" + key)
        req = urllib.request.Request(
            url, data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"})
        try:
            data = json.loads(urllib.request.urlopen(req, timeout=90).read())
            print("[gemini] model calisti:", model)
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", "ignore")[:200]
            except Exception:
                pass
            print("[gemini] %s hata: %s %s" % (model, e, detail))
            last_err = e
        except Exception as e:
            print("[gemini] %s hata: %s" % (model, e))
            last_err = e
    raise last_err

def parse_json_block(text):
    text = re.sub(r"```json|```", "", text).strip()
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("JSON bulunamadi")
    return json.loads(m.group(0))

def make_story(topic):
    """Gemini'den mini-hikaye senaryosu ister. parts: 1 veya 2 metin."""
    prompt = (
        "You are a viral YouTube Shorts scriptwriter. Write a gripping mini-story "
        "(short film style narration) about this trending topic:\n\n"
        "TOPIC: " + topic + "\n\n"
        "Rules:\n"
        "- Spoken English, energetic, simple words.\n"
        "- First sentence must be a strong hook that stops the scroll.\n"
        "- Build tension, reveal something surprising.\n"
        "- Each part must be 100-" + str(MAX_PART_WORDS) + " words (about 50 seconds of speech).\n"
        "- If the story genuinely needs more depth, use EXACTLY 2 parts and make "
        "Part 1 end on a cliffhanger sentence (do NOT resolve it). Otherwise use 1 part.\n"
        "- No emojis inside the narration text.\n"
        "- Family friendly, no graphic violence, no politics-bashing, no medical or financial advice.\n\n"
        "Return ONLY valid JSON, nothing else:\n"
        "{\n"
        '  "title": "clickbaity but honest title, max 70 chars",\n'
        '  "visual_query": "2-3 English words for stock footage search",\n'
        '  "hashtags": ["#shorts", "... 3 more relevant tags"],\n'
        '  "parts": ["part 1 narration", "part 2 narration (only if needed)"]\n'
        "}"
    )
    story = parse_json_block(gemini(prompt))
    # guvenlik: alanlari dogrula
    assert story.get("title") and story.get("parts"), "eksik alan"
    story["parts"] = [p.strip() for p in story["parts"] if p and p.strip()][:2]
    story.setdefault("visual_query", "cinematic city night")
    story.setdefault("hashtags", ["#shorts"])
    return story

# ---------------------------------------------------------------- yedek: facts.json
def fallback_fact():
    with open(FACTS_FILE, "r", encoding="utf-8") as f:
        facts = json.load(f)
    now = datetime.datetime.utcnow()
    slot = 0 if now.hour < 14 else 1
    idx = (now.timetuple().tm_yday * 2 + slot) % len(facts)
    fact = facts[idx]
    return {
        "title": "Psychology Fact You Didn't Know 🧠 #" + str(idx + 1),
        "visual_query": "abstract brain dark",
        "hashtags": ["#shorts", "#psychology", "#facts", "#didyouknow"],
        "parts": [fact],
    }

# ---------------------------------------------------------------- tts
async def _tts_async(text, mp3_path):
    import edge_tts
    words = []
    com = edge_tts.Communicate(text, VOICE)
    with open(mp3_path, "wb") as f:
        async for chunk in com.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append({
                    "start": chunk["offset"] / 1e7,
                    "dur": chunk["duration"] / 1e7,
                    "word": chunk["text"],
                })
    return words

def tts(text, mp3_path):
    words = asyncio.run(_tts_async(text, mp3_path))
    dur = media_duration(mp3_path)
    if not words:  # kelime zamanlamasi gelmezse esit dagit
        toks = text.split()
        step = dur / max(len(toks), 1)
        words = [{"start": i * step, "dur": step, "word": w}
                 for i, w in enumerate(toks)]
    return words, dur

def media_duration(path):
    out = subprocess.check_output([
        "ffprobe", "-v", "quiet", "-show_entries", "format=duration",
        "-of", "csv=p=0", path])
    return float(out.strip())

# ---------------------------------------------------------------- altyazi (ASS)
def build_ass(words, path):
    header = """[Script Info]
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, Outline, Shadow, Alignment, MarginL, MarginR, MarginV
Style: W,Arial Black,92,&H00FFFFFF,&H00000000,&H80000000,-1,6,0,5,60,60,850

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    def ts(t):
        h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
        return "%d:%02d:%05.2f" % (h, m, s)
    lines = []
    # 2-3 kelimelik gruplar halinde goster (okumasi kolay)
    i = 0
    while i < len(words):
        grp = words[i:i + 3]
        start = grp[0]["start"]
        end = grp[-1]["start"] + grp[-1]["dur"]
        txt = " ".join(w["word"] for w in grp).upper()
        txt = txt.replace("{", "").replace("}", "")
        lines.append("Dialogue: 0,%s,%s,W,,0,0,0,,%s" % (ts(start), ts(end), txt))
        i += 3
    with open(path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(lines))

# ---------------------------------------------------------------- arkaplan
def pexels_bg(query, out_path):
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        return None
    try:
        url = ("https://api.pexels.com/videos/search?query="
               + urllib.parse.quote(query)
               + "&orientation=portrait&size=medium&per_page=8")
        ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
        req = urllib.request.Request(
            url, headers={"Authorization": key.strip(), "User-Agent": ua})
        data = json.loads(urllib.request.urlopen(req, timeout=30).read())
        vids = data.get("videos", [])
        random.shuffle(vids)
        for v in vids:
            files = sorted(v.get("video_files", []),
                           key=lambda f: f.get("height") or 0, reverse=True)
            for vf in files:
                if (vf.get("height") or 0) >= 1080:
                    dreq = urllib.request.Request(
                        vf["link"], headers={"User-Agent": ua})
                    with urllib.request.urlopen(dreq, timeout=120) as r, \
                            open(out_path, "wb") as f:
                        f.write(r.read())
                    return out_path
        print("[pexels] uygun dikey video bulunamadi:", query)
        return None
    except Exception as e:
        print("[pexels] hata:", e)
        return None

# ---------------------------------------------------------------- render
def render(mp3, ass, bg, out_mp4, dur):
    if bg:
        vin = ["-stream_loop", "-1", "-i", bg]
        vf = ("scale=1080:1920:force_original_aspect_ratio=increase,"
              "crop=1080:1920,setsar=1,ass=" + ass)
    else:
        vin = ["-f", "lavfi", "-i",
               "color=c=0x0d0d1a:s=1080x1920:d=" + str(math.ceil(dur))]
        vf = "setsar=1,ass=" + ass
    cmd = (["ffmpeg", "-y"] + vin + ["-i", mp3,
           "-t", "%.2f" % (dur + 0.3),
           "-vf", vf,
           "-map", "0:v", "-map", "1:a",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
           "-pix_fmt", "yuv420p", "-r", "30",
           "-c:a", "aac", "-b:a", "192k",
           "-shortest", out_mp4])
    subprocess.check_call(cmd)

# ---------------------------------------------------------------- youtube
def upload(video_path, title, description, tags):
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
        },
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
    }
    media = MediaFileUpload(video_path, mimetype="video/mp4", resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
    print("[youtube] yuklendi:", "https://youtube.com/shorts/" + resp["id"])
    return resp["id"]

# ---------------------------------------------------------------- ana akis
def main():
    state = load_state()
    pending = state.get("pending")

    if pending:
        # AKSAM MODU: bekleyen Part 2'yi uret
        print("[main] Bekleyen Part 2 bulundu:", pending["title"])
        text = pending["text"]
        title = pending["title"][:88] + " | Part 2"
        hashtags = pending.get("hashtags", ["#shorts"])
        visual = pending.get("visual_query", "cinematic dark")
        desc = ("Part 2 of the story! Watch Part 1 on the channel.\n\n"
                + " ".join(hashtags))
        state["pending"] = None
        save_state(state)
    else:
        # YENI KONU MODU
        story = None
        try:
            from trending import get_trending_topics
            topics = get_trending_topics()
            if topics:
                topic = random.choice(topics[:5])
                print("[main] Secilen trend:", topic)
                story = make_story(topic)
        except Exception as e:
            print("[main] trend/gemini hatasi, yedege geciliyor:", e)
        if story is None:
            story = fallback_fact()

        parts = story["parts"]
        text = parts[0]
        hashtags = story.get("hashtags", ["#shorts"])
        visual = story.get("visual_query", "cinematic dark")

        if len(parts) > 1:
            # Part 2'yi state'e kaydet -> aksam videosunda uretilecek
            state["pending"] = {
                "title": story["title"],
                "text": parts[1],
                "hashtags": hashtags,
                "visual_query": visual,
            }
            save_state(state)
            title = story["title"][:88] + " | Part 1"
            desc = ("Part 2 drops TONIGHT at 8 PM - subscribe so you don't miss it!\n\n"
                    + " ".join(hashtags))
        else:
            title = story["title"][:100]
            desc = " ".join(hashtags)

    if "#shorts" not in [h.lower() for h in hashtags]:
        hashtags.insert(0, "#shorts")
    if "#shorts" not in title.lower() and len(title) <= 92:
        title += " #shorts"

    # --- uretim
    mp3 = os.path.join(WORK, "voice.mp3")
    ass = os.path.join(WORK, "subs.ass")
    bg = os.path.join(WORK, "bg.mp4")
    mp4 = os.path.join(WORK, "final.mp4")

    words, dur = tts(text, mp3)
    print("[main] ses suresi: %.1f sn" % dur)
    build_ass(words, ass)
    bg_path = pexels_bg(visual, bg)
    render(mp3, ass, bg_path, mp4, dur)
    upload(mp4, title, desc, hashtags)
    print("[main] tamamlandi.")

if __name__ == "__main__":
    main()
