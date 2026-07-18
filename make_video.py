"""
Otomatik YouTube Shorts uretici
- facts.json'dan gunun fact'ini secer
- edge-tts ile seslendirir (kelime zamanlamalariyla)
- Pexels'ten dikey arkaplan videosu indirir (yoksa gradyan uretir)
- ffmpeg ile 1080x1920 video olusturur, altyazilari gomer
- YouTube Data API ile yukler
"""

import asyncio
import datetime
import json
import os
import random
import subprocess
import sys

import requests

VOICE = "en-US-ChristopherNeural"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
PEXELS_QUERIES = [
    "dark abstract background", "ink in water", "neon light abstract",
    "clouds timelapse", "ocean waves aerial", "smoke black background",
    "rain window night", "space nebula", "forest fog aerial",
]


def log(msg):
    print(f"[shorts] {msg}", flush=True)


def pick_fact():
    with open("facts.json", encoding="utf-8") as f:
        facts = json.load(f)
    now = datetime.datetime.now(datetime.timezone.utc)
    slot = 0 if now.hour < 15 else 1
    idx = (now.timetuple().tm_yday * 2 + slot) % len(facts)
    log(f"Fact #{idx} secildi ({len(facts)} fact icinde)")
    return facts[idx]


async def tts(text):
    """Ses dosyasi uret + kelime zamanlamalarini dondur (saniye cinsinden)."""
    import edge_tts

    communicate = edge_tts.Communicate(text, VOICE, rate="+4%")
    words = []
    with open("voice.mp3", "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append({
                    "start": chunk["offset"] / 10_000_000,
                    "end": (chunk["offset"] + chunk["duration"]) / 10_000_000,
                    "text": chunk["text"],
                })
    return words


def estimate_words(text, duration):
    """TTS kelime zamanlamasi vermezse: sureyi kelimelere esit dagit."""
    tokens = text.split()
    if not tokens:
        return []
    start_pad, end_pad = 0.15, 0.25
    usable = max(duration - start_pad - end_pad, 1.0)
    per = usable / len(tokens)
    words = []
    t = start_pad
    for tok in tokens:
        words.append({"start": t, "end": t + per, "text": tok})
        t += per
    return words


def audio_duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", path],
        capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def download_background(duration):
    """Pexels'ten dikey video indir; olmazsa None dondur."""
    key = os.environ.get("PEXELS_API_KEY", "").strip()
    if not key:
        log("PEXELS_API_KEY yok, gradyan arkaplan kullanilacak")
        return None
    try:
        query = random.choice(PEXELS_QUERIES)
        log(f"Pexels aramasi: {query}")
        r = requests.get(
            "https://api.pexels.com/videos/search",
            headers={"Authorization": key},
            params={"query": query, "orientation": "portrait", "per_page": 15},
            timeout=30)
        r.raise_for_status()
        videos = r.json().get("videos", [])
        if not videos:
            return None
        video = random.choice(videos)
        files = sorted(video["video_files"], key=lambda x: x.get("height") or 0,
                       reverse=True)
        url = files[0]["link"]
        log("Arkaplan indiriliyor...")
        with requests.get(url, stream=True, timeout=120) as resp:
            resp.raise_for_status()
            with open("bg.mp4", "wb") as f:
                for chunk in resp.iter_content(chunk_size=1 << 20):
                    f.write(chunk)
        return "bg.mp4"
    except Exception as e:
        log(f"Pexels hatasi ({e}), gradyan arkaplana geciliyor")
        return None


def ass_time(t):
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build_subtitles(words, chunk_size=3):
    """Kelimeleri 3'erli gruplayip ASS altyazi dosyasi uret."""
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,92,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,6,2,5,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    for i in range(0, len(words), chunk_size):
        group = words[i:i + chunk_size]
        start = group[0]["start"]
        end = group[-1]["end"] + 0.08
        text = " ".join(w["text"] for w in group).upper()
        text = text.replace("{", "").replace("}", "")
        lines.append(
            f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Default,,0,0,0,,{text}")
    with open("subs.ass", "w", encoding="utf-8") as f:
        f.write(header + "\n".join(lines) + "\n")


def render(bg, duration):
    total = duration + 0.6
    if bg:
        inputs = ["-stream_loop", "-1", "-i", bg]
        vf = ("[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
              "crop=1080:1920,eq=brightness=-0.08:saturation=0.9,"
              "ass=subs.ass[v]")
    else:
        inputs = ["-f", "lavfi", "-i",
                  "color=c=0x0d0d1a:s=1080x1920:r=30"]
        vf = "[0:v]ass=subs.ass[v]"
    cmd = ["ffmpeg", "-y", *inputs, "-i", "voice.mp3",
           "-filter_complex", vf, "-map", "[v]", "-map", "1:a",
           "-t", f"{total:.2f}",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
           "-movflags", "+faststart", "output.mp4"]
    log("Video render ediliyor...")
    subprocess.run(cmd, check=True)
    log("Render tamam: output.mp4")


def make_title(text):
    words = text.split()
    title = ""
    for w in words:
        if len(title) + len(w) + 1 > 70:
            break
        title = (title + " " + w).strip()
    title = title.rstrip(",.;:") + "... 🤯 #Shorts"
    return title[:100]


def upload(fact_text):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    creds = Credentials(
        token=None,
        refresh_token=os.environ["REFRESH_TOKEN"].strip(),
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["CLIENT_ID"].strip(),
        client_secret=os.environ["CLIENT_SECRET"].strip(),
        scopes=SCOPES)
    youtube = build("youtube", "v3", credentials=creds)

    body = {
        "snippet": {
            "title": make_title(fact_text),
            "description": fact_text +
            "\n\n#shorts #psychology #facts #didyouknow #psychologyfacts",
            "tags": ["shorts", "psychology", "facts", "did you know",
                     "psychology facts", "brain facts"],
            "categoryId": "27",
            "defaultLanguage": "en",
            "defaultAudioLanguage": "en-US",
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False,
        },
    }
    log("YouTube'a yukleniyor...")
    media = MediaFileUpload("output.mp4", chunksize=-1, resumable=True,
                            mimetype="video/mp4")
    request = youtube.videos().insert(
        part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            log(f"Yukleme: %{int(status.progress() * 100)}")
    log(f"YUKLENDI ✅  Video ID: {response['id']}")
    log(f"Link: https://youtube.com/shorts/{response['id']}")
    priv = response.get("status", {}).get("privacyStatus")
    log(f"Gizlilik durumu: {priv}")


def main():
    fact = pick_fact()
    log(f"Metin: {fact[:80]}...")
    words = asyncio.run(tts(fact))
    dur = audio_duration("voice.mp3")
    if not words:
        log("TTS kelime zamanlamasi gelmedi, tahmini zamanlama kullaniliyor")
        words = estimate_words(fact, dur)
    if not words:
        log("HATA: altyazi uretilemedi")
        sys.exit(1)
    log(f"Ses suresi: {dur:.1f}s, {len(words)} kelime")
    bg = download_background(dur)
    build_subtitles(words)
    render(bg, dur)
    upload(fact)


if __name__ == "__main__":
    main()
