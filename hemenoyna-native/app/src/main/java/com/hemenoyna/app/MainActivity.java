package com.hemenoyna.app;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.os.SystemClock;
import android.util.DisplayMetrics;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.LinearLayout;

import androidx.annotation.NonNull;

import com.google.android.gms.ads.AdError;
import com.google.android.gms.ads.AdRequest;
import com.google.android.gms.ads.AdSize;
import com.google.android.gms.ads.AdView;
import com.google.android.gms.ads.FullScreenContentCallback;
import com.google.android.gms.ads.LoadAdError;
import com.google.android.gms.ads.MobileAds;
import com.google.android.gms.ads.interstitial.InterstitialAd;
import com.google.android.gms.ads.interstitial.InterstitialAdLoadCallback;
import com.google.android.gms.ads.rewarded.RewardedAd;
import com.google.android.gms.ads.rewarded.RewardedAdLoadCallback;
import com.google.android.ump.ConsentInformation;
import com.google.android.ump.ConsentRequestParameters;
import com.google.android.ump.UserMessagingPlatform;

import java.io.IOException;
import java.io.InputStream;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * HemenOyna: kendi oyunlarimiz uygulamanin icinde (assets/), internetsiz calisir.
 * Oyunlar https://appassets.androidplatform.net/ adresinden sunulur (localStorage rekorlari kalici olur).
 * Reklam: altta banner, dogal molalarda gecis (en az 90 sn arayla), Yorunge'de istege bagli odullu.
 */
public class MainActivity extends Activity {
    private static final String HOST = "appassets.androidplatform.net";
    private static final String BASLANGIC = "https://" + HOST + "/index.html";

    private static final String BANNER_ID = "ca-app-pub-1315901577269791/5159385262";
    private static final String GECIS_ID = "ca-app-pub-1315901577269791/5758598171";
    private static final String ODUL_ID = "ca-app-pub-1315901577269791/9346489398";
    private static final String TEST_BANNER = "ca-app-pub-3940256099942544/9214589741";
    private static final String TEST_GECIS = "ca-app-pub-3940256099942544/1033173712";
    private static final String TEST_ODUL = "ca-app-pub-3940256099942544/5224354917";

    private static final long GECIS_ARALIK_MS = 90_000;      // iki gecis reklami arasi en az
    private static final long ILK_GECIS_MS = 60_000;          // uygulama acildiktan sonra ilk gecis en erken

    private WebView web;
    private FrameLayout bannerKutu;
    private AdView banner;
    private InterstitialAd gecis;
    private RewardedAd odul;
    private boolean gecisYukleniyor, odulYukleniyor;
    private long sonGecis;
    private final long acilis = SystemClock.elapsedRealtime();
    private final AtomicBoolean reklamBasladi = new AtomicBoolean(false);
    private ConsentInformation izin;

    private static String id(String gercek, String test) {
        return BuildConfig.DEBUG ? test : gercek;
    }

    @SuppressLint({"SetJavaScriptEnabled", "AddJavascriptInterface"})
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        LinearLayout kok = new LinearLayout(this);
        kok.setOrientation(LinearLayout.VERTICAL);
        kok.setBackgroundColor(Color.parseColor("#12132B"));
        kok.setOnApplyWindowInsetsListener((v, ins) -> {
            if (android.os.Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets i = ins.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                v.setPadding(i.left, i.top, i.right, i.bottom);
            } else {
                v.setPadding(ins.getSystemWindowInsetLeft(), ins.getSystemWindowInsetTop(),
                        ins.getSystemWindowInsetRight(), ins.getSystemWindowInsetBottom());
            }
            return ins;
        });

        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#12132B"));
        WebSettings ws = web.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setMediaPlaybackRequiresUserGesture(false);
        ws.setAllowFileAccess(false);
        ws.setAllowContentAccess(false);
        ws.setTextZoom(100);
        web.addJavascriptInterface(new Kopru(), "HOAppNative");
        web.setWebViewClient(new Istemci());
        kok.addView(web, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        bannerKutu = new FrameLayout(this);
        kok.addView(bannerKutu, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT));
        setContentView(kok);

