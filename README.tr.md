# Save It!

[English](./README.md) · **Türkçe** · [Deutsch](./README.de.md)

[![Son sürüm](https://img.shields.io/github/v/release/ilkeerbedir/save-it?label=s%C3%BCr%C3%BCm&color=e6121c)](https://github.com/ilkeerbedir/save-it/releases/latest) [![Lisans: GPLv3](https://img.shields.io/badge/lisans-GPLv3-4b4e55)](./LICENSE)

![Save It! telefonda: Instagram sekmesinde inen bir video, YouTube ve Reddit sekmelerinde son indirilenler](./gorseller/tr/kapak.png)

Save It!'i YouTube, Instagram, X, TikTok ve Reddit'ten reklam izlemeden, istediğim kalitede video indirmek için geliştirdim.

Instagram'dan direkt indirince filigran koyuyor, sitelerden indirince de milyon tane reklam izliyordum. En sonunda kendi uygulamamı geliştirmeye karar verdim. Reklam yok, kaliteyi kendim seçiyorum.

Linki kopyala, Instagram'ı kapat çık, indirme uygulamasına git, kim uğraşacak açıkçası. Günümüz toplumundaki doomscrolling anlayışına oldukça ters ve uğraşacak kişi de ben değildim. O yüzden Instagram'dan hiç çıkmıyorum, Paylaş'tan Save It!'i seçiyorum, video arkada iniyor.

## Özellikler

- 4K'ya kadar MP4, WebM ya da sadece ses olarak MP3 indiriyor. Videonun WebM'i yoksa MP4 iniyor.
- Paylaş menüsünden, uygulamayı açmadan indiriyor. Bunun biçimi ve kalitesi Ayarlar'daki Paylaşım sekmesinde.
- Ekran kapansa da başka uygulamaya geçsen de indirme sürüyor. Android uygulamayı kapatırsa indirme, uygulamayı bir daha açtığında ya da yeni bir video paylaştığında baştan başlıyor.
- Her platformun indirilenleri kendi sekmesinde. Bir sekmede nokta varsa orada bir video iniyor ya da yeni inmiş demektir.
- Dosyalar telefonun normal Downloads klasörüne gidiyor, uygulamada sadece listesi duruyor.
- Arayüz Türkçe, İngilizce ve Almanca. Telefonun ya da tarayıcının diliyle açılıyor, Ayarlar'dan değiştirilebiliyor.

<table>
<tr>
<td width="50%" align="center" valign="top"><b>Paylaş menüsü</b><br><br><img src="./gorseller/tr/paylas.gif" width="100%" alt="Bir video uygulamasında Paylaş'a basılıyor, menüden Save It! seçiliyor ve video arkada inerken sıradaki videoya geçiliyor"><br>Paylaş'tan Save It!'i seçince video arkada iniyor, uygulama açılmıyor. Bu animasyon temsili, menü telefondan telefona değişiyor.</td>
<td width="50%" align="center" valign="top"><b>Link yapıştırma</b><br><br><img src="./gorseller/tr/indirme.gif" width="100%" alt="Link yapıştırılıyor, video iniyor ve listeye ekleniyor"><br>Linki yapıştırıp indirme düğmesine basınca video iniyor ve o sekmenin listesine ekleniyor.</td>
</tr>
<tr>
<td width="50%" align="center" valign="top"><b>Doğru sekme</b><br><br><img src="./gorseller/tr/sekme.gif" width="100%" alt="YouTube sekmesine TikTok linki yapıştırılıyor, uygulama TikTok sekmesine geçiyor ve inen video sekmede nokta olarak görünüyor"><br>Yapıştırılan link başka bir platformunsa uygulama o platformun sekmesine geçiyor. Sekmedeki nokta orada bir video indiğini gösteriyor.</td>
<td width="50%" align="center" valign="top"><b>Sadece ses</b><br><br><img src="./gorseller/tr/mp3.gif" width="100%" alt="Biçim MP3, kalite 320 kbps seçiliyor ve videonun sesi iniyor"><br>Biçim MP3 olunca video kalitesi yerine ses kalitesi seçiliyor.</td>
</tr>
<tr>
<td width="50%" align="center" valign="top"><b>Arama</b><br><br><img src="./gorseller/tr/arama.gif" width="100%" alt="Bütün indirilenlerde göl kelimesi aranıyor, sonra sadece Reddit'ten inenler gösteriliyor"><br>Bütün platformların indirilenleri bir arada görülebiliyor. Başlığa göre aranıyor, platforma göre ayrılıyor.</td>
<td width="50%" align="center" valign="top"><b>Ayarlar</b><br><br><img src="./gorseller/tr/ayarlar.gif" width="100%" alt="Ayarlar'ın Paylaşım sekmesinde kalite ve biçim değiştiriliyor, Sormadan indir kapatılıp açılıyor"><br>Paylaş menüsünden inecek videoların biçimi ve kalitesi. "Sormadan indir" kapalıysa uygulama açılıyor, biçimi orada seçiyorsun.</td>
</tr>
</table>

Paylaş menüsü dışındaki görüntüler uygulamanın kendi arayüzünden, içlerindeki videolar örnek. Hangi sürümde ne değiştiği [SURUMLER.md](./SURUMLER.md) dosyasında.

## Hangi linkler çalışıyor

| Platform | Tanıdığı linkler |
| --- | --- |
| YouTube | `youtube.com/watch`, `/shorts/`, `/live/`, `youtu.be` |
| Instagram | `/p/`, `/reel/`, `/tv/`, `/share/` |
| X | `x.com` ve `twitter.com` gönderileri (`/status/`) |
| TikTok | `/@kullanıcı/video/`, `vm.tiktok.com`, `vt.tiktok.com` |
| Reddit | `/r/.../comments/`, `/s/`, `redd.it`, `v.redd.it` |

Profil ve oynatma listesi linkleri çalışmıyor. Canlı yayın da ancak bittikten sonra iniyor.

## Nasıl çalışıyor

```mermaid
---
config:
  flowchart:
    rankSpacing: 28
    nodeSpacing: 24
---
flowchart TD
    A[Yapıştırılan link] --> C[Save It!<br>siteyi tanır]
    B[Paylaş menüsü] --> C
    C --> D[yt-dlp<br>videoyu indirir]
    D --> E[ffmpeg<br>dosyayı hazırlar]
    E --> F[Downloads klasörü]
```

Yüksek kalitede ses ve görüntü çoğu zaman ayrı dosyalar olarak geliyor, ffmpeg bunları birleştiriyor. MP3 seçilirse videodan sadece sesi alıyor.

## Android'e kurulum

Android 10 ya da üstü ve 64 bit ARM bir telefon gerekiyor.

1. APK'yı [son sürümden](https://github.com/ilkeerbedir/save-it/releases/latest) indir.
2. Dosyayı aç. Uygulama Play Store'da olmadığı için Android bu kaynaktan yükleme izni ister.
3. Yeni sürümleri eskisinin üstüne kur, indirilenler listesi kalır.

iPhone uygulaması yok.

## Bilgisayarda çalıştırma

Program bilgisayarda çalışır, tarayıcıdan kullanırsın. Python 3.10 ya da üstü gerekiyor.

![Save It! bilgisayarda, tarayıcıda açık: 4K seçiliyor ve iki video aynı anda iniyor](./gorseller/tr/bilgisayar.gif)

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

> [!WARNING]
> `--ag` ile açınca ekranda `?k=` ve bir anahtarla biten bir adres yazar. O adresi bilen herkes programı kullanabilir, o yüzden kimseye verme. Bağlantı şifreli değil, ortak Wi-Fi'da kullanma.

## Bilinen sınırlar

- Bazı videolar sadece hesapla görünüyor. Android'de Instagram, X, TikTok ve Reddit için "Giriş yap" düğmesi çıkar, bilgisayarda `--tarayici` gerekir.
- Sitelerden biri bir şeyi değiştirince yt-dlp güncellenene kadar oradan indirme bozulabilir. Android uygulaması yeni sürüme kendisi bakıyor.

Hesap isteyen bir videoda telefonda şöyle oluyor. Giriş yaptıktan sonra indirme kendiliğinden yeniden başlıyor, arada açılan giriş sayfası animasyonda yok.

<img src="./gorseller/tr/giris.gif" width="300" alt="X'teki bir video giriş istiyor, Giriş yap düğmesine basılıyor ve indirme yeniden başlıyor">

## Klasörler

| Yol | İçinde ne var |
| --- | --- |
| `video-indirici/video_indirici.py` | Linki tanıyan, videoyu indiren ve listeyi tutan Python programı |
| `video-indirici/arayuz/` | Arayüz (HTML, CSS, JavaScript), yazı tipleri ve logo |
| `video-indirici/arayuz/tasarim.js` | Renkler, sekmeler, metinler ve sekme logoları |
| `video-indirici/arayuz/diller.js` | İngilizce ve Almanca çeviriler |
| `android/java/` | Android ekranı, Paylaş menüsü, arka planda indirme ve bildirimler |
| `android/python/` | Telefonda çalışan kısım, yt-dlp güncelleyicisi ve tarayıcı gibi bağlanan katman |
| `android/derle.sh` | APK'yı derleyen betik (Linux) |
| `gorseller/` | README'deki görüntüler ve animasyonlar |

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
