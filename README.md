# Shorts Otomasyon

Tam otomatik YouTube Shorts uretim sistemi.

**Akis:** facts.json -> edge-tts seslendirme -> Pexels arkaplan -> ffmpeg render -> YouTube upload

**Zamanlama:** Her gun 14:00 ve 20:00 (TR) — `.github/workflows/daily.yml`

**Gerekli Secrets (Settings -> Secrets and variables -> Actions):**
- `CLIENT_ID` — Google OAuth istemci kimligi
- `CLIENT_SECRET` — Google OAuth istemci sirri
- `REFRESH_TOKEN` — `get_token.py` ile uretilir
- `PEXELS_API_KEY` — pexels.com/api adresinden ucretsiz

**Manuel test:** Actions sekmesi -> "Gunluk Shorts Uret ve Yukle" -> Run workflow
