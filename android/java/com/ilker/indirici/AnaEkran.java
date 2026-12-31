package com.ilker.indirici;

import android.Manifest;
import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.io.OutputStream;
import java.net.HttpURLConnection;

public final class AnaEkran extends Activity implements Motor.Dinleyici {

    private static final int LOGO_EN = 180;          // index.html içindeki #acilis img ile aynı
    private static final int EN_AZ_ACILIS = 1000;    // logo belirmeden ekran değişmesin (ms)

    private static final String SOR = "sor";         // link gelince indirme, biçimi kullanıcı seçsin
    private static int acikEkran;                    // kapanan ekran, yeni açılanın motorunu durdurmasın
    private static AnaEkran son;                     // sayfası yenilenecek ekran
    private static boolean onde;

    private FrameLayout kok;
    private WebView web;
    private View girisEkrani;
    private WebView girisWeb;
    private String bekleyenPaylasim;
    private boolean paylasimiSor;
    private boolean sayfaHazir;
    private View acilis;
    private int zemin;
    private long sonBaslama;

    /** Uygulamayı bu linkle açan istek. */
    static Intent linkle(Context c, String metin, boolean sor) {
        return new Intent(c, AnaEkran.class).setAction(Intent.ACTION_SEND)
                .putExtra(Intent.EXTRA_TEXT, metin).putExtra(SOR, sor);
    }

    static boolean acikMi() {
        return acikEkran > 0;
    }

    /** Kullanıcı şu an uygulamaya mı bakıyor? */
    static boolean ondeMi() {
        return onde;
    }

    /** Arka planda bir iş bitti; sayfa açıksa kartlar ve geçmiş hemen güncellensin. */
    static void sayfayiYenile() {
        AnaEkran e = son;
        if (e != null) {
            e.js("window.yenile && yenile()");
        }
    }

    @Override
    protected void onCreate(Bundle kayit) {
        super.onCreate(kayit);
        acikEkran++;
        son = this;
        zemin = getColor(R.color.ust);
        kok = new FrameLayout(this);
        kok.setBackgroundColor(zemin);
        setContentView(kok);
        if (kayit == null) {
            paylasimiAl(getIntent());
        }
        basla();
        ArkaIndirici.kalanlariSurdur(this);
    }

    @Override
    protected void onResume() {
        super.onResume();
        onde = true;
        sayfayiYenile();
    }

    @Override
    protected void onPause() {
        onde = false;
        super.onPause();
    }

    @Override
    protected void onNewIntent(Intent niyet) {
        super.onNewIntent(niyet);
        paylasimiAl(niyet);
        paylasimiIlet();
    }

    @Override
    public void onBackPressed() {
        if (girisEkrani != null) {
            if (girisWeb.canGoBack()) {
                girisWeb.goBack();
            } else {
                girisiKapat();
            }
        } else if (web != null && sayfaHazir) {
            // Önce sayfadaki pencere ya da liste kapanır; kapanacak bir şey yoksa uygulama arkaya gider.
            web.evaluateJavascript("geri()", new ValueCallback<String>() {
                @Override
                public void onReceiveValue(String kapandi) {
                    if (!"true".equals(kapandi)) {
                        moveTaskToBack(true);
                    }
                }
            });
        } else {
            moveTaskToBack(true);
        }
    }

