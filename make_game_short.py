# -*- coding: utf-8 -*-
"""
Yörünge oyun Shorts'u (haftalik).
Akis:
  1) Oyunun yerel kopyasi reklam/sayac KAPALI acilir (bot trafigi Adsterra'ya/GoatCounter'a gitmez).
  2) Basit bir bot oyunu oynar; Playwright ekrani 1080x1920 kaydeder.
  3) ffmpeg: ust yazi (meydan okuma), sonda 3 sn "link aciklamada" karti, hafif muzik.
  4) YouTube'a yuklenir; aciklamanin ilk satiri oyun linki (?src=yt-<kanal>, sayacta ayri gorunur).
Ortam: CHANNEL=en|tr, GAME_HTML=oyunun index.html yolu, DRY_RUN=1 ise yuklemez.
"""
import os
import re
import sys
import json
import random
import subprocess
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(ROOT, "out")
os.makedirs(WORK, exist_ok=True)

CHANNEL = (os.environ.get("CHANNEL") or "tr").strip().lower()
DRY_RUN = os.environ.get("DRY_RUN", "").lower() in ("1", "true", "yes")
GAME_HTML = os.environ.get("GAME_HTML") or os.path.join(ROOT, "game", "index.html")
GAME_URL = "https://muslihancihan223-bot.github.io/yorunge/?src=yt-" + CHANNEL

TEXT = {
    "tr": {
        "hook1": "BU REKORU", "hook2": "GEÇEBİLİR MİSİN?",
        "end1": "Ücretsiz oyna",
        "end2": "Link açıklamada",
        "title": "Bu rekoru geçebilir misin? {score} puan 🔵",
        "desc": ("▶ Ücretsiz oyna (indirme yok): {url}\n\n"
                 "Yörünge: tek dokunuşla yön değiştir, kırmızı ışınlardan kaç, altın orbları topla. "
                 "Skorunu yorumlara yaz!\n\n{tags}"),
        "tags": ["#shorts", "#oyun", "#refleks", "#mobiloyun", "#yörünge"],
        "tz": "Europe/Istanbul", "lang": "tr",
    },
    "en": {
        "hook1": "CAN YOU BEAT", "hook2": "THIS SCORE?",
        "end1": "Play free",
        "end2": "Link in description",
        "title": "Can you beat {score}? 🔵 One-tap reflex game",
        "desc": ("▶ Play free in your browser (no download): {url}\n\n"
                 "Yorunge: tap to flip your orbit, dodge the red beams, grab the gold orbs. "
                 "Drop your score in the comments!\n\n{tags}"),
        "tags": ["#shorts", "#game", "#reflex", "#hypercasual", "#browsergame"],
        "tz": "America/New_York", "lang": "en",
    },
}[CHANNEL]

# Ana Shorts'un yayin saatlerine (en 13/20 NY, tr 20 IST) denk gelmesin
PUBLISH_WEEKDAY = 5      # cumartesi
PUBLISH_HOUR = 15


def log(*a):
    print("[oyun]", *a, flush=True)


def summary(text):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(text + "\n")


# ---------------------------------------------------------------- 1) oyunun temiz kopyasi
def clean_game():
    html = open(GAME_HTML, encoding="utf-8").read()
    for key in ("adsenseClient", "adsterraBannerKey", "goatcounterCode"):
        html = re.sub(r'(%s:\s*)"[^"]*"' % key, r'\1""', html)
    # kayitta alt yazi/gizlilik linki gorunmesin
    html = html.replace('<div class="foot">', '<div class="foot" style="display:none">')
    path = os.path.join(WORK, "game_rec.html")
    open(path, "w", encoding="utf-8").write(html)
    return path


