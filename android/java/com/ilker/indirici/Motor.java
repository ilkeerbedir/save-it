package com.ilker.indirici;

import android.content.Context;
import android.content.res.AssetManager;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.LinkedList;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/** İndirmeyi yapan Python sürecini kurar, başlatır ve durdurur. */
final class Motor {

    interface Dinleyici {
        void hazir(String adres);

        void olmadi(String aciklama);
    }

    /** Ekran yenilense de aynı süreç kullanılsın diye tek tane. */
    static final Motor TEK = new Motor();

    private Process surec;
    private String adres;
    private String anahtar;
    /** Motor açılınca ya da kapanınca haber verilecekler: uygulama ekranı ve paylaşımdan inenler. */
    private final LinkedHashSet<Dinleyici> dinleyiciler = new LinkedHashSet<Dinleyici>();
    private boolean basliyor;
    private int nesil; // her başlatma ve durdurmada artar; eski iş parçacıkları kendini böyle tanır
    private final LinkedList<String> gunluk = new LinkedList<String>();

    private Motor() {
    }

    synchronized String kok() {
        return adres;
    }

    synchronized String anahtar() {
        return anahtar;
    }

    synchronized void baslat(final Context baglam, Dinleyici yeni) {
        dinleyiciler.add(yeni);
        if (adres != null && surec != null && surec.isAlive()) {
            yeni.hazir(adres);
            return;
        }
        if (basliyor) {
            return;
        }
        basliyor = true;
        adres = null;
        gunluk.clear();
        final int no = ++nesil;
        final Context uygulama = baglam.getApplicationContext();
        new Thread("motor") {
            @Override
            public void run() {
                try {
                    calistir(uygulama, no);
                } catch (Exception e) {
                    bitti(no, Dil.yazi(R.string.motor_acilamadi, e));
                }
            }
        }.start();
    }

    synchronized void birak(Dinleyici eski) {
        dinleyiciler.remove(eski);
    }

    synchronized void durdur() {
        nesil++;
        basliyor = false;
        adres = null;
        if (surec != null) {
            surec.destroy();
            surec = null;
        }
    }

    private void calistir(Context c, int no) throws Exception {
        File kok = ac(c);
        File motor = new File(kok, "motor");
        File uygulama = new File(kok, "uygulama");
        String kitaplik = c.getApplicationInfo().nativeLibraryDir;
        String yeniAnahtar = UUID.randomUUID().toString().replace("-", "");

        ProcessBuilder pb = new ProcessBuilder(
                kitaplik + "/libpython.so", "-u", new File(uygulama, "mobil.py").getPath());
        pb.directory(c.getFilesDir());
        pb.redirectErrorStream(true);
        Map<String, String> ortam = pb.environment();
        ortam.put("LD_LIBRARY_PATH", motor + "/lib");
        ortam.put("PYTHONHOME", motor.getPath());
        ortam.put("PYTHONUTF8", "1");
        ortam.put("HOME", c.getFilesDir().getPath());
        ortam.put("TMPDIR", c.getCacheDir().getPath());
        ortam.put("SSL_CERT_FILE", uygulama + "/paketler/certifi/cacert.pem");
        ortam.put("CURL_KITAPLIGI", motor + "/lib/libcurltarayici.so");
        ortam.put("FFMPEG_YOLU", kitaplik + "/libffmpeg.so");
        ortam.put("QJS_YOLU", kitaplik + "/libqjs.so");
        ortam.put("VERI_KLASORU", c.getFilesDir().getPath());
        ortam.put("ANAHTAR", yeniAnahtar);

        Process p = pb.start();
        synchronized (this) {
            if (nesil != no) {
                p.destroy();
                return;
            }
            surec = p;
            anahtar = yeniAnahtar;
        }
        BufferedReader okuyucu = new BufferedReader(new InputStreamReader(p.getInputStream(), "UTF-8"));
        String satir;
        while ((satir = okuyucu.readLine()) != null) {
            if (satir.startsWith("HAZIR ")) {
                List<Dinleyici> liste;
                String a;
                synchronized (this) {
                    if (nesil != no) {
                        return;
                    }
                    adres = "http://127.0.0.1:" + satir.substring(6).trim();
                    basliyor = false;
                    a = adres;
                    liste = new ArrayList<Dinleyici>(dinleyiciler);
                }
                for (Dinleyici d : liste) {
                    d.hazir(a);
                }
            } else {
                synchronized (this) {
                    gunluk.add(satir);
                    if (gunluk.size() > 40) {
                        gunluk.removeFirst();
                    }
                }
            }
        }
        bitti(no, Dil.yazi(R.string.motor_durdu, p.waitFor()));
    }

    private void bitti(int no, String neden) {
        List<Dinleyici> liste;
        StringBuilder metin = new StringBuilder(neden);
        synchronized (this) {
            if (nesil != no) {
                return; // bilerek durduruldu
            }
            basliyor = false;
            adres = null;
            surec = null;
            liste = new ArrayList<Dinleyici>(dinleyiciler);
            for (String s : gunluk) {
                metin.append('\n').append(s);
            }
        }
        for (Dinleyici d : liste) {
            d.olmadi(metin.toString());
        }
    }

    /** İlk açılışta ve uygulama güncellenince motor dosyalarını telefona açar. */
    private static synchronized File ac(Context c) throws IOException {
        AssetManager varliklar = c.getAssets();
        String surum = oku(varliklar.open("surum.txt"));
        File kok = new File(c.getNoBackupFilesDir(), "kurulum");
        File isaret = new File(kok, "surum.txt");
        if (isaret.exists() && surum.equals(oku(new java.io.FileInputStream(isaret)))) {
            return kok;
        }
        sil(kok);
        zipAc(varliklar.open("motor.zip"), new File(kok, "motor"));
        zipAc(varliklar.open("uygulama.zip"), new File(kok, "uygulama"));
        OutputStream yaz = new FileOutputStream(isaret);
        try {
            yaz.write(surum.getBytes("UTF-8"));
        } finally {
            yaz.close();
        }
        return kok;
    }

    private static void zipAc(InputStream girdi, File hedef) throws IOException {
        String kok = hedef.getCanonicalPath() + File.separator;
        ZipInputStream zip = new ZipInputStream(new java.io.BufferedInputStream(girdi, 1 << 16));
        try {
            byte[] tampon = new byte[1 << 16];
            ZipEntry e;
            while ((e = zip.getNextEntry()) != null) {
                File f = new File(hedef, e.getName());
                if (!(f.getCanonicalPath() + File.separator).startsWith(kok)) {
                    throw new IOException("beklenmeyen dosya yolu: " + e.getName());
                }
                if (e.isDirectory()) {
                    f.mkdirs();
                    continue;
                }
                f.getParentFile().mkdirs();
                OutputStream yaz = new FileOutputStream(f);
                try {
                    int n;
                    while ((n = zip.read(tampon)) > 0) {
                        yaz.write(tampon, 0, n);
                    }
                } finally {
                    yaz.close();
                }
            }
        } finally {
            zip.close();
        }
    }

    static String oku(InputStream girdi) throws IOException {
        try {
            java.io.ByteArrayOutputStream b = new java.io.ByteArrayOutputStream();
            byte[] tampon = new byte[4096];
            int n;
            while ((n = girdi.read(tampon)) > 0) {
                b.write(tampon, 0, n);
            }
            return b.toString("UTF-8").trim();
        } finally {
            girdi.close();
        }
    }

    private static void sil(File f) {
        File[] icindekiler = f.listFiles();
        if (icindekiler != null) {
            for (File i : icindekiler) {
                sil(i);
            }
        }
        f.delete();
    }
}
