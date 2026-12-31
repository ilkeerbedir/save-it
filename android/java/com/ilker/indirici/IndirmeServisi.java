package com.ilker.indirici;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.widget.Toast;

/** Video inerken başka uygulamaya geçilse de indirme sürsün diye bildirimle ayakta kalır. Biten indirmeleri de haber verir. */
public final class IndirmeServisi extends Service {

    private static final String KANAL = "indirme";
    private static final String KANAL_BITEN = "biten";
    private static final int SUREN = 1;

    // Bunlara sadece ana iş parçacığından dokunulur.
    private static boolean istenen;
    private static boolean ayakta;
    private static int sonrakiNo = SUREN + 1;

    static void calis(Context c, boolean calissin) {
        istenen = calissin;
        Intent servis = new Intent(c, IndirmeServisi.class);
        if (!calissin) {
            // Henüz açılmadıysa onStartCommand kendisi kapatır; erken durdurmak uygulamayı çökertir.
            if (ayakta) {
                ayakta = false;   // hemen ardından gelen iş, kapanmakta olan servise güvenmesin
                c.stopService(servis);
            }
            return;
        }
        if (ayakta) {
            return;
        }
        try {
            c.startForegroundService(servis);
        } catch (RuntimeException e) {
            // Uygulama arkadayken Android izin vermeyebilir; indirme yine de sürer.
            android.util.Log.w("Indirici", "servis başlamadı", e);
        }
    }

    // ------------------------------------------------------------ bildirimler

    private static NotificationManager yonetici(Context c) {
        NotificationManager nm = (NotificationManager) c.getSystemService(NOTIFICATION_SERVICE);
        nm.createNotificationChannel(
                new NotificationChannel(KANAL, Dil.yazi(R.string.kanal_suren), NotificationManager.IMPORTANCE_LOW));
        nm.createNotificationChannel(
                new NotificationChannel(KANAL_BITEN, Dil.yazi(R.string.kanal_biten), NotificationManager.IMPORTANCE_LOW));
        return nm;
    }

    private static Notification surenBildirim(Context c, String baslik, String yazi, int yuzde) {
        Notification.Builder b = new Notification.Builder(c, KANAL)
                .setSmallIcon(R.drawable.bildirim)
                .setContentTitle(baslik)
                .setContentText(yazi)
                .setContentIntent(PendingIntent.getActivity(
                        c, 0, new Intent(c, AnaEkran.class), PendingIntent.FLAG_IMMUTABLE))
                .setOnlyAlertOnce(true)
                .setOngoing(true);
        if (yuzde >= 0) {
            b.setProgress(100, yuzde, yuzde == 0);
        }
        if (Build.VERSION.SDK_INT >= 31) {
            b.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE);
        }
        return b.build();
    }

    static void ilerleme(Context c, String baslik, String yazi, int yuzde) {
        if (ayakta) {
            yonetici(c).notify(SUREN, surenBildirim(c, baslik, yazi, yuzde));
        }
    }

    /** Video kaydedildi: dokununca açılır. */
    static void bitti(Context c, String baslik, String yazi, Uri dosya, String tur) {
        Intent ac = new Intent(Intent.ACTION_VIEW).setDataAndType(dosya, tur)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
        haberVer(c, baslik, yazi, ac, Dil.yazi(R.string.kaydedildi), true);
    }

    /**
     * İnmedi: dokununca link uygulamada yeniden denenir, gerekirse orada giriş yapılır.
     * İş ekrandan başlatıldıysa orada "Tekrar dene" kartı durur, o zaman sadece uygulama açılır.
     */
    static void olmadi(Context c, String neden, String metin, boolean kartVar) {
        haberVer(c, Dil.yazi(R.string.inmedi), neden, kartVar ? new Intent(c, AnaEkran.class) : AnaEkran.linkle(c, metin, false), neden, !kartVar);
    }

    private static void haberVer(final Context c, final String baslik, final String yazi, final Intent ac, final String kisa,
                                 final boolean ekrandaDaSoyle) {
        new Handler(Looper.getMainLooper()).post(new Runnable() {
            @Override
            public void run() {
                // Uygulama zaten ekrandaysa bildirim kalabalık eder, kısa yazı yeter.
                if (ekrandaDaSoyle || !AnaEkran.ondeMi()) {
                    Toast.makeText(c, kisa, Toast.LENGTH_LONG).show();
                }
                if (AnaEkran.ondeMi()) {
                    return;
                }
                int no = sonrakiNo++;
                yonetici(c).notify(no, new Notification.Builder(c, KANAL_BITEN)
                        .setSmallIcon(R.drawable.bildirim)
                        .setContentTitle(baslik)
                        .setContentText(yazi)
                        .setStyle(new Notification.BigTextStyle().bigText(yazi))
                        .setContentIntent(PendingIntent.getActivity(
                                c, no, ac, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT))
                        .setAutoCancel(true)
                        .build());
            }
        });
    }

    // ------------------------------------------------------------ servis

    @Override
    public int onStartCommand(Intent niyet, int bayrak, int no) {
        yonetici(this);
        startForeground(SUREN, surenBildirim(this, Dil.yazi(R.string.indiriyor), Dil.yazi(R.string.hazirlaniyor), -1),
                ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        ayakta = true;
        if (!istenen) {
            ayakta = false;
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