# ---------------------------------------------------------------- 2) bot + kayit
BOT_JS = r"""
(target) => {
  const TAU = Math.PI * 2;
  const tap = () => window.dispatchEvent(new PointerEvent('pointerdown', {bubbles: true}));
  const fwd = (from, to, dir) => { let d = (to - from) * dir; d = ((d % TAU) + TAU) % TAU; return d; };
  let lastTap = 0;
  const danger = (dir) => {
    let worst = 0;
    for (const b of S.beams) {
      const d = fwd(S.angle, b.a, dir);
      if (d > 1.6) continue;
      const t = d / S.speed;
      const on = b.warn > 0 ? b.warn : 0, off = (b.warn > 0 ? b.warn : 0) + b.live;
      if (t > on - 0.18 && t < off + 0.18) worst = Math.max(worst, 2 - d);
    }
    return worst;
  };
  const orbGain = (dir) => {
    let best = 0;
    for (const o of S.orbs) { const d = fwd(S.angle, o.a, dir); if (d < 2.5) best = Math.max(best, 2.5 - d); }
    return best;
  };
  window.__bot = setInterval(() => {
    if (S.state !== 'play') return;
    if (S.score >= target) return;           // hedef skora gelince birakir, oyun dogal biter
    const now = performance.now();
    if (now - lastTap < 260) return;
    const cur = S.dir, here = danger(cur), there = danger(-cur);
    let flip = false;
    if (here > 0 && there < here) flip = true;
    else if (here === 0 && there === 0 && orbGain(-cur) > orbGain(cur) + 0.8 && Math.random() < 0.25) flip = true;
    if (flip) { tap(); lastTap = now; }
  }, 30);
}
"""


def record(game_path, attempt):
    from playwright.sync_api import sync_playwright
    vid_dir = os.path.join(WORK, "rec%d" % attempt)
    os.makedirs(vid_dir, exist_ok=True)
    target = random.randint(90, 170)
    with sync_playwright() as p:
        br = p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
        ctx = br.new_context(viewport={"width": 540, "height": 960}, device_scale_factor=1,
                             locale="tr-TR" if CHANNEL == "tr" else "en-US",
                             record_video_dir=vid_dir, record_video_size={"width": 540, "height": 960})
        page = ctx.new_page()
        import time
        t0 = time.time()
        page.goto("file://" + game_path)
        page.wait_for_timeout(1500)
        t_start = time.time() - t0 - 0.4          # menunun son anlari da gorunsun
        page.click("#playBtn")
        page.evaluate(BOT_JS, target)
        end = None
        for _ in range(600):                      # en fazla ~55 sn oyun
            page.wait_for_timeout(100)
            st = page.evaluate("S.state")
            if st == "over":
                page.wait_for_timeout(2300)       # skor ekrani gorunsun
                end = time.time() - t0
                break
            if time.time() - t0 - t_start > 50:
                break
        score = page.evaluate("S.score")
        if end is None:                           # sure doldu: bot birakir, kisa surede biter
            page.evaluate("clearInterval(window.__bot)")
            page.wait_for_selector("#over:not(.hidden)", timeout=20000)
            page.wait_for_timeout(2300)
            end = time.time() - t0
            score = page.evaluate("S.score")
        ctx.close()
        br.close()
    webm = [f for f in os.listdir(vid_dir) if f.endswith(".webm")][0]
    return os.path.join(vid_dir, webm), t_start, end, score


# ---------------------------------------------------------------- 3) kurgu
def font():
    for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(f):
            return f
    return subprocess.check_output(["fc-match", "-f", "%{file}", "DejaVu Sans:bold"]).decode()


