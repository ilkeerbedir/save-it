package com.ilker.indirici;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.widget.Toast;

/** Paylaş menüsündeki "Save It!". Kendisi görünmez: linki arka plana verir ve hemen kapanır, kullanıcı bulunduğu uygulamada kalır. */
public final class PaylasEkrani extends Activity {

    @Override
    protected void onCreate(Bundle kayit) {
        super.onCreate(kayit);
        CharSequence yazi = getIntent() == null ? null : getIntent().getCharSequenceExtra(Intent.EXTRA_TEXT);
        String metin = yazi == null ? "" : yazi.toString();
        if (!metin.contains("http")) {
            Toast.makeText(this, "Burada bir link yok", Toast.LENGTH_SHORT).show();
        } else if (ArkaIndirici.hemenMi(this)) {
            boolean yeni = ArkaIndirici.paylas(this, metin);
            Toast.makeText(this, yeni ? "Save It! indiriyor" : "Bu video zaten iniyor", Toast.LENGTH_SHORT).show();
        } else {
            startActivity(AnaEkran.linkle(this, metin, true).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        }
        finish();
    }
}
