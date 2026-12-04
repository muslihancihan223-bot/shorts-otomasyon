# WebView kopru metodlari JS'den adiyla cagrilir; kucultme sirasinda silinmesin.
-keepclassmembers class * {
    @android.webkit.JavascriptInterface <methods>;
}
-keepattributes JavascriptInterface
