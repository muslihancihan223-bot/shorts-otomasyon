"""
Kanal yonetimi (GitHub Actions'ta 'Kanal Yonetimi' workflow'u ile calisir).

Komutlar:
  rapor                      -> tum videolar + son 28 gun istatistikleri, ulke ve trafik kaynaklari
  guncelle  VERI=[{"id": "...", "title": "...", "description": "...", "privacy": "public|private|unlisted"}]
  sil       VERI=["videoId", ...]
  durum     VERI=["videoId", ...]   (salt okuma: yukleme/isleme/red durumu)
  kanal_bilgi VERI={"description": "...", "keywords": "kelime \"iki kelime\"", "country": "US", "defaultLanguage": "en"}
"""
import json, os, sys
from datetime import date, timedelta
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

creds = Credentials(None, refresh_token=os.environ["REFRESH_TOKEN"],
                    client_id=os.environ["CLIENT_ID"], client_secret=os.environ["CLIENT_SECRET"],
                    token_uri="https://oauth2.googleapis.com/token")
yt = build("youtube", "v3", credentials=creds)

def out(text=""):
    print(text)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(text + "\n")

def all_videos():
    ch = yt.channels().list(part="snippet,statistics,contentDetails", mine=True).execute()["items"][0]
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, token = [], None
    while True:
        r = yt.playlistItems().list(part="contentDetails", playlistId=uploads,
                                    maxResults=50, pageToken=token).execute()
        ids += [i["contentDetails"]["videoId"] for i in r["items"]]
        token = r.get("nextPageToken")
        if not token:
            break
    vids = []
    for k in range(0, len(ids), 50):
        r = yt.videos().list(part="snippet,statistics,status,contentDetails",
                             id=",".join(ids[k:k+50])).execute()
        vids += r["items"]
    return ch, vids

def rapor():
    ch, vids = all_videos()
    s = ch["statistics"]
    out("## Kanal: %s | abone: %s | video: %s | toplam izlenme: %s" % (
        ch["snippet"]["title"], s.get("subscriberCount"), s.get("videoCount"), s.get("viewCount")))
    try:
        b = yt.channels().list(part="brandingSettings", mine=True).execute()["items"][0]["brandingSettings"]
        out("adres: %s | banner: %s" % (ch["snippet"].get("customUrl"),
            "var" if (b.get("image") or {}).get("bannerExternalUrl") else "yok"))
    except Exception as e:
        out("marka bilgisi okunamadi: %s" % e)
    try:
        st = yt.channels().list(part="status", mine=True).execute()["items"][0]["status"]
        out("uzun video izni: %s | para kazanma uygunlugu: %s" % (
            st.get("longUploadsStatus"), st.get("madeForKids") is False and "yetiskin kitle" or st.get("madeForKids")))
    except Exception as e:
        out("kanal durumu okunamadi: %s" % e)
    out("\n### Videolar (yeniden eskiye)")
    out("| tarih | durum | izl | beğeni | yorum | süre | başlık | id |\n|---|---|---|---|---|---|---|---|")
    for v in sorted(vids, key=lambda v: v["snippet"]["publishedAt"], reverse=True):
        st, sn, stt = v["statistics"], v["snippet"], v["status"]
        durum = stt["privacyStatus"] + (" (plan %s)" % stt["publishAt"] if stt.get("publishAt") else "")
        out("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            sn["publishedAt"][:10], durum, st.get("viewCount", 0), st.get("likeCount", 0),
            st.get("commentCount", 0), v["contentDetails"]["duration"], sn["title"][:60], v["id"]))

    try:
        ya = build("youtubeAnalytics", "v2", credentials=creds)
        days = int(os.environ.get("GUN") or 28)
        end = date.today(); start = end - timedelta(days=days)
        q = dict(ids="channel==MINE", startDate=str(start), endDate=str(end))
        def table(title, **kw):
            r = ya.reports().query(**q, **kw).execute()
            cols = [c["name"] for c in r.get("columnHeaders", [])]
            out("\n### " + title)
            out("| " + " | ".join(cols) + " |\n|" + "---|" * len(cols))
            for row in r.get("rows", []):
                out("| " + " | ".join(str(x) for x in row) + " |")
        table("Video bazli (%d gun)" % days, dimensions="video",
              metrics="views,engagedViews,estimatedMinutesWatched,averageViewPercentage,averageViewDuration,likes,subscribersGained",
              sort="-views", maxResults=50)
        table("Ulkeler (%d gun)" % days, dimensions="country", metrics="views,engagedViews", sort="-views", maxResults=15)
        table("Trafik kaynaklari (%d gun)" % days, dimensions="insightTrafficSourceType",
              metrics="views", sort="-views")
        table("Yas/cinsiyet (%d gun)" % days, dimensions="ageGroup,gender", metrics="viewerPercentage")
    except Exception as e:
        out("\n**Analytics okunamadi:** %s" % e)
    try:
        para_kazanma(int(s.get("subscriberCount") or 0))
    except Exception as e:
        out("\n**Para kazanma takibi okunamadi:** %s" % e)


