# -*- coding: utf-8 -*-
"""
HemenOyna Games: her gun bir oyunun Shorts videosu.
Akis:
  1) hemen-oyna.com/en/sitemap.xml'den sirayla daha once kullanilmamis bir oyun secilir.
  2) Oyunun Playgama sayfasindan oynanis videosu (static.playgama.com/p-video/...mp4),
     adi ve aciklamasi alinir. Videosu olmayan oyun atlanir.
  3) ffmpeg: 1080x1920; arkada bulanik kopya, ortada oynanis, ustte oyun adi,
     altta "Play free - hemen-oyna.com". Kisa Ingilizce seslendirme (edge-tts).
  4) YouTube'a planli yuklenir; aciklamanin ilk satiri ve kanalin ilk yorumu oyun linki.
Ortam: CLIENT_ID, CLIENT_SECRET, REFRESH_TOKEN, DRY_RUN=1 ise yuklemez.
"""
import os
import re
import sys
import json
import html
import random
import asyncio
import subprocess
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(ROOT, "out_games")
os.makedirs(WORK, exist_ok=True)
STATE = os.path.join(ROOT, "state_games.json")
DRY_RUN = os.environ.get("DRY_RUN", "").lower() in ("1", "true", "yes")
SITE = "https://hemen-oyna.com"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36"}
VOICE = "en-US-ChristopherNeural"
PUBLISH_HOUR_UTC = 18          # 13:00 New York, 21:00 Istanbul
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def log(*a):
    print("[oyunkanal]", *a, flush=True)


def get(url, binary=False, timeout=60):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
    return data if binary else data.decode("utf-8", "replace")


def load_state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except FileNotFoundError:
        return {"used": [], "skipped": [], "uploads": []}


