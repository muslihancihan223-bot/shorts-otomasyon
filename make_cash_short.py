# -*- coding: utf-8 -*-
"""
TaskCash Earn kanali: gunde bir Ingilizce Short.
Akis: siradaki metin (cash_scripts.json) -> satir satir edge-tts ses -> PIL ile yazi kareleri
      -> ffmpeg 1080x1920 -> YouTube'a planli yukleme -> yayina girince bot adiyla yorum.
Kural: abartili kazanc vaadi YOK. Metinler botun gercekte yaptigini anlatir.
Not: Shorts aciklama/yorum linkleri tiklanamaz; bu yuzden videoda bot adi soylenir/yazilir.
Ortam: REFRESH_TOKEN, CLIENT_ID, CLIENT_SECRET; DRY_RUN=1 ise yuklemez.
"""
import os
import sys
import json
import asyncio
import subprocess
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(ROOT, "out_cash")
os.makedirs(WORK, exist_ok=True)
STATE = os.path.join(ROOT, "state_cash.json")
SCRIPTS = os.path.join(ROOT, "cash_scripts.json")
DRY_RUN = os.environ.get("DRY_RUN", "").lower() in ("1", "true", "yes")

BOT = "taskcash_earn_bot"
BOT_LINK = "https://t.me/" + BOT
VOICE = "en-US-AndrewNeural"
PUBLISH_HOUR_UTC = 15          # Lagos 16:00, Delhi 20:30, Manila 23:00
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
W, H = 1080, 1920
GREEN = (22, 163, 74)
DARK = (6, 40, 24)
CTA = "Open Telegram and search: TaskCash Earn Bot."


def log(*a):
    print("[cash]", *a, flush=True)


def load_state():
    if os.path.exists(STATE):
        return json.load(open(STATE, encoding="utf-8"))
    return {"next": 0, "uploads": []}


def save_state(s):
    json.dump(s, open(STATE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def probe(path):
    return float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path]).decode().strip())


async def tts(text, mp3):
    """edge-tts ara sira 'NoAudioReceived' doner: 4 kez dene, sonra yedek sese gec."""
    import edge_tts
    last = None
    for voice in (VOICE, "en-US-ChristopherNeural"):
        for i in range(4):
            try:
                await edge_tts.Communicate(text, voice, rate="+6%").save(mp3)
                if os.path.exists(mp3) and os.path.getsize(mp3) > 2000:
                    return
            except Exception as e:
                last = e
                log("tts tekrar:", voice, i + 1, str(e)[:80])
            await asyncio.sleep(3 * (i + 1))
    raise last or RuntimeError("tts ses uretemedi")


