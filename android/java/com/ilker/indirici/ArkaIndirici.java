package com.ilker.indirici;

import android.content.Context;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/**
 * Bütün indirmeleri baştan sona izler ve Downloads'a kaydeder. Ekranın açık olması gerekmez.
 * İş ya paylaş menüsünden gelir ya da uygulama ekranında başlatılır. Her iş kendi iş parçacığında yürür.
 *
 * Süren işler telefona yazılır: Android uygulamayı kapatırsa bir sonraki açılışta ya da paylaşımda kaldığı yerden sürer.
 */
final class ArkaIndirici implements Runnable {

    private static final List<String> BICIMLER = Arrays.asList("MP4", "WebM", "MP3");
    private static final List<Integer> VIDEO = Arrays.asList(2160, 1440, 1080, 720, 480);
    private static final List<Integer> SES = Arrays.asList(320, 192, 128);
    private static final long MOTOR_BEKLESIN = 3 * 60 * 1000;     // art arda paylaşımlarda motor yeniden açılmasın
    private static final long UYANIK = 20 * 60 * 1000;            // takılan bir iş pili bitirmesin
    private static final long ESKI = 24 * 60 * 60 * 1000;         // bundan eski yarım işler unutulur
    private static final int EN_COK_SURDUR = 2;                   // uygulamayı kapattıran bir iş sonsuza dek denenmesin

    private static final Handler ANA = new Handler(Looper.getMainLooper());
    // Bunlara sadece ana iş parçacığından dokunulur.
    private static final Set<ArkaIndirici> SURENLER = new LinkedHashSet<ArkaIndirici>();
    private static boolean kalanlaraBakildi;
    private static PowerManager.WakeLock uyanik;
    private static final Runnable MOTORU_KAPAT = new Runnable() {
        @Override
        public void run() {
            if (SURENLER.isEmpty() && !AnaEkran.acikMi()) {
                Motor.TEK.durdur();
            }
        }
    };

    /** Kullanıcıya olduğu gibi söylenecek bir sebeple durdu. Mesaj boşsa kullanıcı kendisi iptal etmiştir. */
    private static final class Olmadi extends Exception {
        Olmadi(String neden) {
            super(neden);
        }
    }

    private final Context c;
    private final JSONObject is;      // {no, link, bicim, kalite, ekran, zaman, surdurme}
    private final boolean ekrandan;   // uygulama ekranında başlatıldı
    private String id;                // motordaki kimliği; motora henüz verilmediyse boş
    private String anahtar;           // kimliğin geçerli olduğu motor; motor yenilenince kimlik de geçersizdir
    private String baslik = Dil.yazi(R.string.araniyor);

    private ArkaIndirici(Context c, JSONObject is, String id, String anahtar) {
        this.c = c;
        this.is = is;
        this.id = id;
        this.anahtar = anahtar;
        this.ekrandan = is.optBoolean("ekran");
    }

    // ------------------------------------------------------------ paylaş menüsünün ayarları

    private static SharedPreferences kayit(Context c) {
        return c.getSharedPreferences("paylasim", Context.MODE_PRIVATE);
    }

    static boolean hemenMi(Context c) {
        return kayit(c).getBoolean("hemen", true);
    }

    static JSONObject ayarlar(Context c) throws JSONException {
        SharedPreferences k = kayit(c);
        return new JSONObject().put("hemen", hemenMi(c)).put("bicim", k.getString("bicim", "MP4"))
                .put("video", k.getInt("video", 1080)).put("ses", k.getInt("ses", 192));
    }

    static void ayarla(Context c, JSONObject yeni) throws JSONException {
        String bicim = yeni.getString("bicim");
        int video = yeni.getInt("video");
        int ses = yeni.getInt("ses");
        if (!BICIMLER.contains(bicim) || !VIDEO.contains(video) || !SES.contains(ses)) {
            throw new JSONException("bilinmeyen ayar");
        }
        kayit(c).edit().putBoolean("hemen", yeni.getBoolean("hemen")).putString("bicim", bicim)
                .putInt("video", video).putInt("ses", ses).apply();
    }

    // ------------------------------------------------------------ başlangıç ve bitiş (ana iş parçacığı)

