# Bilge AI - Shorts Otomasyon

Tam otomatik YouTube Shorts uretim sistemi.

**Akis:** Genel kultur konusu -> Wikipedia kaynagi -> Claude senaryo, SVG illustrasyon ve kontrol -> edge-tts -> ffmpeg render -> YouTube upload

**Zamanlama:** Videolar saatler oncesinden uretilir ve YouTube'da her gun 13:00 ve 20:00 (New York) yayinlanacak sekilde zamanlanir (kisin 21:00 ve 04:00 TR) — `PUBLISH_HOURS` (`make_video.py`), uretim saatleri `.github/workflows/daily.yml`

**Gerekli Secrets (Settings -> Secrets and variables -> Actions):**
- `CLIENT_ID` — Google OAuth istemci kimligi
- `CLIENT_SECRET` — Google OAuth istemci sirri
- `REFRESH_TOKEN` — `get_token.py` ile uretilir
- `PEXELS_API_KEY` — pexels.com/api adresinden ucretsiz
- `ANTHROPIC_API_KEY` — senaryo ve kalite kontrolu
- `GEMINI_API_KEY` — Claude yanit vermezse yedek

**Manuel test:** Actions sekmesi -> "Gunluk Shorts Uret ve Yukle" -> Run workflow (yuklemeden denemek icin `dry_run` secilir)

## Yörünge oyun Shorts'u (haftalık)
`make_game_short.py` + `.github/workflows/yorunge.yml`: her cuma bir bot Yörünge'yi oynar, kayıt
1080x1920 Short'a çevrilir ve her iki kanala cumartesi 15:00'e (kanal saatiyle) zamanlanır.
Açıklamadaki link `?src=yt-tr` / `?src=yt-en` ile GoatCounter'da ayrı sayılır. Kayıt, oyunun reklam ve
sayaç kodları kapalı yerel kopyasıyla yapılır (bot trafiği Adsterra'ya gitmez).