        if (savedInstanceState != null) web.restoreState(savedInstanceState);
        else web.loadUrl(BASLANGIC);

        if (android.os.Build.VERSION.SDK_INT >= 33) {   // Android 13+: geri hareketi (Android 16'da onBackPressed cagrilmaz)
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::geri);
        }
        izinIste();
    }

    /** AB/UK icin Google'in onay penceresi (UMP). Onay sonrasi ya da gerekmiyorsa reklamlar baslar. */
    private void izinIste() {
        izin = UserMessagingPlatform.getConsentInformation(this);
        ConsentRequestParameters p = new ConsentRequestParameters.Builder().build();
        izin.requestConsentInfoUpdate(this, p,
                () -> UserMessagingPlatform.loadAndShowConsentFormIfRequired(this, hata -> {
                    if (izin.canRequestAds()) reklamlariBaslat();
                }),
                hata -> reklamlariBaslat());
        if (izin.canRequestAds()) reklamlariBaslat();
    }

    private void reklamlariBaslat() {
        if (reklamBasladi.getAndSet(true)) return;
        new Thread(() -> MobileAds.initialize(this, durum -> runOnUiThread(() -> {
            bannerYukle();
            gecisYukle();
            odulYukle();
        }))).start();
    }

    private void bannerYukle() {
        banner = new AdView(this);
        banner.setAdUnitId(id(BANNER_ID, TEST_BANNER));
        DisplayMetrics dm = getResources().getDisplayMetrics();
        int gen = (int) (dm.widthPixels / dm.density);
        banner.setAdSize(AdSize.getCurrentOrientationAnchoredAdaptiveBannerAdSize(this, gen));
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(FrameLayout.LayoutParams.WRAP_CONTENT,
                FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.CENTER_HORIZONTAL);
        bannerKutu.addView(banner, lp);
        banner.loadAd(new AdRequest.Builder().build());
    }

    private void gecisYukle() {
        if (gecis != null || gecisYukleniyor) return;
        gecisYukleniyor = true;
        InterstitialAd.load(this, id(GECIS_ID, TEST_GECIS), new AdRequest.Builder().build(),
                new InterstitialAdLoadCallback() {
                    @Override public void onAdLoaded(@NonNull InterstitialAd ad) { gecis = ad; gecisYukleniyor = false; }
                    @Override public void onAdFailedToLoad(@NonNull LoadAdError e) { gecisYukleniyor = false; }
                });
    }

    private void odulYukle() {
        if (odul != null || odulYukleniyor) return;
        odulYukleniyor = true;
        RewardedAd.load(this, id(ODUL_ID, TEST_ODUL), new AdRequest.Builder().build(),
                new RewardedAdLoadCallback() {
                    @Override public void onAdLoaded(@NonNull RewardedAd ad) { odul = ad; odulYukleniyor = false; }
                    @Override public void onAdFailedToLoad(@NonNull LoadAdError e) { odulYukleniyor = false; }
                });
    }

    private void gecisGoster() {
        long simdi = SystemClock.elapsedRealtime();
        if (gecis == null) { gecisYukle(); return; }
        if (simdi - acilis < ILK_GECIS_MS || simdi - sonGecis < GECIS_ARALIK_MS) return;
        InterstitialAd ad = gecis;
        gecis = null;
        sonGecis = simdi;
        ad.setFullScreenContentCallback(new FullScreenContentCallback() {
            @Override public void onAdDismissedFullScreenContent() { sonGecis = SystemClock.elapsedRealtime(); gecisYukle(); }
            @Override public void onAdFailedToShowFullScreenContent(@NonNull AdError e) { gecisYukle(); }
        });
        ad.show(this);
    }

    private void odulGoster() {
        RewardedAd ad = odul;
        if (ad == null) { jsOdul(false); odulYukle(); return; }
        odul = null;
        final boolean[] kazandi = {false};
        ad.setFullScreenContentCallback(new FullScreenContentCallback() {
            @Override public void onAdDismissedFullScreenContent() {
                sonGecis = SystemClock.elapsedRealtime();
                jsOdul(kazandi[0]);
                odulYukle();
            }
            @Override public void onAdFailedToShowFullScreenContent(@NonNull AdError e) { jsOdul(false); odulYukle(); }
        });
        ad.show(this, item -> kazandi[0] = true);
    }

    private void jsOdul(boolean ok) {
        web.post(() -> web.evaluateJavascript("window.HOApp&&HOApp._odul(" + ok + ")", null));
    }

    /** Sayfalardan cagrilan kopru (window.HOAppNative). */
    private class Kopru {
        @JavascriptInterface public void gecis() { runOnUiThread(MainActivity.this::gecisGoster); }
        @JavascriptInterface public boolean odulHazir() { return odul != null; }
        @JavascriptInterface public void odulGoster() { runOnUiThread(MainActivity.this::odulGoster); }
        @JavascriptInterface public String surum() { return BuildConfig.VERSION_NAME; }
        @JavascriptInterface public void eposta(String url) {
            runOnUiThread(() -> disariAc(Uri.parse(url)));
        }
    }

    private void disariAc(Uri u) {
        Intent i = "mailto".equals(u.getScheme()) ? new Intent(Intent.ACTION_SENDTO, u) : new Intent(Intent.ACTION_VIEW, u);
        try { startActivity(i); } catch (ActivityNotFoundException ignored) { }
    }

    /** assets/ icindeki oyunlari https://appassets.androidplatform.net/... olarak sunar; dis linkleri tarayicida acar. */
    private class Istemci extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
            Uri u = r.getUrl();
            if (HOST.equals(u.getHost())) return false;
            disariAc(u);
            return true;
        }

        @Override
        public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
            Uri u = r.getUrl();
            if (!HOST.equals(u.getHost())) return null;
            String yol = u.getPath() == null ? "/" : u.getPath();
            if (yol.endsWith("/")) yol += "index.html";
            if (yol.startsWith("/")) yol = yol.substring(1);
            if (yol.contains("..")) return bulunamadi();
            try {
                InputStream in = getAssets().open(yol);
                return new WebResourceResponse(tur(yol), tur(yol).startsWith("text") || yol.endsWith(".js") ? "utf-8" : null, in);
            } catch (IOException e) {
                return bulunamadi();
            }
        }
    }

    private static WebResourceResponse bulunamadi() {
        WebResourceResponse r = new WebResourceResponse("text/plain", "utf-8",
                new java.io.ByteArrayInputStream(new byte[0]));
        r.setStatusCodeAndReasonPhrase(404, "Not Found");
        return r;
    }

    private static String tur(String yol) {
        if (yol.endsWith(".html")) return "text/html";
        if (yol.endsWith(".js")) return "application/javascript";
        if (yol.endsWith(".css")) return "text/css";
        if (yol.endsWith(".png")) return "image/png";
        if (yol.endsWith(".jpg") || yol.endsWith(".jpeg")) return "image/jpeg";
        if (yol.endsWith(".svg")) return "image/svg+xml";
        if (yol.endsWith(".json")) return "application/json";
        if (yol.endsWith(".mp3")) return "audio/mpeg";
        if (yol.endsWith(".webp")) return "image/webp";
        return "application/octet-stream";
    }

    private void geri() {
        if (web.canGoBack()) { web.goBack(); gecisGoster(); }
        else finish();
    }

    @SuppressWarnings("deprecation")
    @Override
    public void onBackPressed() { geri(); }   // Android 12 ve alti

    @Override protected void onSaveInstanceState(@NonNull Bundle out) { super.onSaveInstanceState(out); web.saveState(out); }
    @Override protected void onPause() { if (banner != null) banner.pause(); web.onPause(); super.onPause(); }
    @Override protected void onResume() { super.onResume(); web.onResume(); if (banner != null) banner.resume(); }
    @Override protected void onDestroy() { if (banner != null) banner.destroy(); web.destroy(); super.onDestroy(); }
}
