package com.ilker.indirici;

import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.net.Uri;
import android.provider.MediaStore;
import android.webkit.MimeTypeMap;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/** Motorla konuşur ve inen dosyayı telefonun Downloads klasörüne yazar. */
final class Kaydedici {

    private Kaydedici() {
    }

    static HttpURLConnection baglan(String yol) throws IOException {
        HttpURLConnection b = (HttpURLConnection) new URL(Motor.TEK.kok() + yol).openConnection();
        b.setRequestProperty("Cookie", "anahtar=" + Motor.TEK.anahtar());
        b.setRequestProperty("X-Dil", Dil.kod());   // motor hata yazılarını bu dilde versin
        b.setConnectTimeout(10000);
        return b;
    }

    static String tur(String ad) {
        int nokta = ad.lastIndexOf('.');
        String uzanti = nokta < 0 ? "" : ad.substring(nokta + 1).toLowerCase(java.util.Locale.ROOT);
        String tur = MimeTypeMap.getSingleton().getMimeTypeFromExtension(uzanti);
        return tur == null ? "video/mp4" : tur;
    }

    static Uri kaydet(Context c, String id, int no, String ad) throws IOException {
        ContentResolver cozucu = c.getContentResolver();
        ContentValues bilgi = new ContentValues();
        bilgi.put(MediaStore.MediaColumns.DISPLAY_NAME, ad);
        bilgi.put(MediaStore.MediaColumns.MIME_TYPE, tur(ad));
        bilgi.put(MediaStore.MediaColumns.RELATIVE_PATH, "Download/");
        bilgi.put(MediaStore.MediaColumns.IS_PENDING, 1);
        Uri hedef = cozucu.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, bilgi);
        if (hedef == null) {
            throw new IOException("Downloads klasörüne yazılamıyor");
        }
        boolean oldu = false;
        try {
            HttpURLConnection b = baglan("/api/dosya/" + Uri.encode(id) + "/" + no);
            InputStream girdi = b.getInputStream();
            OutputStream cikti = cozucu.openOutputStream(hedef);
            try {
                byte[] tampon = new byte[1 << 16];
                long toplam = 0;
                int n;
                while ((n = girdi.read(tampon)) > 0) {
                    cikti.write(tampon, 0, n);
                    toplam += n;
                }
                long beklenen = b.getContentLengthLong();
                if (beklenen >= 0 && toplam != beklenen) {
                    throw new IOException("dosya yarım kaldı");
                }
            } finally {
                cikti.close();
                girdi.close();
                b.disconnect();
            }
            bilgi.clear();
            bilgi.put(MediaStore.MediaColumns.IS_PENDING, 0);
            cozucu.update(hedef, bilgi, null, null);
            oldu = true;
        } finally {
            if (!oldu) {
                cozucu.delete(hedef, null, null);
            }
        }
        return hedef;
    }
}