    @Override
    protected void onDestroy() {
        acikEkran--;
        if (son == this) {
            son = null;
        }
        Motor.TEK.birak(this);
        if (isFinishing() && !acikMi()) {
            if (!ArkaIndirici.suruyorMu()) {
                Motor.TEK.durdur();
            }
        }
        girisiKapat();
        if (web != null) {
            kok.removeView(web);
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }

    // ------------------------------------------------------------ açılış

    private void basla() {
        sayfaHazir = false;
        sonBaslama = SystemClock.elapsedRealtime();
        acilisiGoster();
        Motor.TEK.baslat(this, this);
    }

    @Override
    public void hazir(final String adres) {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                if (!isDestroyed()) {
                    sayfayiAc(adres);
                }
            }
        });
    }

    @Override
    public void olmadi(final String aciklama) {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                if (isDestroyed()) {
                    return;
                }
                // Android arkada bekleyen motoru kapatmış olabilir; daha önce çalıştıysa sessizce yeniden aç.
                if (sayfaHazir && SystemClock.elapsedRealtime() - sonBaslama > 15000) {
                    basla();
                } else {
                    hataGoster(aciklama);
                }
            }
        });
    }

    private void ekraniBosalt() {
        kok.removeAllViews();
        if (web != null) {
            web.destroy();
            web = null;
        }
        acilis = null;
        girisEkrani = null;
        girisWeb = null;
    }

    /** Motor hazırlanırken logo yumuşakça belirir; uzun sürerse altına kısa bir açıklama gelir. */
    private void acilisiGoster() {
        ekraniBosalt();
        FrameLayout perde = new FrameLayout(this);
        perde.setBackgroundColor(zemin);
        ImageView logo = new ImageView(this);
        logo.setImageResource(R.drawable.logo);
        logo.setAdjustViewBounds(true);
        logo.setContentDescription(getString(R.string.ad));
        perde.addView(logo, new FrameLayout.LayoutParams(dp(LOGO_EN), ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER));
        TextView bilgi = new TextView(this);
        bilgi.setText(Dil.yazi(R.string.ilk_acilis));
        bilgi.setTextColor(0xffb4b6be);
        bilgi.setTextSize(14);
        FrameLayout.LayoutParams yer = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER);
        yer.topMargin = dp(64);
        perde.addView(bilgi, yer);
        logo.setAlpha(0f);
        logo.animate().alpha(1f).setDuration(700);
        bilgi.setAlpha(0f);
        bilgi.animate().alpha(1f).setStartDelay(3500).setDuration(600);
        acilis = perde;
        kok.addView(perde, tam());
    }

    /** Sayfa çizildi: yerli perde kalkar. Altında aynı yerde aynı logo durduğu için göze çarpmaz, geçişi sayfa yapar. */
    private void acilisiBitir() {
        if (acilis == null || web == null) {
            return;
        }
        long kalan = EN_AZ_ACILIS - (SystemClock.elapsedRealtime() - sonBaslama);
        final View perde = acilis;
        acilis = null;
        kok.postDelayed(new Runnable() {
            @Override
            public void run() {
                kok.removeView(perde);
                js("acilisiBitir()");
                paylasimiIlet();
            }
        }, Math.max(0, kalan));
    }

    private void hataGoster(String metin) {
        ekraniBosalt();
        LinearLayout dikey = new LinearLayout(this);
        dikey.setOrientation(LinearLayout.VERTICAL);
        dikey.setGravity(Gravity.CENTER);
        int bosluk = dp(24);
        dikey.setPadding(bosluk, bosluk, bosluk, bosluk);
        TextView yazi = new TextView(this);
        yazi.setText(metin);
        yazi.setTextColor(0xffffffff);
        yazi.setTextSize(14);
        yazi.setTextIsSelectable(true);
        dikey.addView(yazi);
        Button yeniden = new Button(this);
        yeniden.setText(Dil.yazi(R.string.yeniden_dene));
        yeniden.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                basla();
            }
        });
        dikey.addView(yeniden);
        ScrollView kaydir = new ScrollView(this);
        kaydir.setFillViewport(true);
        kaydir.addView(dikey);
        kok.addView(kaydir, tam());
    }

    private void sayfayiAc(final String adres) {
        sayfaHazir = false;
        if (acilis == null) {
            acilisiGoster();
        }
        web = new WebView(this);
        web.setBackgroundColor(zemin);
        WebSettings a = web.getSettings();
        a.setJavaScriptEnabled(true);
        a.setDomStorageEnabled(true);
        a.setAllowFileAccess(false);
        web.addJavascriptInterface(new Kopru(), "Android");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest istek) {
                // Köprü sadece uygulamanın kendi sayfasına açık kalsın.
                return !istek.getUrl().toString().startsWith(adres + "/");
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                if (sayfaHazir) {
                    return;
                }
                sayfaHazir = true;
                v.postVisualStateCallback(1, new WebView.VisualStateCallback() {
                    @Override
                    public void onComplete(long no) {
                        acilisiBitir();
                    }
                });
                final View perde = acilis;
                kok.postDelayed(new Runnable() {   // çizim haberi gelmezse logo ekranında takılı kalma
                    @Override
                    public void run() {
                        if (acilis == perde) {
                            acilisiBitir();
                        }
                    }
                }, 3000);
            }
        });
        kok.addView(web, 0, tam());   // açılış perdesinin altına
        web.loadUrl(adres + "/?k=" + Motor.TEK.anahtar());
    }

    // ------------------------------------------------------------ paylaş menüsü

    private void paylasimiAl(Intent niyet) {
        if (niyet != null && Intent.ACTION_SEND.equals(niyet.getAction())) {
            CharSequence metin = niyet.getCharSequenceExtra(Intent.EXTRA_TEXT);
            bekleyenPaylasim = metin == null ? null : metin.toString();
            paylasimiSor = niyet.getBooleanExtra(SOR, false);
        }
    }

    private void paylasimiIlet() {
        if (sayfaHazir && acilis == null && web != null && bekleyenPaylasim != null) {
            js("paylasilan(" + JSONObject.quote(bekleyenPaylasim) + ", " + !paylasimiSor + ")");
            bekleyenPaylasim = null;
        }
    }

    private void js(final String kod) {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                if (web != null) {
                    web.evaluateJavascript(kod, null);
                }
            }
        });
    }

    // ------------------------------------------------------------ sayfanın çağırdıkları

    private final class Kopru {

        @JavascriptInterface
        public String panodanAl() {
            ClipboardManager pano = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
            ClipData veri = pano.getPrimaryClip();
            if (veri == null || veri.getItemCount() == 0) {
                return "";
            }
            return String.valueOf(veri.getItemAt(0).coerceToText(AnaEkran.this));
        }

        /** Ekranda başlatılan indirmeyi arka plana verir; sayfa uyusa da kapansa da iner ve kaydedilir. */
        @JavascriptInterface
        public void izle(String id, String link, String bicim, int kalite) {
            ArkaIndirici.izle(AnaEkran.this, id, link, bicim, kalite);
            bildirimIzni();
        }

        /** Paylaş menüsünün ayarları: {hemen, bicim, video, ses} */
        @JavascriptInterface
        public String paylasimAyari() {
            try {
                return ArkaIndirici.ayarlar(AnaEkran.this).toString();
            } catch (JSONException e) {
                return "{}";
            }
        }

        @JavascriptInterface
        public void paylasimAyariYaz(String ayar) {
            try {
                ArkaIndirici.ayarla(AnaEkran.this, new JSONObject(ayar));
            } catch (JSONException e) {
                android.util.Log.w("Indirici", "ayar yazılmadı", e);
            }
        }

        /** Uygulamanın dili: {secim, kod}. Seçim boşsa telefonun dili geçerlidir. */
        @JavascriptInterface
        public String dil() {
            try {
                return new JSONObject().put("secim", Dil.secim()).put("kod", Dil.kod()).toString();
            } catch (JSONException e) {
                throw new IllegalStateException(e);
            }
        }

        @JavascriptInterface
        public void dilYaz(String secim) {
            Dil.sec(secim);
        }

        @JavascriptInterface
        public void bildirimIzni() {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    bildirimIzniIste();
                }
            });
        }

        @JavascriptInterface
        public void girisYap(final String platform) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    girisiAc(platform);
                }
            });
        }

        @JavascriptInterface
        public void yenidenBaslat() {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    Motor.TEK.durdur();
                    basla();
                }
            });
        }
    }

    private void bildirimIzniIste() {
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 1);
        }
    }

    // ------------------------------------------------------------ giriş

    /** Platform: giriş sayfası, çerezlerin alınacağı adres, giriş yapıldığını gösteren çerez. */
    private static String[] girisBilgisi(String platform) {
        if ("instagram".equals(platform)) {
            return new String[]{"https://www.instagram.com/accounts/login/", "https://www.instagram.com/", "sessionid="};
        }
        if ("twitter".equals(platform)) {
            return new String[]{"https://x.com/i/flow/login", "https://x.com/", "auth_token="};
        }
        if ("tiktok".equals(platform)) {
            return new String[]{"https://www.tiktok.com/login", "https://www.tiktok.com/", "sessionid="};
        }
        if ("reddit".equals(platform)) {
            return new String[]{"https://www.reddit.com/login/", "https://www.reddit.com/", "reddit_session="};
        }
        return null;
    }

    private void girisiAc(final String platform) {
        final String[] bilgi = girisBilgisi(platform);
        if (bilgi == null || girisEkrani != null) {
            return;
        }
        LinearLayout ekran = new LinearLayout(this);
        ekran.setOrientation(LinearLayout.VERTICAL);
        ekran.setBackgroundColor(zemin);

        LinearLayout ust = new LinearLayout(this);
        ust.setGravity(Gravity.CENTER_VERTICAL);
        ust.setPadding(dp(16), dp(6), dp(8), dp(6));
        TextView baslik = new TextView(this);
        baslik.setText(Dil.yazi(R.string.giris_anlat));
        baslik.setTextColor(0xffffffff);
        baslik.setTextSize(15);
        ust.addView(baslik, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        Button tamam = new Button(this);
        tamam.setText(Dil.yazi(R.string.giris_yaptim));
        tamam.setAllCaps(false);
        ust.addView(tamam);
        ekran.addView(ust);

        girisWeb = new WebView(this);
        girisWeb.getSettings().setJavaScriptEnabled(true);
        girisWeb.getSettings().setDomStorageEnabled(true);
        girisWeb.getSettings().setAllowFileAccess(false);
        CookieManager.getInstance().setAcceptThirdPartyCookies(girisWeb, true);
        girisWeb.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest istek) {
                // Sayfa kendi uygulamasını açmaya çalışırsa (instagram:// gibi) burada kal.
                String sema = istek.getUrl().getScheme();
                return !"https".equals(sema);
            }
        });
        ekran.addView(girisWeb, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));
        tamam.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                String cerez = CookieManager.getInstance().getCookie(bilgi[1]);
                if (cerez == null || !cerez.contains(bilgi[2])) {
                    mesaj(Dil.yazi(R.string.giris_yok));
                    return;
                }
                girisiKapat();
                girisiIlet(platform, cerez);
            }
        });
        girisEkrani = ekran;
        kok.addView(ekran, tam());
        girisWeb.loadUrl(bilgi[0]);
    }

    private void girisiKapat() {
        if (girisEkrani != null) {
            kok.removeView(girisEkrani);
            girisWeb.destroy();
            girisEkrani = null;
            girisWeb = null;
        }
    }

    private void girisiIlet(final String platform, final String cerez) {
        CookieManager.getInstance().flush();
        new Thread("giris") {
            @Override
            public void run() {
                try {
                    JSONObject veri = new JSONObject();
                    veri.put("platform", platform);
                    veri.put("cerez", cerez);
                    HttpURLConnection b = Kaydedici.baglan("/api/giris");
                    b.setRequestMethod("POST");
                    b.setDoOutput(true);
                    b.setRequestProperty("Content-Type", "application/json");
                    OutputStream yaz = b.getOutputStream();
                    yaz.write(veri.toString().getBytes("UTF-8"));
                    yaz.close();
                    if (b.getResponseCode() != 204) {
                        throw new IOException("yanıt " + b.getResponseCode());
                    }
                    b.disconnect();
                    js("girisTamam(" + JSONObject.quote(platform) + ")");
                } catch (Exception e) {
                    android.util.Log.e("Indirici", "giriş iletilemedi", e);
                    mesaj(Dil.yazi(R.string.giris_kaydedilemedi));
                }
            }
        }.start();
    }

    // ------------------------------------------------------------ küçük yardımcılar

    private void mesaj(final String metin) {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                Toast.makeText(AnaEkran.this, metin, Toast.LENGTH_SHORT).show();
            }
        });
    }

    private int dp(int deger) {
        return Math.round(deger * getResources().getDisplayMetrics().density);
    }

    private static FrameLayout.LayoutParams tam() {
        return new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
    }
}
