"""
Bu script SADECE BIR KEZ kendi bilgisayarinda calistirilir.
YouTube hesabina giris yapip GitHub'a koyacagimiz REFRESH_TOKEN'i uretir.

Kullanim:
  pip install google-auth-oauthlib
  python get_token.py
"""

from google_auth_oauthlib.flow import InstalledAppFlow

print("Google Cloud'daki OAuth istemci bilgilerini gir.")
client_id = input("Client ID: ").strip()
client_secret = input("Client Secret: ").strip()

config = {
    "installed": {
        "client_id": client_id,
        "client_secret": client_secret,
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
        "redirect_uris": ["http://localhost"],
    }
}

# Tam kanal yonetimi: yukleme, duzenleme, gizleme/silme + istatistik okuma
SCOPES = [
    "https://www.googleapis.com/auth/youtube",
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]
flow = InstalledAppFlow.from_client_config(config, scopes=SCOPES)
creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")

print("\n" + "=" * 60)
print("REFRESH TOKEN (bunu GitHub Secrets'a REFRESH_TOKEN olarak ekle):")
print(creds.refresh_token)
print("=" * 60)
