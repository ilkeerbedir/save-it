# Save It!

**English** · [Türkçe](./README.tr.md) · [Deutsch](./README.de.md)

[![Latest release](https://img.shields.io/github/v/release/ilkeerbedir/save-it?label=release&color=e6121c)](https://github.com/ilkeerbedir/save-it/releases/latest) [![License: GPLv3](https://img.shields.io/badge/license-GPLv3-4b4e55)](./LICENSE)

![Save It! on a phone: a video downloading in the Instagram tab, recent downloads in the YouTube and Reddit tabs](./gorseller/en/kapak.png)

I built Save It! to download videos from YouTube, Instagram, X, TikTok and Reddit in the quality I want, without watching ads.

Downloading straight from Instagram leaves a watermark, and on download sites I had to watch a million ads. In the end I decided to build my own app. It has no ads and I pick the quality myself.

Copy the link, close Instagram, go to the download app. Honestly, who's going to bother? It's rather at odds with today's doomscrolling culture, and I wasn't going to be the one to do it. So I don't leave Instagram at all: I tap Share, choose Save It!, and it downloads in the background.

## Features

- Saves MP4 up to 4K, WebM, or only the sound as MP3. If a video has no WebM version, it saves MP4.
- Downloads from the Share menu without opening the app. The format and quality for this are in the settings, under "Sharing".
- Keeps downloading when the screen is off or another app is open. If Android closes the app, the download starts again the next time you open it or share a video.
- Shows the downloads of each platform in its own tab. A dot on a tab means that a video is downloading there or has just arrived.
- Saves the files to the normal Downloads folder. The app itself only keeps a list of them.
- The interface is available in English, German and Turkish. It starts in the language of the phone or the browser, and you can change it in the settings.

<table>
<tr>
<td width="50%" align="center" valign="top"><b>Share menu</b><br><br><img src="./gorseller/en/paylas.gif" width="100%" alt="Share is tapped in a video app, Save It! is chosen from the menu, and the next video is already playing while the first one downloads"><br>If you choose Save It! under Share, the video downloads in the background and the app doesn't open. This animation is only an illustration, the menu looks different on every phone.</td>
<td width="50%" align="center" valign="top"><b>Pasting a link</b><br><br><img src="./gorseller/en/indirme.gif" width="100%" alt="A link is pasted, the video downloads and appears in the list"><br>You paste the link and tap the download button. The video then appears in the list of that tab.</td>
</tr>
<tr>
<td width="50%" align="center" valign="top"><b>The right tab</b><br><br><img src="./gorseller/en/sekme.gif" width="100%" alt="A TikTok link is pasted in the YouTube tab, the app switches to the TikTok tab, and a dot on the tab shows the running download"><br>If the link belongs to another platform, the app switches to the tab of that platform. The dot on a tab shows that a video is downloading there.</td>
<td width="50%" align="center" valign="top"><b>Only the sound</b><br><br><img src="./gorseller/en/mp3.gif" width="100%" alt="MP3 and 320 kbps are selected, and the sound of a video is downloaded"><br>With MP3 as the format, you choose the sound quality instead of the video quality.</td>
</tr>
<tr>
<td width="50%" align="center" valign="top"><b>Search</b><br><br><img src="./gorseller/en/arama.gif" width="100%" alt="The word lake is searched in all downloads, then only the downloads from Reddit are shown"><br>You can see the downloads of all platforms together, search them by title or show only one platform.</td>
<td width="50%" align="center" valign="top"><b>Settings</b><br><br><img src="./gorseller/en/ayarlar.gif" width="100%" alt="In the Sharing tab of the settings, the quality and the format are changed, and Download without asking is turned off and on"><br>The format and quality for videos from the Share menu. If "Download without asking" is off, the app opens and you choose the format there.</td>
</tr>
</table>

Except for the Share menu, the pictures are from the app itself. The videos in them are samples. What changed in each version is in [SURUMLER.md](./SURUMLER.md), in Turkish.

## Supported links

| Platform | Links it accepts |
| --- | --- |
| YouTube | `youtube.com/watch`, `/shorts/`, `/live/`, `youtu.be` |
| Instagram | `/p/`, `/reel/`, `/tv/`, `/share/` |
| X | posts on `x.com` and `twitter.com` (`/status/`) |
| TikTok | `/@user/video/`, `vm.tiktok.com`, `vt.tiktok.com` |
| Reddit | `/r/.../comments/`, `/s/`, `redd.it`, `v.redd.it` |

Links to profiles and playlists don't work. A live stream can only be downloaded after it has ended.

## How it works

```mermaid
---
config:
  flowchart:
    rankSpacing: 28
    nodeSpacing: 24
---
flowchart TD
    A[Pasted link] --> C[Save It!<br>finds the site]
    B[Share menu] --> C
    C --> D[yt-dlp<br>downloads the video]
    D --> E[ffmpeg<br>prepares the file]
    E --> F[Downloads folder]
```

In high quality, the sound and the picture usually come as separate files, and ffmpeg puts them together. If you choose MP3, it only takes the sound from the video.

## Installation on Android

You need Android 10 or newer and a 64-bit ARM phone.

1. Download the APK from the [latest release](https://github.com/ilkeerbedir/save-it/releases/latest).
2. Open the file. Android asks for permission to install apps from this source, because the app isn't in the Play Store.
3. Install newer versions over the old one. The list of downloads stays.

There is no iPhone app.

## Running it on a computer

The program runs on the computer and you use it in the browser. You need Python 3.10 or newer.

![Save It! on a computer, open in the browser: 4K is selected and two videos download at the same time](./gorseller/en/bilgisayar.gif)

On Windows, double-click `video-indirici/baslat.bat`. It installs the packages, updates them on every start and also lets phones on the same Wi-Fi connect.

To install it by hand:

```bash
pip install -U flask "yt-dlp[default,curl-cffi,deno]" imageio-ffmpeg
python video-indirici/video_indirici.py
```

Then open `http://localhost:8080`.

| Option | What it does |
| --- | --- |
| `--ag` | Phones on the same Wi-Fi can use it too |
| `--tarayici firefox` | Uses your login from Firefox for videos that need an account |
| `--port 9000` | Uses another port, the default is 8080 |

> [!WARNING]
> With `--ag`, the program prints an address that ends with `?k=` and a key. Anyone who has this address can use the program, so don't share it. The connection isn't encrypted. Don't use it on public Wi-Fi.

## Known limits

- Some videos are only visible with an account. On Android, a "Log in" button appears for Instagram, X, TikTok and Reddit. On the computer you need `--tarayici`.
- When one of the sites changes something, downloads from it can fail until yt-dlp is updated. The Android app looks for a new version by itself.

This is what happens on the phone when a video needs an account. After you log in, the download starts again by itself. The login page that opens in between is not in the animation.

<img src="./gorseller/en/giris.gif" width="300" alt="A video on X needs an account, the Log in button is tapped and the download starts again">

## Folders

| Path | Contents |
| --- | --- |
| `video-indirici/video_indirici.py` | The Python program that reads the link, downloads the video and keeps the list |
| `video-indirici/arayuz/` | The interface (HTML, CSS, JavaScript), fonts and logo |
| `video-indirici/arayuz/tasarim.js` | Colors, tabs, texts and tab icons |
| `video-indirici/arayuz/diller.js` | The English and German translations |
| `android/java/` | The Android screen, the Share menu, background downloads and notifications |
| `android/python/` | The part that runs on the phone, the yt-dlp updater and the browser-like connection |
| `android/derle.sh` | The script that builds the APK (Linux) |
| `gorseller/` | The pictures and animations in the README |

## Building the APK

`android/derle.sh` expects these parts under `/tmp/apk`. They are too big for the repository:

- Python 3.12, ffmpeg and QuickJS for arm64 from [youtubedl-android](https://github.com/yausername/youtubedl-android)
- `android-34/android.jar` from [Sable/android-platforms](https://github.com/Sable/android-platforms)
- the library from the Android package of `curl_cffi` 0.17.1, with its dependency renamed to `libpython3.so` so that it loads with any Python version
- `yt-dlp[default]`, `flask` and `certifi` in `/tmp/apk/site`, installed with `pip install --target`

Tools: JDK, `aapt2`, `dalvik-exchange`, `zipalign`, `apksigner`, Python 3.12 and `pyelftools`.

The signing key is not in this repository. The script looks for `imza.p12` and `sifre.txt` in `~/save-it-imza`, or in the folder set in `IMZA_KLASORU`. An APK signed with a different key can't be installed over the released app.

## Data and security

- The list of downloads, the access key and the login cookies are not in the project folder. On Windows they are in `%LOCALAPPDATA%\Save It`, on Linux in `~/.local/share/save-it`, and on the phone in the private storage of the app.
- The program only accepts links from the five sites.
- New yt-dlp versions come from PyPI.

## License

[GPLv3](./LICENSE). youtubedl-android and ffmpeg inside the APK require this license too. yt-dlp is under the Unlicense, Flask under BSD-3-Clause and curl_cffi under MIT. The licenses of Roboto and Open Sans are in `video-indirici/arayuz/yazi/`. The platform logos belong to their owners and are not covered by the GPLv3.

Only download videos that you are allowed to download.
