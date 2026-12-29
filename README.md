# Save It!

YouTube, Instagram, X ve TikTok linkinden video indiren kişisel uygulama. Reklam yok, video doğrudan telefonun Downloads klasörüne iner.

İki şekilde çalışır:

- **Android:** Her şey telefonun içinde çalışan bir APK (Android 10 ve üstü, 64 bit ARM).
- **Bilgisayar:** Program bilgisayarda çalışır, arayüzü bilgisayarın ya da aynı Wi-Fi'daki telefonun tarayıcısında açılır.

Android'de en kısa yol Paylaş menüsü: beğendiğin videoda Paylaş'a bas, Save It!'i seç. Uygulama açılmadan arkada iner. Biçimi ve kalitesi Ayarlar'daki Paylaşım sekmesinde.

Son sürüm **2.7**. Nelerin değiştiği [SURUMLER.md](SURUMLER.md) dosyasında, APK [Releases](https://github.com/ilkeerbedir/save-it/releases) sayfasında.

## Bilgisayarda çalıştırma

Windows'ta `video-indirici/baslat.bat` dosyasına çift tıkla. Gerekenleri kendi kurar, sadece Python 3.10 ya da üstünü ister. Elle kurmak için:

```
pip install -U flask "yt-dlp[default,curl-cffi,deno]" imageio-ffmpeg
python video-indirici/video_indirici.py          # sadece bu bilgisayar
python video-indirici/video_indirici.py --ag     # aynı Wi-Fi'daki telefon da
```

`--ag` ile açınca ekranda `?k=` ile biten bir adres yazar. O adresi bilen herkes programı kullanabilir, kimseye verme. Bağlantı ev ağının içinde şifresizdir, ortak Wi-Fi'da kullanma.

## Klasörler

| Klasör | İçinde ne var |
| --- | --- |
| `video-indirici/video_indirici.py` | Linki tanıyan, videoyu indiren ve geçmişi tutan Python programı |
| `video-indirici/arayuz/` | Ekran (HTML, CSS, JavaScript), yazı tipleri, logo |
| `video-indirici/arayuz/tasarim.js` | Renkler, sekmeler, metinler, sekme logoları |
| `android/java/` | Android ekranı, Paylaş menüsü, arka planda indiren ve kaydeden kod, indirme bildirimi |
| `android/python/` | Telefondaki motor, yt-dlp güncelleyicisi, tarayıcı gibi bağlanan katman |
| `android/derle.sh` | APK'yı derleyen betik (Linux) |

## APK derleme

`android/derle.sh`, parçaların `/tmp/apk` altında hazır olmasını bekler. Bu parçalar büyük olduğu için depoda yok:

- [youtubedl-android](https://github.com/yausername/youtubedl-android) içindeki arm64 Python 3.12, ffmpeg ve QuickJS dosyaları
- [Sable/android-platforms](https://github.com/Sable/android-platforms) içindeki `android-34/android.jar`
- `curl_cffi` 0.17.1 Android paketindeki kitaplık (Python sürümünden bağımsız yüklensin diye bağımlılık adı `libpython3.so` yapıldı)
- `/tmp/apk/site`: `pip install --target` ile kurulan `yt-dlp[default]`, `flask` ve `certifi`

Araçlar: JDK, `aapt2`, `dalvik-exchange`, `zipalign`, `apksigner`, Python 3.12, `pyelftools`.

İmza anahtarı bu depoda **yoktur**. Betik onu `~/save-it-imza` klasöründe arar (`imza.p12` ve `sifre.txt`), başka bir yer için `IMZA_KLASORU` değişkenini ayarla. Başka anahtarla imzalanan APK, telefondaki uygulamanın üstüne kurulmaz.

## Güvenlik

- Geçmiş, giriş anahtarı ve oturum çerezleri proje klasöründe durmaz. Bilgisayarda `%LOCALAPPDATA%\Save It` (Linux'ta `~/.local/share/save-it`), telefonda uygulamanın kendi alanındadır.
- Program sadece dört sitenin linkini kabul eder.
- yt-dlp'nin yeni sürümleri resmî kaynağı PyPI'dan iner.

## Lisans

Kod [GPLv3](LICENSE) ile lisanslı. APK'nın içindeki youtubedl-android ve ffmpeg de bu lisansı gerektirir. yt-dlp Unlicense, Flask BSD-3-Clause, curl_cffi MIT lisanslıdır. Roboto ve Open Sans'ın lisansları `video-indirici/arayuz/yazi/` içindedir. Platform logoları sahiplerine aittir ve GPLv3 kapsamında değildir.

Sadece indirme hakkın olan videoları indir.
