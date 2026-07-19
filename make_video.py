# -*- coding: utf-8 -*-
"""
Shorts Otomasyon v3 - Trend konulu, COK SESLI kisa film (diyalog) sistemi
Akis:
  1) state.json'da bekleyen Part 2 var mi? Varsa onu uret (aksam videosu).
  2) Yoksa trending.py ile gunun trend konusunu al.
  3) Gemini film senaryosu yazar: anlatici + 2-3 karakter, karsilikli replikler.
     Uzunsa 2 bolum: Part 1 cliffhanger'la biter, Part 2 state.json'a.
  4) Her karaktere farkli edge-tts sesi atanir, replikler tek tek seslendirilir
     ve birlestirilir. Altyazi rengi konusana gore degisir.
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

MAX_PART_WORDS = 130   # ~55 saniye toplam konusma / bolum

# Ses havuzlari (edge-tts)
NARRATOR_VOICE = "en-US-ChristopherNeural"
MALE_VOICES = ["en-US-GuyNeural", "en-GB-RyanNeural", "en-AU-WilliamNeural"]
FEMALE_VOICES = ["en-US-JennyNeural", "en-US-AriaNeural", "en-GB-SoniaNeural"]

# Altyazi renkleri (ASS, BGR formati): anlatici beyaz, karakterler renkli
SPEAKER_COLORS = ["&H00FFFFFF", "&H0000FFFF", "&H00FFFF00", "&H00FF80FF"]
#                  beyaz         sari          cyan          pembe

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
        "generationConfig": {"temperature": 0.9, "maxOutputTokens": 1600},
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
    """Gemini'den diyaloglu film senaryosu ister."""
    prompt = (
        "You are a screenwriter for viral YouTube Shorts mini-films. "
        "Write a gripping SHORT FILM SCRIPT with DIALOGUE about this trending topic:\n\n"
        "TOPIC: " + topic + "\n\n"
        "Rules:\n"
        "- 2 or 3 CHARACTERS with names, plus an optional NARRATOR for scene-setting.\n"
        "- Characters TALK TO EACH OTHER: short, punchy back-and-forth lines "
        "(each line max 15 words), like a movie scene.\n"
        "- First line must be a strong hook that stops the scroll.\n"
        "- Build tension, include a surprising reveal.\n"
        "- Each part max " + str(MAX_PART_WORDS) + " words TOTAL (about 50 seconds).\n"
        "- If the story needs more depth use EXACTLY 2 parts; Part 1 must end "
        "mid-conflict on a cliffhanger line (do NOT resolve it). Otherwise 1 part.\n"
        "- Spoken English, simple words, no emojis in lines.\n"
        "- Family friendly, no graphic violence, no politics-bashing, no medical "
        "or financial advice, no real living people as characters (use fictional "
        "characters inspired by the topic instead).\n\n"
        "Return ONLY valid JSON, nothing else:\n"
        "{\n"
        '  "title": "clickbaity but honest title, max 70 chars",\n'
        '  "visual_query": "2-3 English words for stock footage search",\n'
        '  "hashtags": ["#shorts", "... 3 more relevant tags"],\n'
        '  "characters": [{"name": "MAYA", "gender": "female"}, '
        '{"name": "LEO", "gender": "male"}],\n'
        '  "parts": [\n'
        '    [{"speaker": "NARRATOR", "text": "..."}, '
        '{"speaker": "MAYA", "text": "..."}, {"speaker": "LEO", "text": "..."}],\n'
        '    [ ... part 2 lines, only if needed ... ]\n'
        "  ]\n"
        "}"
    )
    story = parse_json_block(gemini(prompt))
    assert story.get("title") and story.get("parts"), "eksik alan"
    story.setdefault("characters", [])
    story.setdefault("visual_query", "cinematic city night")
    story.setdefault("hashtags", ["#shorts"])
    # bos/bozuk satirlari temizle
    clean_parts = []
    for part in story["parts"][:2]:
        lines = []
        for ln in part:
            if isinstance(ln, dict) and ln.get("text", "").strip():
                lines.append({
                    "speaker": str(ln.get("speaker", "NARRATOR")).upper().strip(),
                    "text": ln["text"].strip(),
                })
        if lines:
            clean_parts.append(lines)
    assert clean_parts, "senaryoda satir yok"
    story["parts"] = clean_parts
    return story

def assign_voices(characters):
    """Her konusana bir ses ve altyazi rengi atar."""
    males = MALE_VOICES[:]
    females = FEMALE_VOICES[:]
    random.shuffle(males)
    random.shuffle(females)
    voices = {"NARRATOR": NARRATOR_VOICE}
    colors = {"NARRATOR": SPEAKER_COLORS[0]}
    ci = 1
    for ch in characters:
        name = str(ch.get("name", "")).upper().strip()
        if not name or name in voices:
            continue
        gender = str(ch.get("gender", "")).lower()
        if gender.startswith("f") and females:
            voices[name] = females.pop(0)
        elif males:
            voices[name] = males.pop(0)
        elif females:
            voices[name] = females.pop(0)
        else:
            voices[name] = NARRATOR_VOICE
        colors[name] = SPEAKER_COLORS[ci % len(SPEAKER_COLORS)]
        ci += 1
    return voices, colors