def save_state(s):
    json.dump(s, open(STATE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def candidates():
    xml = get(SITE + "/en/sitemap.xml")
    return re.findall(r"<loc>" + re.escape(SITE) + r"/en/game/([^/<]+)/</loc>", xml)


def game_info(slug):
    """Playgama oyun sayfasindan video, ad ve aciklama."""
    page = get("https://playgama.com/game/" + slug)
    flat = page.replace("\\u002F", "/")
    vids = re.findall(r"https://static\.playgama\.com/p-video/[A-Za-z0-9_/.-]+?\.mp4", flat)
    vids = [v for v in dict.fromkeys(vids) if not v.endswith("_og.mp4")] or list(dict.fromkeys(vids))
    if not vids:
        return None
    t = re.search(r'<meta property="og:title" content="([^"]+)"', page)
    d = re.search(r'<meta (?:name|property)="(?:og:)?description" content="([^"]+)"', page)
    title = html.unescape(t.group(1)) if t else slug.replace("-", " ").title()
    title = re.split(r"\s*[|:]\s*(?:Play|Playgama)|\s*\|\s*", title)[0].strip()
    desc = html.unescape(d.group(1)).strip() if d else ""
    return {"slug": slug, "title": title, "desc": desc, "video": vids[0]}


def probe_duration(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                   "-of", "default=nw=1:nk=1", path]).decode().strip()
    return float(out or 0)


async def _tts(text, mp3):
    import edge_tts
    await edge_tts.Communicate(text, VOICE, rate="+8%").save(mp3)


def wrap(title, width=16):
    words, lines, cur = title.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width and cur:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    lines.append(cur)
    return lines[:3]


def esc_dt(s):
    return s.replace("\\", "\\\\").replace(":", "\\:").replace("'", "’").replace("%", "\\%")


def build_video(info, src, out):
    dur = probe_duration(src)
    length = max(15.0, min(30.0, dur if dur > 0 else 20.0))
    mp3 = os.path.join(WORK, "voice.mp3")
    line = f"{info['title'].replace('&', 'and')}. Play it free in your browser, no download. Link in the description!"
    try:
        asyncio.run(_tts(line, mp3))
        has_voice = True
    except Exception as e:  # ses yoksa da video cikar
        log("seslendirme yok:", e)
        has_voice = False

    lines = wrap(info["title"].upper())
    fs = 96 if max(len(x) for x in lines) <= 12 else 78
    draw = []
    y0 = 170
    for i, ln in enumerate(lines):
        draw.append(f"drawtext=fontfile={FONT}:text='{esc_dt(ln)}':fontsize={fs}:fontcolor=white:"
                    f"borderw=8:bordercolor=black:x=(w-text_w)/2:y={y0 + i * (fs + 18)}")
    draw.append(f"drawtext=fontfile={FONT}:text='FREE • NO DOWNLOAD':fontsize=54:fontcolor=0x5EF2E6:"
                f"borderw=6:bordercolor=black:x=(w-text_w)/2:y={y0 + len(lines) * (fs + 18) + 20}")
    draw.append(f"drawtext=fontfile={FONT}:text='PLAY FREE AT':fontsize=56:fontcolor=white:"
                f"borderw=6:bordercolor=black:x=(w-text_w)/2:y=1500")
    draw.append(f"drawtext=fontfile={FONT}:text='hemen-oyna.com':fontsize=92:fontcolor=0xFFD23F:"
                f"borderw=8:bordercolor=black:x=(w-text_w)/2:y=1580")
    draw.append(f"drawtext=fontfile={FONT}:text='▼ link in description ▼':fontsize=48:fontcolor=white:"
                f"borderw=5:bordercolor=black:x=(w-text_w)/2:y=1710")
    wh = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                  "stream=width,height", "-of", "csv=p=0", src]).decode().strip().split(",")
    landscape = int(wh[0]) > int(wh[1])
    fg = ("scale=-2:1000,crop='min(iw,1080)':ih" if landscape
          else "scale=1080:1240:force_original_aspect_ratio=decrease")
    vf = ("[0:v]split=2[a][b];"
          "[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=24:2,"
          "eq=brightness=-0.18[bg];"
          "[b]" + fg + "[fg];"
          "[bg][fg]overlay=(W-w)/2:(H-h)/2," + ",".join(draw) + ",format=yuv420p[v]")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", src]
    if has_voice:
        cmd += ["-i", mp3, "-filter_complex", vf + ";[1:a]apad,volume=1.6[aout]",
                "-map", "[v]", "-map", "[aout]"]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-filter_complex", vf,
                "-map", "[v]", "-map", "1:a"]
    cmd += ["-t", f"{length:.1f}", "-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out]
    subprocess.check_call(cmd)
    return length


def yt_client():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials(None, refresh_token=os.environ["REFRESH_TOKEN"], client_id=os.environ["CLIENT_ID"],
                        client_secret=os.environ["CLIENT_SECRET"], token_uri="https://oauth2.googleapis.com/token")
    return build("youtube", "v3", credentials=creds)


def next_slot(state):
    now = datetime.now(timezone.utc)
    slot = now.replace(hour=PUBLISH_HOUR_UTC, minute=0, second=0, microsecond=0)
    if slot <= now + timedelta(minutes=45):
        slot += timedelta(days=1)
    taken = {u.get("publish_at") for u in state.get("uploads", [])}
    while slot.strftime("%Y-%m-%dT%H:%M:%SZ") in taken:
        slot += timedelta(days=1)
    return slot


def upload(path, info, link, slot):
    from googleapiclient.http import MediaFileUpload
    yt = yt_client()
    title = f"{info['title']} – Play Free in Your Browser 🎮 #shorts"
    if len(title) > 100:
        title = f"{info['title'][:70]} – Play Free 🎮 #shorts"
    desc = (f"▶ Play {info['title']} free (no download): {link}\n\n"
            f"{info['desc']}\n\n"
            f"3,000+ free browser games on phone, tablet and PC: {SITE}/en/?src=yt-games\n\n"
            "#shorts #games #browsergames #freegames #onlinegames")
    body = {"snippet": {"title": title, "description": desc, "categoryId": "20",
                        "tags": ["free games", "browser games", "online games", info["title"], "HemenOyna"],
                        "defaultLanguage": "en", "defaultAudioLanguage": "en"},
            "status": {"privacyStatus": "private", "publishAt": slot.strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "selfDeclaredMadeForKids": False, "containsSyntheticMedia": False}}
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(path, mimetype="video/mp4", resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    log("yuklendi:", "https://youtube.com/shorts/" + resp["id"], "yayin:", body["status"]["publishAt"])
    return resp["id"]


def post_link_comments(state):
    """Yayina girmis videolara kanal hesabindan link yorumu birakir (API sabitlemeye izin vermiyor)."""
    if DRY_RUN:
        return
    now = datetime.now(timezone.utc)
    todo = [u for u in state.get("uploads", []) if not u.get("commented")
            and datetime.strptime(u["publish_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) <= now]
    if not todo:
        return
    try:
        yt = yt_client()
        me = yt.channels().list(part="id", mine=True).execute()["items"][0]["id"]
        for u in todo:
            try:
                yt.commentThreads().insert(part="snippet", body={"snippet": {
                    "channelId": me, "videoId": u["id"], "topLevelComment": {"snippet": {
                        "textOriginal": f"🎮 Play {u['title']} free here: {u['link']}"}}}}).execute()
                u["commented"] = True
                log("link yorumu:", u["id"])
            except Exception as e:
                log("yorum olmadi:", u["id"], str(e)[:160])
    except Exception as e:
        log("yorum adimi atlandi:", str(e)[:160])


def main():
    state = load_state()
    post_link_comments(state)
    save_state(state)
    pending = [u for u in state.get("uploads", [])
               if datetime.strptime(u["publish_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
               > datetime.now(timezone.utc)]
    if len(pending) >= 2 and not DRY_RUN:
        log("kuyrukta", len(pending), "video var, yeni uretim yok")
        return
    done = set(state["used"]) | set(state["skipped"])
    pool = [s for s in candidates() if s not in done]
    log("aday oyun:", len(pool))
    info = None
    for slug in pool[:25]:
        try:
            info = game_info(slug)
        except Exception as e:
            log("sayfa alinamadi:", slug, str(e)[:120])
            info = None
        if info:
            break
        state["skipped"].append(slug)
    if not info:
        save_state(state)
        sys.exit("uygun oyun bulunamadi")
    log("oyun:", info["title"], info["video"])
    src = os.path.join(WORK, "src.mp4")
    open(src, "wb").write(get(info["video"], binary=True, timeout=180))
    out = os.path.join(WORK, "short.mp4")
    length = build_video(info, src, out)
    log(f"video hazir: {length:.1f} sn")
    subprocess.call(["ffmpeg", "-y", "-loglevel", "error", "-ss", "3", "-i", out, "-frames:v", "1",
                     "-vf", "scale=540:-2", os.path.join(WORK, "onizleme.jpg")])
    link = f"{SITE}/en/game/{info['slug']}/?src=yt-games"
    if DRY_RUN:
        log("deneme: yukleme yok")
        return
    slot = next_slot(state)
    vid = upload(out, info, link, slot)
    state["used"].append(info["slug"])
    state["uploads"] = (state["uploads"] + [{"id": vid, "slug": info["slug"], "title": info["title"],
                                             "link": link, "publish_at": slot.strftime("%Y-%m-%dT%H:%M:%SZ")}])[-90:]
    save_state(state)


def setup_channel():
    """Kanal aciklamasi, anahtar kelimeleri ve banner'i (profil resmi API ile degistirilemiyor)."""
    from googleapiclient.http import MediaFileUpload
    yt = yt_client()
    ch = yt.channels().list(part="brandingSettings", mine=True).execute()["items"][0]
    url = yt.channelBanners().insert(media_body=MediaFileUpload(
        os.path.join(ROOT, "assets", "games_banner.png"), mimetype="image/png")).execute()["url"]
    bs = ch.get("brandingSettings", {})
    bs.setdefault("channel", {})
    bs["channel"]["description"] = (
        "A new free browser game every day! 🎮\n\n"
        "Short gameplay clips of the best free online games: arcade, puzzle, racing, action, io and more. "
        "No download, no sign-up - every game opens instantly on phone, tablet or PC.\n\n"
        "▶ Play 3,000+ free games: https://hemen-oyna.com/en/?src=yt-games-kanal")
    bs["channel"]["keywords"] = ('"free games" "browser games" "online games" "no download games" '
                                 '"mobile games" "io games" HemenOyna')
    bs["channel"]["defaultLanguage"] = "en"
    bs["channel"]["country"] = "TR"
    bs.setdefault("image", {})["bannerExternalUrl"] = url
    yt.channels().update(part="brandingSettings", body={"id": ch["id"], "brandingSettings": bs}).execute()
    log("kanal ayarlandi:", ch["id"])


if __name__ == "__main__":
    if "--kanal" in sys.argv:
        setup_channel()
    else:
        main()
