#!/usr/bin/env python3
"""HemenOyna uygulamasinin oyunlarini toplar: site reposundaki Originals + ISGAL ve yorunge reposundaki Yorunge.
Uygulama kopyasindan web reklamlarini (Adsterra), sayaci (GoatCounter) ve 3.000+ oyun linklerini cikarir,
AdMob koprusunu (ho-app.js) ekler. Cikti: app/src/main/assets/ (WebView buradan sunar).

Kullanim: python3 araclar/oyunlari_topla.py SITE_KLASORU YORUNGE_KLASORU
"""
import os
import re
import shutil
import sys

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(KOK, "web")
HEDEF = os.path.join(KOK, "app", "src", "main", "assets")
ORIJINAL = ["tugla-kir", "kule", "serit-yarisi", "kanat", "mayin-tarlasi", "hafiza", "kivrim-io",
            "blok-patlat", "renk-tupu", "birlestir"]
KOPRU = '<script src="/ho-app.js"></script>'


def oku(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def yaz(p, s):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(s)


def ortak_temizle(s):
    s = re.sub(r'<script[^>]*gc\.zgo\.at[^>]*></script>', "", s)
    s = re.sub(r'<link rel="manifest"[^>]*>', "", s)
    s = re.sub(r'<link rel="apple-touch-icon"[^>]*>', "", s)
    s = s.replace("<head>", "<head>" + KOPRU, 1)
    if KOPRU not in s:
        raise SystemExit("ho-app.js eklenemedi")
    return s


def degistir(s, eski, yeni, ad):
    if eski not in s:
        raise SystemExit("Beklenen kod bulunamadi (%s): %r" % (ad, eski[:70]))
    return s.replace(eski, yeni)


def main(site, yorunge):
    if os.path.isdir(HEDEF):
        shutil.rmtree(HEDEF)
    os.makedirs(HEDEF)
    # Uygulamanin kendi sayfalari
    for kok, _, dosyalar in os.walk(WEB):
        for d in dosyalar:
            k = os.path.join(kok, d)
            h = os.path.join(HEDEF, os.path.relpath(k, WEB))
            os.makedirs(os.path.dirname(h), exist_ok=True)
            if d.endswith(".html"):
                yaz(h, ortak_temizle(oku(k)))
            else:
                shutil.copy(k, h)

    # Originals ortak dosyalari
    og = oku(os.path.join(site, "originals", "og.js"))
    og = degistir(og, """'<a href="/originals/' + (tr ? "" : "?lang=en") + '" class="og-back">""",
                  """'<a href="/' + (tr ? "" : "?lang=en") + '" class="og-back">""", "og.js geri")
    og = degistir(og, """'</a><b>' + title + '</b><a class="og-home" href="/' + (tr ? "" : "en/") + '">""",
                  """'</a><b>' + title + '</b><a class="og-home" href="/' + (tr ? "" : "?lang=en") + '">""", "og.js ana")
    og += ("\n/* Uygulama: oyundan menuye donuste gecis reklami firsati */\n"
           "document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('.og-back,.og-home');"
           "if(a&&window.HOApp)HOApp.gecis()},true);\n")
    yaz(os.path.join(HEDEF, "originals", "og.js"), og)
    css = oku(os.path.join(site, "originals", "og.css"))
    css += "\n/* Uygulama: ust bar baslat/bitti ekraninin ustunde kalsin, oyundan cikilabilsin */\n.og-bar{position:relative;z-index:60}\n"
    yaz(os.path.join(HEDEF, "originals", "og.css"), css)
    arc = oku(os.path.join(site, "originals", "arcade.js"))
    arc = degistir(arc, 'btn.textContent = OG.t("Tekrar oyna", "Play again"); over.classList.add("on");',
                   'btn.textContent = OG.t("Tekrar oyna", "Play again"); over.classList.add("on");\n'
                   '      if (window.HOApp) setTimeout(function () { HOApp.gecis(); }, 700);', "arcade.js bitis")
    yaz(os.path.join(HEDEF, "originals", "arcade.js"), arc)
    yaz(os.path.join(HEDEF, "originals", "index.html"),
        '<!DOCTYPE html><meta charset="utf-8"><script>location.replace("/"+location.search)</script>')

    for ad in ORIJINAL:
        k = os.path.join(site, "originals", ad)
        s = ortak_temizle(oku(os.path.join(k, "index.html")))
        if "bauval" in s or "adsterra" in s.lower():
            raise SystemExit("Web reklami kaldi: " + ad)
        yaz(os.path.join(HEDEF, "originals", ad, "index.html"), s)
        shutil.copy(os.path.join(k, "kapak.jpg"), os.path.join(HEDEF, "originals", ad, "kapak.jpg"))

    # ISGAL
    s = ortak_temizle(oku(os.path.join(site, "isgal", "index.html")))
    s = re.sub(r'<script>atOptions=.*?</script><script src="https://bauval\.org/[^"]+"></script>', "", s)
    s = s.replace('<a class="chip" id="more" href="https://hemen-oyna.com/">', '<a class="chip" id="more" href="/" style="display:none">')
    s = s.replace('<a id="more2" href="https://hemen-oyna.com/">', '<a id="more2" href="/" style="display:none">')
    if "bauval" in s:
        raise SystemExit("ISGAL'de web reklami kaldi")
    yaz(os.path.join(HEDEF, "isgal", "index.html"), s)
    from PIL import Image   # kapaklari jpg yap: AAB kucuk kalsin
    for d in ("isgal", "yorunge"):
        Image.open(os.path.join(site, d + ".png")).convert("RGB").save(os.path.join(HEDEF, d + ".jpg"), quality=85)

    # Yorunge
    s = ortak_temizle(oku(os.path.join(yorunge, "index.html")))
    s = re.sub(r'adsterraBannerKey: "[^"]*"', 'adsterraBannerKey: ""', s)
    s = re.sub(r'goatcounterCode: "[^"]*"', 'goatcounterCode: ""', s)
    s = degistir(s, "const adBreak = window.adBreak = function (o) { window.adsbygoogle.push(o); };",
                 "const adBreak = window.HOApp ? window.adBreak : (window.adBreak = function (o) { window.adsbygoogle.push(o); });", "yorunge adBreak")
    s = degistir(s, "const adConfig = window.adConfig = function (o) { window.adsbygoogle.push(o); };",
                 "const adConfig = window.HOApp ? window.adConfig : (window.adConfig = function (o) { window.adsbygoogle.push(o); });", "yorunge adConfig")
    s = degistir(s, "const ADS_ON = !!CONFIG.adsenseClient;\nif (ADS_ON) {",
                 "const ADS_ON = !!(window.HOApp || CONFIG.adsenseClient);\nif (ADS_ON && !window.HOApp) {", "yorunge ADS_ON")
    s = s.replace('href="gizlilik.html"', 'href="https://hemen-oyna.com/gizlilik/"')
    s = s.replace('["moreMenu","moreOver"].forEach((id) => { const a = document.getElementById(id); if (!a) return;',
                  '["moreMenu","moreOver"].forEach((id) => { const a = document.getElementById(id); if (!a) return; a.style.display = "none";')
    if "bauval.org/22/' + k" in s and 'adsterraBannerKey: ""' not in s:
        raise SystemExit("Yorunge banner anahtari silinemedi")
    yaz(os.path.join(HEDEF, "yorunge", "index.html"), s)

    say = sum(len(f) for _, _, f in os.walk(HEDEF))
    print("[topla] %d dosya -> %s" % (say, HEDEF))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
