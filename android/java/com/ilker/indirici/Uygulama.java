package com.ilker.indirici;

import android.app.Application;

/** Ekran, paylaş menüsü ve servis hangi sırayla açılırsa açılsın dil hazır olsun. */
public final class Uygulama extends Application {

    @Override
    public void onCreate() {
        super.onCreate();
        Dil.hazirla(this);
    }
}