def edit(webm, t_start, t_end, out_mp4):
    fnt = font()
    files = {}
    for k in ("hook1", "hook2", "end1", "end2"):
        files[k] = os.path.join(WORK, k + ".txt")
        open(files[k], "w", encoding="utf-8").write(TEXT[k])
    dur = t_end - t_start
    end_card = 3.0
    total = dur + end_card
    dt = lambda name, size, y, extra="": (
        "drawtext=fontfile='%s':textfile='%s':fontsize=%d:fontcolor=white:x=(w-text_w)/2:y=%s:"
        "box=1:boxcolor=0x07071a@0.6:boxborderw=26%s" % (fnt, files[name], size, y, extra))
    vf = ",".join([
        "fps=30", "scale=1080:1920:flags=lanczos",
        "tpad=stop_mode=clone:stop_duration=%.2f" % end_card,
        dt("hook1", 84, "240", ":enable='lt(t,%.2f)'" % dur),
        dt("hook2", 84, "360", ":enable='lt(t,%.2f)':fontcolor=0xffd23d" % dur),
        "drawbox=enable='gte(t,%.2f)':x=0:y=0:w=iw:h=ih:color=0x07071a@0.55:t=fill" % dur,
        dt("end1", 96, "h*0.40", ":enable='gte(t,%.2f)'" % dur),
        dt("end2", 64, "h*0.52", ":enable='gte(t,%.2f)':fontcolor=0xffd23d" % dur),
    ])
    # hafif, telifsiz sentez muzik (arpej + bas), yavasca acilip kapanir
    music = ("aevalsrc='0.05*sin(2*PI*t*(330*pow(2,floor(mod(t*4,4))*3/12)))"
             "+0.04*sin(2*PI*t*(82.5*pow(2,floor(mod(t/2,4))*5/12)))':s=44100:d=%.2f" % total)
    subprocess.check_call([
        "ffmpeg", "-y", "-loglevel", "error",
        "-ss", "%.2f" % t_start, "-t", "%.2f" % dur, "-i", webm,
        "-f", "lavfi", "-i", music,
        "-filter_complex", "[0:v]%s[v];[1:a]afade=t=in:d=0.6,afade=t=out:st=%.2f:d=1.5[a]" % (vf, total - 1.5),
        "-map", "[v]", "-map", "[a]", "-t", "%.2f" % total,
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out_mp4])
    return total


# ---------------------------------------------------------------- 4) yukleme
def next_slot():
    tz = ZoneInfo(TEXT["tz"])
    now = datetime.now(tz)
    day = now.date()
    for i in range(8):
        d = day + timedelta(days=i)
        slot = datetime(d.year, d.month, d.day, PUBLISH_HOUR, tzinfo=tz)
        if d.weekday() == PUBLISH_WEEKDAY and slot > now + timedelta(minutes=30):
            return slot.astimezone(timezone.utc)
    return (now + timedelta(hours=2)).astimezone(timezone.utc)


def upload(mp4, title, desc, tags, slot):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    creds = Credentials(None, refresh_token=os.environ["REFRESH_TOKEN"], client_id=os.environ["CLIENT_ID"],
                        client_secret=os.environ["CLIENT_SECRET"], token_uri="https://oauth2.googleapis.com/token")
    yt = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {"title": title[:100], "description": desc, "tags": [t.lstrip("#") for t in tags],
                    "categoryId": "20", "defaultLanguage": TEXT["lang"], "defaultAudioLanguage": TEXT["lang"]},
        "status": {"privacyStatus": "private", "publishAt": slot.strftime("%Y-%m-%dT%H:%M:%SZ"),
                   "selfDeclaredMadeForKids": False, "containsSyntheticMedia": False},
    }
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(mp4, mimetype="video/mp4", resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return resp["id"]


def main():
    game = clean_game()
    best = None
    for attempt in range(3):
        webm, t0, t1, score = record(game, attempt)
        log("deneme %d: skor %d, %.1f sn" % (attempt + 1, score, t1 - t0))
        if best is None or score > best[3]:
            best = (webm, t0, t1, score)
        if score >= 60 and 15 <= t1 - t0 <= 55:
            break
    webm, t0, t1, score = best
    mp4 = os.path.join(WORK, "final.mp4")
    total = edit(webm, t0, t1, mp4)
    log("video hazir: %.1f sn, skor %d" % (total, score))
    title = TEXT["title"].format(score=score) + " #shorts"
    desc = TEXT["desc"].format(url=GAME_URL, tags=" ".join(TEXT["tags"]))
    if DRY_RUN:
        log("DENEME MODU, yuklenmedi |", title)
        summary("### Oyun Short'u hazir (deneme)\n**%s**\n\n%s" % (title, desc))
        return
    slot = next_slot()
    vid = upload(mp4, title, desc, TEXT["tags"], slot)
    log("yuklendi: https://youtube.com/shorts/%s | yayin %s" % (vid, slot.isoformat()))
    summary("### Oyun Short'u yuklendi\n[%s](https://youtube.com/shorts/%s) — yayin: %s UTC"
            % (title, vid, slot.strftime("%Y-%m-%d %H:%M")))


if __name__ == "__main__":
    main()