def wrap(draw, text, font, maxw):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= maxw:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def frame(text, idx, total, path, big=False):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (W, H), DARK)
    d = ImageDraw.Draw(im)
    for y in range(H):                      # dikey gecis
        t = y / H
        d.line([(0, y), (W, y)], fill=(int(6 + 10 * t), int(40 + 70 * t), int(24 + 30 * t)))
    # ust: logo + ad
    d.ellipse((80, 150, 220, 290), fill=(255, 255, 255))
    d.text((150, 222), "$", font=ImageFont.truetype(FONT_B, 100), fill=GREEN, anchor="mm")
    d.text((250, 222), "TaskCash", font=ImageFont.truetype(FONT_B, 84), fill=(255, 255, 255), anchor="lm")
    # ilerleme cubugu
    seg = (W - 160 - (total - 1) * 12) / total
    for i in range(total):
        x0 = 80 + i * (seg + 12)
        d.rounded_rectangle((x0, 340, x0 + seg, 352), 6, fill=(255, 255, 255) if i <= idx else (60, 110, 80))
    # orta: metin
    size = 104 if big else 88
    font = ImageFont.truetype(FONT_B, size)
    lines = wrap(d, text, font, W - 180)
    while len(lines) > 7 and size > 60:
        size -= 6
        font = ImageFont.truetype(FONT_B, size)
        lines = wrap(d, text, font, W - 180)
    lh = int(size * 1.28)
    y = (H - len(lines) * lh) // 2 + 40
    for ln in lines:
        d.text((W // 2, y), ln, font=font, fill=(255, 255, 255), anchor="ma",
               stroke_width=4, stroke_fill=(0, 0, 0))
        y += lh
    # alt: bot adi (Shorts'ta link tiklanmadigi icin ekranda yazili)
    d.rounded_rectangle((90, 1560, W - 90, 1720), 36, fill=(255, 255, 255))
    d.text((W // 2, 1612), "Telegram", font=ImageFont.truetype(FONT_R, 44), fill=(70, 90, 80), anchor="mm")
    d.text((W // 2, 1672), "@" + BOT, font=ImageFont.truetype(FONT_B, 58), fill=GREEN, anchor="mm")
    im.save(path)


def build_video(script, out):
    lines = [script["hook"]] + script["lines"] + [CTA]
    segs = []
    for i, text in enumerate(lines):
        mp3 = os.path.join(WORK, f"a{i}.mp3")
        png = os.path.join(WORK, f"f{i}.png")
        asyncio.run(tts(text, mp3))
        dur = probe(mp3) + 0.35
        frame(text, i, len(lines), png, big=(i == 0))
        seg = os.path.join(WORK, f"s{i}.mp4")
        n = int(dur * 30)
        subprocess.check_call([
            "ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", png, "-i", mp3,
            "-filter_complex",
            f"[0:v]scale=1188:2112,zoompan=z='1.10-0.10*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            f":d={n}:s={W}x{H}:fps=30[v];[1:a]apad=pad_dur=0.35[a]",
            "-map", "[v]", "-map", "[a]", "-t", f"{dur:.2f}", "-r", "30", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "21", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2", seg])
        segs.append(seg)
    lst = os.path.join(WORK, "list.txt")
    open(lst, "w").write("".join(f"file '{s}'\n" for s in segs))
    subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                           "-c", "copy", "-movflags", "+faststart", out])
    return probe(out)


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


def upload(path, script, slot):
    from googleapiclient.http import MediaFileUpload
    yt = yt_client()
    title = (script["title"] + " #shorts")[:100]
    desc = (f"TaskCash is a free Telegram bot that pays small rewards in USDT for simple tasks.\n\n"
            f"How to start: open Telegram and search for @{BOT} (TaskCash Earn Bot), then tap Start.\n"
            f"Link: {BOT_LINK}\n\n"
            "What it is: a daily bonus, short ads, offers and surveys (rolling out), and 10% of what your "
            "invited friends earn. Withdraw from $2 in USDT.\n"
            "What it is not: a job or a way to get rich. Rewards are small and depend on your country "
            "and how active you are.\n\n"
            "#shorts #telegram #telegrambot #usdt #sidehustle #earnonline")
    body = {"snippet": {"title": title, "description": desc, "categoryId": "26",
                        "tags": ["telegram bot", "earn usdt", "telegram earning bot", "side income",
                                 "TaskCash", "earn online"],
                        "defaultLanguage": "en", "defaultAudioLanguage": "en"},
            "status": {"privacyStatus": "private", "publishAt": slot.strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "selfDeclaredMadeForKids": False}}
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(path, mimetype="video/mp4", resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    log("yuklendi:", "https://youtube.com/shorts/" + resp["id"], "yayin:", body["status"]["publishAt"])
    return resp["id"]


def post_comments(state):
    """Yayina girmis videolara kanal hesabindan bot adini yorum olarak yazar."""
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
                        "textOriginal": (f"Start here: open Telegram and search @{BOT} (TaskCash Earn Bot). "
                                         f"{BOT_LINK} - the clickable link is also on our channel page.")}}}}).execute()
                u["commented"] = True
                log("yorum:", u["id"])
            except Exception as e:
                log("yorum olmadi:", u["id"], str(e)[:160])
    except Exception as e:
        log("yorum adimi atlandi:", str(e)[:160])


def banner(path):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (2560, 1440), DARK)
    d = ImageDraw.Draw(im)
    for y in range(1440):
        t = y / 1440
        d.line([(0, y), (2560, y)], fill=(int(6 + 10 * t), int(40 + 70 * t), int(24 + 30 * t)))
    d.ellipse((760, 610, 920, 770), fill=(255, 255, 255))
    d.text((840, 692), "$", font=ImageFont.truetype(FONT_B, 116), fill=GREEN, anchor="mm")
    d.text((960, 692), "TaskCash", font=ImageFont.truetype(FONT_B, 130), fill=(255, 255, 255), anchor="lm")
    d.text((1280, 830), "Small USDT rewards for simple tasks on Telegram", font=ImageFont.truetype(FONT_R, 48),
           fill=(220, 240, 228), anchor="mm")
    d.text((1280, 905), "@" + BOT, font=ImageFont.truetype(FONT_B, 54), fill=(134, 239, 172), anchor="mm")
    im.save(path)


