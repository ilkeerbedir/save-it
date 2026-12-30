# Save It!

[English](./README.md) · [Türkçe](./README.tr.md) · **Deutsch**

[![Neuestes Release](https://img.shields.io/github/v/release/ilkeerbedir/save-it?label=Release&color=e6121c)](https://github.com/ilkeerbedir/save-it/releases/latest) [![Lizenz: GPLv3](https://img.shields.io/badge/Lizenz-GPLv3-4b4e55)](./LICENSE)

![Save It! auf dem Handy: ein laufender Download im Instagram-Tab, die letzten Downloads in den Tabs YouTube und Reddit](./gorseller/kapak.png)

Ich habe Save It! entwickelt, um Videos von YouTube, Instagram, X, TikTok und Reddit ohne Werbung und in der gewünschten Qualität herunterzuladen.

Wenn ich direkt in Instagram herunterlade, ist ein Wasserzeichen im Video, und auf Downloadseiten musste ich eine Million Werbevideos ansehen. Am Ende habe ich beschlossen, selbst eine App zu entwickeln. Sie hat keine Werbung und ich wähle die Qualität selbst.

Link kopieren, Instagram schließen, zur Download-App wechseln: Wer macht sich ehrlich gesagt die Mühe? Das passt nicht wirklich zur Doomscrolling-Kultur der heutigen Gesellschaft, und ich wollte auch nicht derjenige sein, der es macht. Deshalb verlasse ich Instagram gar nicht: Ich tippe auf „Teilen“, wähle Save It! aus und das Video wird im Hintergrund heruntergeladen.

## Funktionen

- Speichert Videos als MP4 (bis 4K) oder WebM, oder nur den Ton als MP3. Wenn es kein WebM gibt, wird das Video als MP4 gespeichert.
- Lädt Videos über das Teilen-Menü herunter, ohne die App zu öffnen. Format und Qualität dafür findest du in den Einstellungen unter „Paylaşım“ (Teilen).
- Lädt weiter, wenn der Bildschirm aus ist oder eine andere App offen ist. Wenn Android die App beendet, startet der Download neu, sobald du die App öffnest oder ein Video teilst.
- Zeigt die Downloads jeder Plattform in einem eigenen Tab. Ein Punkt am Tab bedeutet: Dort wird gerade ein Video geladen oder es ist ein neues da.
- Speichert die Dateien im normalen Download-Ordner. In der App steht nur eine Liste.

| Download | Liste | Optionen |
| :---: | :---: | :---: |
| <img src="./gorseller/indirme.gif" width="260" alt="Ein Link wird eingefügt, das Video wird geladen und erscheint in der Liste"> | <img src="./gorseller/indirilenler.png" width="260" alt="Die Downloads aller Plattformen in einer Liste, darüber die Auswahl der Plattform und die Suche"> | <img src="./gorseller/paylasim.png" width="260" alt="Der Tab Paylaşım (Teilen) in den Einstellungen: ohne Nachfrage herunterladen, Format und Qualität"> |

Die Bilder kommen aus der App selbst, die Videos in der Liste sind Beispiele. Die Oberfläche gibt es nur auf Türkisch. Die Änderungen in jeder Version stehen in [SURUMLER.md](./SURUMLER.md), auch auf Türkisch.

## Unterstützte Links

| Plattform | Links, die funktionieren |
| --- | --- |
| YouTube | `youtube.com/watch`, `/shorts/`, `/live/`, `youtu.be` |
| Instagram | `/p/`, `/reel/`, `/tv/`, `/share/` |
| X | Beiträge auf `x.com` und `twitter.com` (`/status/`) |
| TikTok | `/@name/video/`, `vm.tiktok.com`, `vt.tiktok.com` |
| Reddit | `/r/.../comments/`, `/s/`, `redd.it`, `v.redd.it` |

Links zu Profilen und Playlists funktionieren nicht. Einen Livestream kann man erst herunterladen, wenn er zu Ende ist.

## So funktioniert es

```mermaid
---
config:
  flowchart:
    rankSpacing: 28
    nodeSpacing: 24
---
flowchart TD
    A[Eingefügter Link] --> C[Save It!<br>erkennt die Seite]
    B[Teilen-Menü] --> C
    C --> D[yt-dlp<br>lädt das Video]
    D --> E[ffmpeg<br>macht die Datei fertig]
    E --> F[Download-Ordner]
```

Bei hoher Qualität kommen Ton und Bild meistens als zwei Dateien, und ffmpeg fügt sie zusammen. Wenn du MP3 wählst, nimmt es nur den Ton aus dem Video.

## Installation auf Android

Du brauchst Android 10 oder neuer und ein Handy mit 64-Bit-ARM-Prozessor.

1. Lade die APK aus dem [neuesten Release](https://github.com/ilkeerbedir/save-it/releases/latest) herunter.
2. Öffne die Datei. Android fragt nach einer Erlaubnis für diese Quelle, weil die App nicht im Play Store ist.
3. Installiere neue Versionen über die alte. Die Liste der Downloads bleibt.

Eine App für das iPhone gibt es nicht.

## Auf dem Computer benutzen

Das Programm läuft auf dem Computer und du benutzt es im Browser. Du brauchst Python 3.10 oder neuer.

![Save It! auf dem Computer, im Browser geöffnet](./gorseller/bilgisayar.png)

Unter Windows machst du einen Doppelklick auf `video-indirici/baslat.bat`. Die Datei installiert die Pakete und aktualisiert sie bei jedem Start. Handys im gleichen WLAN können sich dann auch verbinden.

So installierst du es selbst:

```bash
pip install -U flask "yt-dlp[default,curl-cffi,deno]" imageio-ffmpeg
python video-indirici/video_indirici.py
```

Öffne danach `http://localhost:8080`.

| Option | Was sie macht |
| --- | --- |
| `--ag` | Handys im gleichen WLAN können das Programm auch benutzen |
| `--tarayici firefox` | Benutzt deine Anmeldung aus Firefox für Videos, die ein Konto brauchen |
| `--port 9000` | Benutzt einen anderen Port, normal ist 8080 |

> [!WARNING]
> Mit `--ag` zeigt das Programm eine Adresse, die mit `?k=` und einem Schlüssel endet. Jeder mit dieser Adresse kann das Programm benutzen, also gib sie nicht weiter. Die Verbindung ist nicht verschlüsselt. Benutze sie nicht in einem öffentlichen WLAN.

## Bekannte Grenzen

- Manche Videos sieht man nur mit einem Konto. Auf Android erscheint dann für Instagram, X, TikTok und Reddit der Knopf „Giriş yap“ (Anmelden). Auf dem Computer brauchst du `--tarayici`.
- Wenn eine der Seiten etwas ändert, können Downloads von dort nicht funktionieren, bis es ein Update für yt-dlp gibt. Die Android-App sucht selbst nach einer neuen Version.

## Ordner

| Pfad | Inhalt |
| --- | --- |
| `video-indirici/video_indirici.py` | Das Python-Programm: erkennt den Link, lädt das Video herunter und speichert die Liste |
| `video-indirici/arayuz/` | Die Oberfläche (HTML, CSS, JavaScript), Schriften und Logo |
| `video-indirici/arayuz/tasarim.js` | Farben, Tabs, Texte und Tab-Logos |
| `android/java/` | Android-Bildschirm, Teilen-Menü, Downloads im Hintergrund und Benachrichtigungen |
| `android/python/` | Der Teil auf dem Handy, das Update für yt-dlp und die Verbindung, die wie ein Browser aussieht |
| `android/derle.sh` | Das Skript, das die APK baut (Linux) |
| `gorseller/` | Die Screenshots in der README |

## APK bauen

`android/derle.sh` braucht diese Teile unter `/tmp/apk`. Sie sind zu groß für das Repository:

- Python 3.12, ffmpeg und QuickJS für arm64 aus [youtubedl-android](https://github.com/yausername/youtubedl-android)
- `android-34/android.jar` aus [Sable/android-platforms](https://github.com/Sable/android-platforms)
- die Bibliothek aus dem Android-Paket von `curl_cffi` 0.17.1. Ihre Abhängigkeit heißt hier `libpython3.so`, damit sie mit jeder Python-Version lädt.
- `yt-dlp[default]`, `flask` und `certifi` in `/tmp/apk/site`, installiert mit `pip install --target`

Werkzeuge: JDK, `aapt2`, `dalvik-exchange`, `zipalign`, `apksigner`, Python 3.12 und `pyelftools`.

Der Schlüssel für die Signatur ist nicht in diesem Repository. Das Skript sucht `imza.p12` und `sifre.txt` in `~/save-it-imza` oder in dem Ordner aus `IMZA_KLASORU`. Eine APK mit einem anderen Schlüssel kann man nicht über die veröffentlichte App installieren.

## Daten und Sicherheit

- Die Liste der Downloads, der Schlüssel für den Zugang und die Cookies liegen nicht im Projektordner. Unter Windows sind sie in `%LOCALAPPDATA%\Save It`, unter Linux in `~/.local/share/save-it` und auf dem Handy im eigenen Speicher der App.
- Das Programm akzeptiert nur Links von den fünf Seiten.
- Neue Versionen von yt-dlp kommen von PyPI.

## Lizenz

[GPLv3](./LICENSE). Auch youtubedl-android und ffmpeg in der APK brauchen diese Lizenz. yt-dlp steht unter der Unlicense, Flask unter BSD-3-Clause und curl_cffi unter MIT. Die Lizenzen von Roboto und Open Sans sind in `video-indirici/arayuz/yazi/`. Die Logos der Plattformen gehören ihren Besitzern und stehen nicht unter der GPLv3.

Lade nur Videos herunter, die du herunterladen darfst.