# YouTube Partner Program esikleri (Tubefilter, 10 Agustos 2026). 1 Subat 2027'den itibaren yeni basvurularda
# izlenme saati ve Shorts esikleri ikiye katlaniyor; fan destegi (uyelik, Super Thanks) esigi degismiyor.
ESIKLER = [("Fan destegi", 500, 3000, 3_000_000),
           ("YPP (1 Subat 2027'ye kadar)", 1000, 4000, 10_000_000),
           ("YPP (1 Subat 2027'den sonra)", 1000, 8000, 20_000_000)]


def para_kazanma(abone):
    """Haftalik raporun para kazanma bolumu: son 365 gun uzun video izlenme saati, son 90 gun Shorts izlenmesi."""
    ya = build("youtubeAnalytics", "v2", credentials=creds)
    end = date.today()

    def tur_bazli(gun, metric):
        r = ya.reports().query(ids="channel==MINE", startDate=str(end - timedelta(days=gun)), endDate=str(end),
                               dimensions="creatorContentType", metrics=metric).execute()
        return {row[0]: row[1] for row in r.get("rows", [])}

    dk = tur_bazli(365, "estimatedMinutesWatched")
    izl = tur_bazli(90, "views")
    uzun_saat = dk.get("videoOnDemand", dk.get("VIDEO_ON_DEMAND", 0)) / 60.0
    shorts_saat = dk.get("shorts", dk.get("SHORTS", 0)) / 60.0
    shorts_90 = izl.get("shorts", izl.get("SHORTS", 0))
    toplam_saat = sum(dk.values()) / 60.0
    out("\n### Para kazanma takibi")
    out("abone: %d | uzun video izlenme saati (365 gun): %.1f | Shorts izlenme saati (365 gun, YPP'de sayilmaz): %.1f"
        " | uzun videonun toplam saatteki payi: %%%.0f | Shorts izlenmesi (90 gun): %d" % (
            abone, uzun_saat, shorts_saat, 100 * uzun_saat / toplam_saat if toplam_saat else 0, shorts_90))
    out("ham tur dagilimi (dk, 365 gun): %s" % dk)
    out("| esik | abone | uzun video saati | ya da Shorts izlenmesi (90 gun) |\n|---|---|---|---|")
    for ad, a, h, v in ESIKLER:
        out("| %s | %d/%d (%%%.0f) | %.0f/%d (%%%.1f) | %d/%d (%%%.2f) |" % (
            ad, abone, a, 100 * abone / a, uzun_saat, h, 100 * uzun_saat / h, shorts_90, v, 100 * shorts_90 / v))