def setup_channel():
    from googleapiclient.http import MediaFileUpload
    yt = yt_client()
    ch = yt.channels().list(part="brandingSettings,snippet", mine=True).execute()["items"][0]
    log("kanal:", ch["id"], ch["snippet"]["title"])
    bpath = os.path.join(WORK, "banner.png")
    banner(bpath)
    url = yt.channelBanners().insert(media_body=MediaFileUpload(bpath, mimetype="image/png")).execute()["url"]
    bs = ch.get("brandingSettings", {})
    bs.setdefault("channel", {})
    bs["channel"]["description"] = (
        "TaskCash is a free Telegram bot that pays small rewards in USDT for simple tasks: a daily bonus, "
        "short ads, offers and surveys, plus 10% of what your invited friends earn.\n\n"
        "One short video a day on how it works, honest numbers, and tips to reach your first withdrawal.\n\n"
        f"Start: open Telegram and search @{BOT}\n{BOT_LINK}\n\n"
        "This is pocket money, not a job. Rewards are small and vary by country and activity.")
    bs["channel"]["keywords"] = ('"telegram bot" "earn usdt" "telegram earning bot" "side income" '
                                 '"earn online" TaskCash')
    bs["channel"]["defaultLanguage"] = "en"
    bs.setdefault("image", {})["bannerExternalUrl"] = url
    yt.channels().update(part="brandingSettings", body={"id": ch["id"], "brandingSettings": bs}).execute()
    log("kanal ayarlandi")


def main():
    state = load_state()
    post_comments(state)
    save_state(state)
    pending = [u for u in state.get("uploads", [])
               if datetime.strptime(u["publish_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
               > datetime.now(timezone.utc)]
    if len(pending) >= 2 and not DRY_RUN:
        log("kuyrukta", len(pending), "video var, yeni uretim yok")
        return
    scripts = json.load(open(SCRIPTS, encoding="utf-8"))
    script = scripts[state["next"] % len(scripts)]
    log("metin:", state["next"], script["title"])
    out = os.path.join(WORK, "short.mp4")
    length = build_video(script, out)
    log(f"video hazir: {length:.1f} sn")
    if length > 58:
        sys.exit("video 58 saniyeden uzun, metni kisalt")
    if DRY_RUN:
        log("deneme: yukleme yok")
        return
    slot = next_slot(state)
    vid = upload(out, script, slot)
    state["uploads"] = (state["uploads"] + [{"id": vid, "n": state["next"], "title": script["title"],
                                             "publish_at": slot.strftime("%Y-%m-%dT%H:%M:%SZ")}])[-90:]
    state["next"] += 1
    save_state(state)


if __name__ == "__main__":
    if "--kanal" in sys.argv:
        setup_channel()
    else:
        main()