# ---------------------------------------------------------------- yedek: facts.json
def fallback_fact():
    with open(FACTS_FILE, "r", encoding="utf-8") as f:
        facts = json.load(f)
    now = datetime.datetime.utcnow()
    slot = 0 if now.hour < 14 else 1
    idx = (now.timetuple().tm_yday * 2 + slot) % len(facts)
    return {
        "title": "Psychology Fact You Didn't Know 🧠 #" + str(idx + 1),
        "visual_query": "abstract brain dark",
        "hashtags": ["#shorts", "#psychology", "#facts", "#didyouknow"],
        "characters": [],
        "parts": [[{"speaker": "NARRATOR", "text": facts[idx]}]],
    }

# ---------------------------------------------------------------- tts
async def _tts_line(text, voice, mp3_path):
    import edge_tts
    words = []
    com = edge_tts.Communicate(text, voice)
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

def media_duration(path):
    out = subprocess.check_output([
        "ffprobe", "-v", "quiet", "-show_entries", "format=duration",
        "-of", "csv=p=0", path])
    return float(out.strip())

def tts_dialogue(lines, voices, final_mp3):
    """Replikleri tek tek seslendirir, birlestirir.
    Donus: kelime listesi (mutlak zamanli, speaker etiketli) ve toplam sure."""
    all_words = []
    seg_files = []
    offset = 0.0
    for i, ln in enumerate(lines):
        speaker = ln["speaker"]
        voice = voices.get(speaker, NARRATOR_VOICE)
        seg = os.path.join(WORK, "line_%02d.mp3" % i)
        words = asyncio.run(_tts_line(ln["text"], voice, seg))
        dur = media_duration(seg)
        if not words:  # zamanlamalar gelmezse esit dagit
            toks = ln["text"].split()
            step = dur / max(len(toks), 1)
            words = [{"start": j * step, "dur": step, "word": w}
                     for j, w in enumerate(toks)]
        for w in words:
            all_words.append({
                "start": w["start"] + offset,
                "dur": w["dur"],
                "word": w["word"],
                "speaker": speaker,
            })
        offset += dur
        seg_files.append(seg)
    # birlestir (yeniden kodlayarak, zaman damgasi sorunu olmasin)
    lst = os.path.join(WORK, "segs.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for s in seg_files:
            f.write("file '%s'\n" % s.replace("'", r"'\''"))
    subprocess.check_call([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst,
        "-c:a", "libmp3lame", "-b:a", "128k", final_mp3])
    return all_words, media_duration(final_mp3)

# ---------------------------------------------------------------- altyazi (ASS)
def build_ass(words, colors, path):
    # her konusan icin ayri stil
    styles = []
    for speaker, color in colors.items():
        styles.append(
            "Style: S_%s,Arial Black,88,%s,&H00000000,&H80000000,-1,6,0,5,60,60,850"
            % (speaker, color))
    if not styles:
        styles.append(
            "Style: S_NARRATOR,Arial Black,88,&H00FFFFFF,&H00000000,&H80000000,-1,6,0,5,60,60,850")
    header = ("[Script Info]\n"
              "PlayResX: 1080\nPlayResY: 1920\n\n"
              "[V4+ Styles]\n"
              "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, "
              "BackColour, Bold, Outline, Shadow, Alignment, MarginL, MarginR, MarginV\n"
              + "\n".join(styles) + "\n\n"
              "[Events]\n"
              "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")

    def ts(t):
        h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
        return "%d:%02d:%05.2f" % (h, m, s)

    events = []
    i = 0
    while i < len(words):
        # ayni konusandan en fazla 3 kelimelik grup (konusan degisince kes)
        grp = [words[i]]
        while (len(grp) < 3 and i + len(grp) < len(words)
               and words[i + len(grp)]["speaker"] == grp[0]["speaker"]):
            grp.append(words[i + len(grp)])
        start = grp[0]["start"]
        end = grp[-1]["start"] + grp[-1]["dur"]
        txt = " ".join(w["word"] for w in grp).upper()
        txt = txt.replace("{", "").replace("}", "")
        style = "S_" + grp[0]["speaker"]
        if "Style: " + style + "," not in header:
            style = "S_NARRATOR"
        events.append("Dialogue: 0,%s,%s,%s,,0,0,0,,%s"
                      % (ts(start), ts(end), style, txt))
        i += len(grp)
    with open(path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(events))

# ---------------------------------------------------------------- arkaplan
def pexels_bg(query, out_path):
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        return None
    try:
        ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
        url = ("https://api.pexels.com/videos/search?query="
               + urllib.parse.quote(query)
               + "&orientation=portrait&size=medium&per_page=8")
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
        lines = pending["lines"]
        characters = pending.get("characters", [])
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

        characters = story.get("characters", [])
        lines = story["parts"][0]
        hashtags = story.get("hashtags", ["#shorts"])
        visual = story.get("visual_query", "cinematic dark")

        if len(story["parts"]) > 1:
            state["pending"] = {
                "title": story["title"],
                "lines": story["parts"][1],
                "characters": characters,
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

    voices, colors = assign_voices(characters)
    print("[main] ses dagilimi:", voices)

    # --- uretim
    mp3 = os.path.join(WORK, "voice.mp3")
    ass = os.path.join(WORK, "subs.ass")
    bg = os.path.join(WORK, "bg.mp4")
    mp4 = os.path.join(WORK, "final.mp4")

    words, dur = tts_dialogue(lines, voices, mp3)
    print("[main] ses suresi: %.1f sn, %d replik" % (dur, len(lines)))
    build_ass(words, colors, ass)
    bg_path = pexels_bg(visual, bg)
    render(mp3, ass, bg_path, mp4, dur)
    upload(mp4, title, desc, hashtags)
    print("[main] tamamlandi.")

if __name__ == "__main__":
    main()
