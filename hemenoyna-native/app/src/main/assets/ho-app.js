/* HemenOyna Android: oyunlardaki reklam cagrilarini uygulamanin AdMob koprusune baglar.
   Yorunge'nin kullandigi Ad Placement API'si (adBreak) burada taklit edilir:
   type "next" -> gecis reklami, type "reward" -> odullu reklam. Uygulama disinda (tarayicida) hicbir sey yapmaz. */
(function () {
  var N = window.HOAppNative;
  if (!N) return;
  var bekleyen = null;
  var HO = window.HOApp = {
    gecis: function () { try { N.gecis(); } catch (e) {} },
    odulVar: function () { try { return !!N.odulHazir(); } catch (e) { return false; } },
    odul: function (cb) {
      bekleyen = cb;
      try { N.odulGoster(); } catch (e) { bekleyen = null; cb(false); }
    },
    _odul: function (ok) { var c = bekleyen; bekleyen = null; if (c) c(!!ok); }
  };
  window.adConfig = function () {};
  window.adBreak = function (o) {
    o = o || {};
    function bitti() { try { o.adBreakDone && o.adBreakDone({}); } catch (e) {} }
    if (o.type === "reward") {
      if (!HO.odulVar() || !o.beforeReward) { bitti(); return; }
      o.beforeReward(function () {
        try { o.beforeAd && o.beforeAd(); } catch (e) {}
        HO.odul(function (ok) {
          try { o.afterAd && o.afterAd(); } catch (e) {}
          try { ok ? (o.adViewed && o.adViewed()) : (o.adDismissed && o.adDismissed()); } catch (e) {}
          bitti();
        });
      });
      return;
    }
    if (o.type === "next" || o.type === "pause" || o.type === "browse") HO.gecis();
    bitti();
  };
})();
