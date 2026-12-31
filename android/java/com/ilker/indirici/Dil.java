package com.ilker.indirici;

import android.content.Context;
import android.content.SharedPreferences;
import android.content.res.Configuration;
import android.content.res.Resources;
import android.os.LocaleList;

import java.util.Arrays;
import java.util.List;
import java.util.Locale;

/** Uygulamanın dili. Ayarlar'dan seçilmediyse telefonun dilleri arasından ilk tanınan, hiçbiri yoksa İngilizce. */
final class Dil {

    private static final List<String> DILLER = Arrays.asList("tr", "en", "de");

    private static Context uygulama;
    private static Context yerel;       // yazıların okunduğu dil
    private static String yerelKod;

    private Dil() {
    }

    static void hazirla(Context c) {
        uygulama = c.getApplicationContext();
    }

    private static SharedPreferences kayit() {
        return uygulama.getSharedPreferences("dil", Context.MODE_PRIVATE);
    }

    static String secim() {
        return kayit().getString("secim", "");
    }

    static void sec(String kod) {
        kayit().edit().putString("secim", DILLER.contains(kod) ? kod : "").apply();
    }

    static String kod() {
        String secim = secim();
        if (!secim.isEmpty()) {
            return secim;
        }
        LocaleList telefon = Resources.getSystem().getConfiguration().getLocales();
        for (int i = 0; i < telefon.size(); i++) {
            if (DILLER.contains(telefon.get(i).getLanguage())) {
                return telefon.get(i).getLanguage();
            }
        }
        return "en";
    }

    static synchronized String yazi(int no, Object... degerler) {
        String kod = kod();
        if (!kod.equals(yerelKod)) {
            Configuration ayar = new Configuration();
            ayar.setLocale(new Locale(kod));
            yerel = uygulama.createConfigurationContext(ayar);
            yerelKod = kod;
        }
        return yerel.getString(no, degerler);
    }
}