    /** Paylaş menüsünden gelen link. Aynı link zaten iniyorsa false döndürür. */
    static boolean paylas(Context baglam, String metin) {
        Context c = baglam.getApplicationContext();
        kalanlariSurdur(c);
        for (ArkaIndirici a : SURENLER) {
            if (metin.equals(a.is.optString("link"))) {
                return false;
            }
        }
        try {
            JSONObject a = ayarlar(c);
            String bicim = a.getString("bicim");
            basla(new ArkaIndirici(c, yeniIs(metin, bicim, a.getInt("MP3".equals(bicim) ? "ses" : "video"), false), null, null));
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
        return true;
    }

    /** Uygulama ekranında başlatılan iş. Motor zaten indiriyor, burada sonuna kadar izlenip kaydedilir. */
    static void izle(Context baglam, final String id, String link, String bicim, int kalite) {
        final Context c = baglam.getApplicationContext();
        final String anahtar = Motor.TEK.anahtar();
        final JSONObject is;
        try {
            is = yeniIs(link, bicim, kalite, true);
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
        ANA.post(new Runnable() {
            @Override
            public void run() {
                basla(new ArkaIndirici(c, is, id, anahtar));
            }
        });
    }

    /** Uygulama kapatılınca yarım kalan işleri yeniden başlatır. Her açılışta bir kez bakar. */
    static void kalanlariSurdur(Context baglam) {
        if (kalanlaraBakildi) {
            return;
        }
        kalanlaraBakildi = true;
        Context c = baglam.getApplicationContext();
        List<JSONObject> kalan = siradakiler(c);
        kayit(c).edit().putString("sira", "[]").apply();
        for (JSONObject is : kalan) {
            int kez = is.optInt("surdurme") + 1;
            if (kez <= EN_COK_SURDUR && System.currentTimeMillis() - is.optLong("zaman") < ESKI) {
                try {
                    basla(new ArkaIndirici(c, is.put("surdurme", kez), null, null));
                } catch (JSONException e) {
                    android.util.Log.w("Indirici", "yarım iş okunamadı", e);
                }
            }
        }
    }

    private static JSONObject yeniIs(String link, String bicim, int kalite, boolean ekran) throws JSONException {
        return new JSONObject().put("no", UUID.randomUUID().toString()).put("link", link).put("bicim", bicim)
                .put("kalite", kalite).put("ekran", ekran).put("zaman", System.currentTimeMillis());
    }

    private static void basla(ArkaIndirici a) {
        ANA.removeCallbacks(MOTORU_KAPAT);
        SURENLER.add(a);
        sirayaYaz(a.c);
        uyanikTut(a.c, true);
        IndirmeServisi.calis(a.c, true);
        new Thread(a, "indirme").start();
    }

    static boolean suruyorMu() {
        return !SURENLER.isEmpty();
    }

    private void bitir() {
        ANA.post(new Runnable() {
            @Override
            public void run() {
                SURENLER.remove(ArkaIndirici.this);
                sirayaYaz(c);
                if (!SURENLER.isEmpty()) {
                    bildirimiYenile(-1);
                    return;
                }
                uyanikTut(c, false);
                IndirmeServisi.calis(c, false);
                ANA.postDelayed(MOTORU_KAPAT, MOTOR_BEKLESIN);
            }
        });
    }

    private static void sirayaYaz(Context c) {
        JSONArray dizi = new JSONArray();
        for (ArkaIndirici a : SURENLER) {
            dizi.put(a.is);
        }
        kayit(c).edit().putString("sira", dizi.toString()).apply();
    }

    private static List<JSONObject> siradakiler(Context c) {
        List<JSONObject> liste = new ArrayList<JSONObject>();
        try {
            JSONArray dizi = new JSONArray(kayit(c).getString("sira", "[]"));
            for (int i = 0; i < dizi.length(); i++) {
                liste.add(dizi.getJSONObject(i));
            }
        } catch (JSONException e) {
            android.util.Log.w("Indirici", "sıra okunamadı", e);
        }
        return liste;
    }

    /** Ekran kapanınca işlemci uyuyup indirmeyi yarıda bırakmasın. */
    private static void uyanikTut(Context c, boolean tut) {
        if (uyanik == null) {
            uyanik = ((PowerManager) c.getSystemService(Context.POWER_SERVICE))
                    .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "saveit:indirme");
            uyanik.setReferenceCounted(false);
        }
        if (tut) {
            uyanik.acquire(UYANIK);
        } else if (uyanik.isHeld()) {
            uyanik.release();
        }
    }

    private void ilerle(final String yeniBaslik, final int yuzde) {
        ANA.post(new Runnable() {
            @Override
            public void run() {
                baslik = yeniBaslik;
                bildirimiYenile(yuzde);
            }
        });
    }

    private void bildirimiYenile(int yuzde) {
        int kac = SURENLER.size();
        IndirmeServisi.ilerleme(c, kac > 1 ? Dil.yazi(R.string.cok_video, kac) : Dil.yazi(R.string.indiriyor), baslik, kac > 1 ? -1 : yuzde);
    }

    // ------------------------------------------------------------ indirme (kendi iş parçacığı)

    @Override
    public void run() {
        try {
            for (int deneme = 0; ; deneme++) {
                try {
                    indirVeKaydet();
                    return;
                } catch (IOException e) {
                    if (deneme == 3) {
                        throw e;
                    }
                    android.util.Log.w("Indirici", "motor yanıt vermedi, yeniden", e);
                    bekle(1000);
                }
            }
        } catch (Olmadi e) {
            if (e.getMessage() != null) {
                IndirmeServisi.olmadi(c, e.getMessage(), is.optString("link"), ekrandan);
            }
        } catch (Exception e) {
            android.util.Log.e("Indirici", "inmedi", e);
            IndirmeServisi.olmadi(c, Dil.yazi(R.string.sorun), is.optString("link"), false);
        } finally {
            AnaEkran.sayfayiYenile();
            bitir();
        }
    }

    private void indirVeKaydet() throws IOException, JSONException, Olmadi {
        JSONObject biten = indir();
        JSONArray dosyalar = biten.getJSONArray("dosyalar");
        Uri ilk = null;
        for (int n = 0; n < dosyalar.length(); n++) {
            Uri u = kaydet(n, dosyalar.getString(n));
            ilk = ilk == null ? u : ilk;
        }
        String kalite = biten.optString("kalite");
        IndirmeServisi.bitti(c, biten.optString("baslik", "Video"),
                Dil.yazi(R.string.nerede, biten.getString("bicim") + (kalite.isEmpty() ? "" : ", " + kalite)),
                ilk, Kaydedici.tur(dosyalar.getString(0)));
    }

    private Uri kaydet(int no, String ad) throws IOException, Olmadi {
        for (int deneme = 0; ; deneme++) {
            try {
                return Kaydedici.kaydet(c, id, no, ad);
            } catch (IOException e) {
                android.util.Log.w("Indirici", "kaydedilemedi", e);
                if (Motor.TEK.kok() == null || !anahtar.equals(Motor.TEK.anahtar())) {
                    throw e;   // dosya değil motor gitti, baştan başlanır
                }
                if (deneme == 1) {
                    sor("DELETE", "/api/is/" + id, null);
                    throw new Olmadi(Dil.yazi(R.string.dosya_kaydedilemedi));
                }
                bekle(1500);
            }
        }
    }

    private JSONObject indir() throws IOException, JSONException, Olmadi {
        motoruBekle();
        String simdiki = Motor.TEK.anahtar();
        if (!simdiki.equals(anahtar)) {
            id = null;   // motor yenilenmiş, eski kimliği tanımaz
            anahtar = simdiki;
        }
        if (id == null) {
            JSONObject yanit = new JSONObject(sor("POST", "/api/indir", is.toString()));
            if (!yanit.has("id")) {
                throw new Olmadi(yanit.optString("hata", Dil.yazi(R.string.baslamadi)));
            }
            id = yanit.getString("id");
        }
        while (true) {
            JSONObject hal = bul(new JSONObject(sor("GET", "/api/durum", null)).getJSONArray("isler"), id);
            if (!anahtar.equals(Motor.TEK.anahtar())) {
                throw new IOException("motor yenilendi");   // iş orada yok diye iptal edilmiş sanma
            }
            if (hal == null) {
                throw new Olmadi(null);   // uygulamadan iptal edilmiş
            }
            String durum = hal.getString("durum");
            if ("hazir".equals(durum)) {
                return hal;
            }
            if ("hata".equals(durum)) {
                if (!ekrandan) {   // ekrandaki kart kalsın, "Tekrar dene" ve "Giriş yap" orada
                    sor("DELETE", "/api/is/" + id, null);
                }
                throw new Olmadi(hal.optString("hata", Dil.yazi(R.string.indirilemedi)));
            }
            ilerle(hal.isNull("baslik") ? Dil.yazi(R.string.araniyor) : hal.getString("baslik"), hal.optInt("yuzde"));
            bekle(500);
        }
    }

    private static JSONObject bul(JSONArray isler, String id) throws JSONException {
        for (int i = 0; i < isler.length(); i++) {
            if (id.equals(isler.getJSONObject(i).getString("id"))) {
                return isler.getJSONObject(i);
            }
        }
        return null;
    }

    private void motoruBekle() throws IOException {
        final CountDownLatch bekle = new CountDownLatch(1);
        final String[] hata = new String[1];
        Motor.Dinleyici d = new Motor.Dinleyici() {
            @Override
            public void hazir(String adres) {
                bekle.countDown();
            }

            @Override
            public void olmadi(String aciklama) {
                hata[0] = aciklama;
                bekle.countDown();
            }
        };
        Motor.TEK.baslat(c, d);
        try {
            if (!bekle.await(90, TimeUnit.SECONDS)) {
                hata[0] = "motor açılmadı";
            }
        } catch (InterruptedException e) {
            hata[0] = "kesildi";
        }
        Motor.TEK.birak(d);
        if (hata[0] != null) {
            throw new IOException(hata[0]);
        }
    }

    private static String sor(String yontem, String yol, String govde) throws IOException {
        HttpURLConnection b = Kaydedici.baglan(yol);
        b.setReadTimeout(20000);
        b.setRequestMethod(yontem);
        try {
            if (govde != null) {
                b.setDoOutput(true);
                b.setRequestProperty("Content-Type", "application/json");
                OutputStream yaz = b.getOutputStream();
                yaz.write(govde.getBytes("UTF-8"));
                yaz.close();
            }
            int kod = b.getResponseCode();
            if (kod == 403) {
                throw new IOException("motor yenilendi");
            }
            // 400 ve 409 yanıtlarının içinde kullanıcıya söylenecek sebep var.
            InputStream girdi = kod < 400 ? b.getInputStream() : b.getErrorStream();
            return girdi == null ? "" : Motor.oku(girdi);
        } finally {
            b.disconnect();
        }
    }

    private static void bekle(long ms) throws IOException {
        try {
            Thread.sleep(ms);
        } catch (InterruptedException e) {
            throw new IOException("kesildi");
        }
    }
}