def guncelle(items):
    for it in items:
        v = yt.videos().list(part="snippet,status", id=it["id"]).execute()["items"][0]
        sn, st = v["snippet"], v["status"]
        body = {"id": it["id"],
                "snippet": {"title": it.get("title", sn["title"]),
                            "description": it.get("description", sn.get("description", "")),
                            "tags": it.get("tags", sn.get("tags", [])),
                            "categoryId": sn["categoryId"]}}
        parts = "snippet"
        if "privacy" in it:
            body["status"] = {"privacyStatus": it["privacy"],
                              "selfDeclaredMadeForKids": st.get("selfDeclaredMadeForKids", False)}
            parts += ",status"
        yt.videos().update(part=parts, body=body).execute()
        out("guncellendi: %s" % it["id"])

def kanal_bilgi(info):
    ch = yt.channels().list(part="brandingSettings", mine=True).execute()["items"][0]
    channel = ch.get("brandingSettings", {}).get("channel", {})
    for k in ("description", "keywords", "country", "defaultLanguage"):
        if k in info:
            channel[k] = info[k]
    yt.channels().update(part="brandingSettings",
                         body={"id": ch["id"], "brandingSettings": {"channel": channel}}).execute()
    out("kanal bilgisi guncellendi: %s" % ", ".join(k for k in info))

def banner(info):
    from googleapiclient.http import MediaFileUpload
    media = MediaFileUpload(info["path"], mimetype="image/png", resumable=False)
    url = yt.channelBanners().insert(media_body=media).execute()["url"]
    ch = yt.channels().list(part="brandingSettings", mine=True).execute()["items"][0]
    branding = ch.get("brandingSettings", {})
    branding.setdefault("image", {})["bannerExternalUrl"] = url
    yt.channels().update(part="brandingSettings",
                         body={"id": ch["id"], "brandingSettings": branding}).execute()
    out("banner yuklendi")

def aciklama(ids):
    for v in yt.videos().list(part="snippet", id=",".join(ids)).execute().get("items", []):
        out("### %s\n%s\n" % (v["snippet"]["title"], v["snippet"]["description"]))

def kapak(info):
    from googleapiclient.http import MediaFileUpload
    yt.thumbnails().set(videoId=info["id"], media_body=MediaFileUpload(info["path"], mimetype="image/jpeg")).execute()
    out("kapak yuklendi: %s" % info["id"])

def durum(ids):
    """Salt okuma: videonun yukleme/isleme/red durumu (uploads listesinde gorunmeyenler icin)."""
    ch = yt.channels().list(part="snippet,status", mine=True).execute()["items"][0]
    out("kanal: %s | uzun video (>15 dk) izni: %s" % (ch["snippet"]["title"], ch["status"].get("longUploadsStatus")))
    r = yt.videos().list(part="snippet,status,processingDetails,contentDetails", id=",".join(ids)).execute()
    found = {v["id"]: v for v in r.get("items", [])}
    for i in ids:
        v = found.get(i)
        if not v:
            out("%s: bu kanalda bulunamadi (silinmis, reddedilmis ya da baska kanalda)" % i)
            continue
        st, pd = v["status"], v.get("processingDetails", {})
        out("%s | %s | upload=%s red=%s hata=%s | gizlilik=%s plan=%s | isleme=%s | sure=%s" % (
            i, v["snippet"]["title"][:60], st.get("uploadStatus"), st.get("rejectionReason"),
            st.get("failureReason"), st.get("privacyStatus"), st.get("publishAt"),
            pd.get("processingStatus"), v["contentDetails"].get("duration")))

def sil(ids):
    for i in ids:
        yt.videos().delete(id=i).execute()
        out("silindi: %s" % i)

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "rapor"
    data = json.loads(os.environ.get("VERI") or "[]")
    {"rapor": lambda: rapor(), "guncelle": lambda: guncelle(data), "sil": lambda: sil(data),
     "kanal_bilgi": lambda: kanal_bilgi(data), "banner": lambda: banner(data),
     "aciklama": lambda: aciklama(data), "durum": lambda: durum(data),
     "kapak": lambda: kapak(data)}[cmd]()
