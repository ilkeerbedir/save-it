package com.ilker.indirici;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.IBinder;

/** Video inerken başka uygulamaya geçilse de indirme sürsün diye bildirimle ayakta kalır. */
public final class IndirmeServisi extends Service {

    private static final String KANAL = "indirme";

    // İkisine de sadece ana iş parçacığından dokunulur.
    private static boolean istenen;
    private static boolean ayakta;

    /** Değişiklik olduysa true döndürür. */
    static boolean ayarla(Context c, boolean calissin) {
        if (istenen == calissin) {
            return false;
        }
        istenen = calissin;
        Intent servis = new Intent(c, IndirmeServisi.class);
        if (!calissin) {
            // Henüz açılmadıysa onStartCommand kendisi kapatır; erken durdurmak uygulamayı çökertir.
            if (ayakta) {
                c.stopService(servis);
            }
            return true;
        }
        try {
            c.startForegroundService(servis);
        } catch (RuntimeException e) {
            // Uygulama arkadayken Android izin vermeyebilir; indirme yine de sürer.
            android.util.Log.w("Indirici", "servis başlamadı", e);
        }
        return true;
    }

    @Override
    public int onStartCommand(Intent niyet, int bayrak, int no) {
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        nm.createNotificationChannel(
                new NotificationChannel(KANAL, "İndirmeler", NotificationManager.IMPORTANCE_LOW));
        PendingIntent ac = PendingIntent.getActivity(
                this, 0, new Intent(this, AnaEkran.class), PendingIntent.FLAG_IMMUTABLE);
        Notification bildirim = new Notification.Builder(this, KANAL)
                .setSmallIcon(R.drawable.bildirim)
                .setContentTitle("Save It! indiriyor")
                .setContentIntent(ac)
                .setOngoing(true)
                .build();
        startForeground(1, bildirim, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        ayakta = true;
        if (!istenen) {
            stopSelf();
        }
        return START_NOT_STICKY;
    }

    @Override
    public void onDestroy() {
        ayakta = false;
        super.onDestroy();
    }

    /** Android 15 bu tür servislere süre sınırı koyuyor; dolunca kapanmazsa uygulama çöker. */
    public void onTimeout(int no, int tur) {
        stopSelf();
    }

    @Override
    public IBinder onBind(Intent niyet) {
        return null;
    }
}
