# Save It!

[English](./README.md) · **Türkçe** · [Deutsch](./README.de.md)

Save It!'i YouTube, Instagram, X, TikTok ve Reddit'ten reklam izlemeden, istediğim kalitede video indirmek için geliştirdim.

Instagram'dan direkt indirince filigran koyuyor, sitelerden indirince de milyon tane reklam izliyordum. En sonunda kendi uygulamamı geliştirmeye karar verdim. Reklam yok, kaliteyi kendim seçiyorum.

Linki kopyala, Instagram'ı kapat çık, indirme uygulamasına git, kim uğraşacak açıkçası. Günümüz toplumundaki doomscrolling anlayışına oldukça ters ve uğraşacak kişi de ben değildim. O yüzden Instagram'dan hiç çıkmıyorum, Paylaş'tan Save It!'i seçiyorum, video arkada iniyor.

## Özellikler

- 4K'ya kadar MP4, WebM ya da sadece ses olarak MP3 indiriyor. Videonun WebM'i yoksa MP4 iniyor.
- Paylaş menüsünden, uygulamayı açmadan indiriyor. Bunun biçimi ve kalitesi Ayarlar'daki Paylaşım sekmesinde.
- Ekran kapansa da başka uygulamaya geçsen de indirme sürüyor. Android uygulamayı kapatırsa indirme, uygulamayı bir daha açtığında ya da yeni bir video paylaştığında baştan başlıyor.
- Her platformun indirilenleri kendi sekmesinde. Bir sekmede nokta varsa orada bir video iniyor ya da yeni inmiş demektir.
- Dosyalar telefonun normal Downloads klasörüne gidiyor, uygulamada sadece listesi duruyor.

Arayüz sadece Türkçe. Hangi sürümde ne değiştiği [SURUMLER.md](./SURUMLER.md) dosyasında.

## Android'e kurulum

Android 10 ya da üstü ve 64 bit ARM bir telefon gerekiyor.

1. APK'yı [son sürümden](https://github.com/ilkeerbedir/save-it/releases/latest) indir.
2. Dosyayı aç. Uygulama Play Store'da olmadığı için Android bu kaynaktan yükleme izni ister.
3. Yeni sürümleri eskisinin üstüne kur, indirilenler listesi kalır.

iPhone uygulaması yok.

## Bilgisayarda çalıştırma

Program bilgisayarda çalışır, tarayıcıdan kullanırsın. Python 3.10 ya da üstü gerekiyor.

Windows'ta `video-indirici/baslat.bat` dosyasına çift tıkla. Paketleri kurar, her açılışta günceller ve aynı Wi-Fi'daki telefonların da bağlanmasına izin verir.

Elle kurmak için:

```bash
pip install -U flask "yt-dlp[default,curl-cffi,deno]" imageio-ffmpeg
python video-indirici/video_indirici.py
```

Sonra `http://localhost:8080` adresini aç.

| Seçenek | Ne yapar |
| --- | --- |
| `--ag` | Aynı Wi-Fi'daki telefonlar da kullanabilir |
| `--tarayici firefox` | Hesap isteyen videolar için Firefox'taki oturumunu kullanır |
| `--port 9000` | Başka bir port kullanır, normali 8080 |

`--ag` ile açınca ekranda `?k=` ve bir anahtarla biten bir adres yazar. O adresi bilen herkes programı kullanabilir, o yüzden kimseye verme. Bağlantı şifreli değil, ortak Wi-Fi'da kullanma.

## Bilinen sınırlar

- Bazı videolar sadece hesapla görünüyor. Android'de Instagram, X, TikTok ve Reddit için "Giriş yap" düğmesi çıkar, bilgisayarda `--tarayici` gerekir.
- Sitelerden biri bir şeyi değiştirince yt-dlp güncellenene kadar oradan indirme bozulabilir. Android uygulaması yeni sürüme kendisi bakıyor.

## Klasörler

| Yol | İçinde ne var |
| --- | --- |
| `video-indirici/video_indirici.py` | Linki tanıyan, videoyu indiren ve listeyi tutan Python programı |
| `video-indirici/arayuz/` | Arayüz (HTML, CSS, JavaScript), yazı tipleri ve logo |
| `video-indirici/arayuz/tasarim.js` | Renkler, sekmeler, metinler ve sekme logoları |
| `android/java/` | Android ekranı, Paylaş menüsü, arka planda indirme ve bildirimler |
| `android/python/` | Telefonda çalışan kısım, yt-dlp güncelleyicisi ve tarayıcı gibi bağlanan katman |
| `android/derle.sh` | APK'yı derleyen betik (Linux) |

## APK derleme

`android/derle.sh` şu parçaları `/tmp/apk` altında bekler. Depo için çok büyükler:

- [youtubedl-android](https://github.com/yausername/youtubedl-android) içindeki arm64 Python 3.12, ffmpeg ve QuickJS
- [Sable/android-platforms](https://github.com/Sable/android-platforms) içindeki `android-34/android.jar`
- `curl_cffi` 0.17.1 Android paketindeki kitaplık. Her Python sürümünde yüklensin diye bağımlılığının adı `libpython3.so` yapıldı.
- `/tmp/apk/site` içinde `pip install --target` ile kurulan `yt-dlp[default]`, `flask` ve `certifi`

Araçlar: JDK, `aapt2`, `dalvik-exchange`, `zipalign`, `apksigner`, Python 3.12 ve `pyelftools`.

İmza anahtarı bu depoda yok. Betik `imza.p12` ve `sifre.txt` dosyalarını `~/save-it-imza` klasöründe ya da `IMZA_KLASORU` ile verilen klasörde arar. Başka anahtarla imzalanan APK, yayındaki uygulamanın üstüne kurulmaz.

## Veriler ve güvenlik

- İndirilenler listesi, giriş anahtarı ve oturum çerezleri proje klasöründe durmaz. Windows'ta `%LOCALAPPDATA%\Save It`, Linux'ta `~/.local/share/save-it`, telefonda uygulamanın kendi alanındadır.
- Program sadece beş sitenin linkini kabul eder.
- yt-dlp'nin yeni sürümleri PyPI'dan iner.

## Lisans

[GPLv3](./LICENSE). APK'nın içindeki youtubedl-android ve ffmpeg de bu lisansı gerektiriyor. yt-dlp Unlicense, Flask BSD-3-Clause, curl_cffi MIT lisanslı. Roboto ve Open Sans'ın lisansları `video-indirici/arayuz/yazi/` içinde. Platform logoları sahiplerine ait ve GPLv3 kapsamında değil.

Sadece indirme hakkın olan videoları indir.
