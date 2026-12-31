"""
Save It! Kişisel video indirici: YouTube, Instagram, X, TikTok, Reddit

Program bilgisayarda çalışır, arayüzü telefonun tarayıcısında açılır.
Video telefona iner; burada sadece başlıklardan oluşan bir geçmiş tutulur.

Kurulum:   pip install -U flask "yt-dlp[default,curl-cffi,deno]" imageio-ffmpeg
Telefon:   python video_indirici.py --ag
Sadece PC: python video_indirici.py
Giriş isteyen videolar için sona ekle: --tarayici firefox
"""

import argparse
import base64
import hashlib
import http.cookiejar
import ipaddress
import json
import locale
import logging
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
import urllib.error
import urllib.request
from html import unescape
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse

import flask.cli
from flask import Flask, abort, jsonify, make_response, redirect, request, send_file, send_from_directory

KOK = Path(__file__).resolve().parent
ARAYUZ = KOK / "arayuz"
LOGOLAR = KOK / "logolar"


def veri_klasoru() -> Path:
    """Geçmiş, giriş anahtarı ve çerezler kodun yanında durmaz; proje klasörü paylaşılınca onlar da gitmesin."""
    if yol := os.environ.get("VERI_KLASORU"):
        return Path(yol)
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / "Save It"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/Save It"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "save-it"


VERI = veri_klasoru()
GECMIS_DOSYASI = VERI / "gecmis.json"
ANAHTAR_DOSYASI = VERI / "anahtar.txt"
CEREZ_DOSYASI = VERI / "cerezler.json"
KAPAKLAR = VERI / "kapaklar"

GECMIS_SINIRI = 200            # her platform için ayrı; çok kullanılan biri ötekilerin geçmişini silmesin
AYNI_ANDA = 2                # aynı anda en fazla kaç video insin
TESLIMDEN_SONRA = 10 * 60    # telefona inen videonun geçici kopyası kaç sn dursun
TESLIM_EDILMEYEN = 60 * 60   # hiç alınmayan video kaç sn beklesin

app = Flask(__name__, static_folder=None)
gecici = Path(tempfile.mkdtemp(prefix="video-indirici-"))
sira = threading.Semaphore(AYNI_ANDA)
kilit = threading.RLock()
isler: dict[str, dict] = {}
ayar = {
    "tarayici": None, "anahtar": None,
    "mobil": False,          # Android uygulamasının içinde mi çalışıyor
    "motor_yeni": None,      # inip yeniden başlatmayı bekleyen yt-dlp sürümü
    "guncelleme_iste": lambda: None,
    "motor_oncesi": lambda: None,   # Android, yt-dlp yüklenmeden önce sürüm seçer
}
gecmis_no = 0                # geçmiş her değiştiğinde artar; arayüz ancak o zaman yeniden okur
son_silinen: list[dict] = []  # "Geri al" için


# ---------------------------------------------------------------- dil

def dilleri_oku() -> dict:
    """Arayüzle ortak çeviri dosyası: dil -> Türkçe yazı -> karşılığı. Dosya yoksa her şey Türkçe kalır."""
    try:
        return json.loads((ARAYUZ / "diller.js").read_text(encoding="utf-8").split("window.DILLER =", 1)[1].strip().rstrip(";"))
    except FileNotFoundError:
        return {}


DILLER = dilleri_oku()


def cevir(metin: str, dil: str) -> str:
    """Yazıların Türkçesi kodda durur ve öyle saklanır, istenen dile dışarı verilirken çevrilir."""
    sozluk = DILLER.get(dil, {})
    bas, ayrac, ayrinti = metin.partition(" Ayrıntı: ")
    if ayrac:   # sonuna yt-dlp'nin kendi hatası eklenmiş
        return f"{sozluk.get(bas, bas)} {sozluk.get('Ayrıntı:', 'Ayrıntı:')} {ayrinti}"
    return sozluk.get(metin, metin)


def istek_dili(istek=None) -> str:
    """Arayüz dilini X-Dil ile söyler. Söylemediyse tarayıcının dili; o da yoksa istek bir programdan geliyordur, Türkçe."""
    istek = istek or request
    dil = istek.headers.get("X-Dil")
    if dil in ("tr", "en", "de"):
        return dil
    if not istek.accept_languages:
        return "tr"
    return istek.accept_languages.best_match(["tr", "en", "de"]) or "en"


def sistem_dili() -> str:
    ad = (locale.getlocale()[0] or "").lower()   # Linux'ta tr_TR, Windows'ta Turkish_Türkiye
    return "tr" if ad.startswith(("tr", "turkish")) else "de" if ad.startswith(("de", "german")) else "en"


# ---------------------------------------------------------------- yt-dlp

# Streamable ve Imgur sekme değil: Reddit gönderilerindeki videoların bir kısmı orada durur.
SITELER = ("Youtube", "Instagram", "Twitter", "TikTok", "Reddit", "Streamable", "Imgur")
motor_kilidi = threading.Lock()
motor = None


def motoru_yukle():
    """yt-dlp'yi yükler. Açılışı bekletmemek için arkada çağrılır, ilk indirme gerekirse bekler."""
    global motor
    with motor_kilidi:
        if motor is None:
            ayar["motor_oncesi"]()
            import yt_dlp
            from yt_dlp.extractor import gen_extractor_classes
            from yt_dlp.version import __version__
            # 1.700'den fazla sitenin tamamı yerine sadece bunlar yüklenir.
            siteler = [ie for ie in gen_extractor_classes() if ie.ie_key().startswith(SITELER)]
            siteler = [reddit_okuyucu(siteler) if ie.ie_key() == "Reddit" else ie for ie in siteler]
            motor = types.SimpleNamespace(yt=yt_dlp, siteler=siteler, surum=__version__)
    return motor


def indirici_ac(secenekler: dict):
    m = motoru_yukle()
    ydl = m.yt.YoutubeDL(secenekler, auto_init=False)
    for site in m.siteler:   # bizim sınıfımız nesne olarak verilir, yoksa yt-dlp adından kendi Reddit'ini bulur
        ydl.add_info_extractor(site() if site.ie_key() == "Reddit" else site)
    return ydl


def reddit_okuyucu(siteler):
    """yt-dlp'nin Reddit sınıfını, girişsiz de çalışan bir ilk adımla genişletir.

    Reddit gönderi bilgisini artık çoğu zaman sadece giriş yapmış hesaba veriyor. Başka sitelere gömülsün diye
    yayınladığı embed.reddit.com sayfası ise herkese açık ve videonun adreslerini taşıyor. Önce oraya bakılır,
    orada yoksa (yaş sınırı, kapalı topluluk) yt-dlp'nin kendi yolu denenir; o da giriş ister.
    """
    from yt_dlp.extractor.reddit import RedditIE
    from yt_dlp.utils import ExtractorError, clean_html, extract_attributes, int_or_none, traverse_obj, variadic

    ETIKET = r"""<%s\b(?:[^>"']|"[^"]*"|'[^']*')*>"""

    class Reddit(RedditIE):
        IE_NAME = "Reddit"
        _VALID_URL = [*variadic(RedditIE._VALID_URL), r"https?://(?:cf\.)?v\.redd\.it/(?P<id>[a-z0-9]+)"]

        @classmethod
        def ie_key(cls):
            return "Reddit"

        def _real_initialize(self):
            pass   # yt-dlp burada oturum açmaya çalışır, gömülü sayfa için gerekmez

        def _json(self, metin):
            try:
                return json.loads(metin or "{}") or {}
            except ValueError:
                return {}

        def _akislar(self, no, akis, paket=None):
            """Sesli hazır MP4'ler (en çok iki dakikalık videolarda var) ve her videoda olan HLS listesi."""
            bicimler = []
            for k in traverse_obj(paket, ("playbackMp4s", "permutations", ..., "source", {dict})):
                if reddit_dosyasi(k.get("url")):
                    en, boy = (int_or_none(traverse_obj(k, ("dimensions", x))) for x in ("width", "height"))
                    bicimler.append({"url": k["url"], "format_id": f"mp4-{boy}", "ext": "mp4", "width": en, "height": boy, "acodec": "aac",
                                     "vcodec": "vp9" if "VP9" in str(k.get("videoCodec")).upper() else "h264"})
            if reddit_dosyasi(akis):
                if ".m3u8" in akis:
                    bicimler += self._extract_m3u8_formats_and_subtitles(akis, no, "mp4", m3u8_id="hls", fatal=False)[0]
                else:   # GIF gönderisi: Reddit onu sessiz bir MP4 olarak verir
                    bicimler.append({"url": akis, "format_id": "gif", "ext": "mp4", "vcodec": "h264", "acodec": "none"})
            return bicimler

        def _real_extract(self, url):
            parca = urlparse(url)
            no = self._match_id(url)
            if parca.hostname.endswith("v.redd.it"):   # gönderisi bulunamayan çıplak video linki
                bicimler = self._akislar(no, f"https://v.redd.it/{no}/HLSPlaylist.m3u8")
                if not bicimler:
                    raise ExtractorError("Video unavailable", expected=True)
                return {"id": no, "title": "Reddit videosu", "formats": bicimler}

            topluluk = re.match(r"/(r|user)/([^/]+)/", parca.path)
            yol = f"/r/{'u_' if topluluk[1] == 'user' else ''}{topluluk[2]}" if topluluk else "/r/all"
            sayfa = self._download_webpage(f"https://embed.reddit.com{yol}/comments/{no}/", no, "Gömülü sayfa okunuyor", fatal=False) or ""
            bilgi = self._gomuluden(sayfa, no, parca.path)
            if bilgi:
                return bilgi
            hazir = self.get_param("reddit_akisi") or {}   # eklenti, kullanıcının açık sayfasındaki oynatıcıdan okur
            if bicimler := self._akislar(no, hazir.get("akis")):
                return {"id": no, "title": hazir.get("baslik") or "Reddit videosu", "formats": bicimler}
            super()._real_initialize()
            return super()._real_extract(url)

        def _gomuluden(self, sayfa, no, yol):
            baslik = clean_html(self._search_regex(
                (r"<shreddit-embed-title[^>]*>(.+?)</shreddit-embed-title>", r"<h1[^>]*>(.+?)</h1>"), sayfa, "başlık", default=None, flags=re.S))
            oynaticilar = [extract_attributes(o) for o in re.findall(ETIKET % "shreddit-player", sayfa)]
            oynatici = next((o for o in oynaticilar if o.get("post-id") == f"t3_{no}"), None) or next(iter(oynaticilar), {})
            baslik = baslik or oynatici.get("post-title")
            if not baslik and (ad := re.search(rf"/comments/{no}/([^/]+)", yol)):
                baslik = ad[1].replace("_", " ")
            paket = self._json(oynatici.get("packaged-media-json"))
            if bicimler := self._akislar(no, oynatici.get("src"), paket):
                kapak = next((e.get("src") for e in map(extract_attributes, re.findall(ETIKET % "img", sayfa)) if e.get("slot") == "poster"), None)
                return {"id": no, "title": baslik or "Reddit videosu", "formats": bicimler, "thumbnail": oynatici.get("poster") or kapak,
                        "duration": int_or_none(traverse_obj(paket, ("playbackMp4s", "duration")))}

            # Oynatıcı yok: video başka bir sitede olabilir ya da gönderide hiç yoktur.
            gonderi = next((g for e in re.findall(r'data-faceplate-tracking-context="([^"]+)"', sayfa)
                            if (g := traverse_obj(self._json(unescape(e)), ("post", {dict})))), {})
            hedef, tur = str(gonderi.get("url") or ""), gonderi.get("type")
            if hedef.startswith("/"):
                hedef = f"https://www.reddit.com{hedef}"
            if "removed_by_moderator" in hedef:
                raise LinkHatasi("Bu gönderi kaldırılmış.")
            if f"/comments/{no}" not in hedef and (self.suitable(hedef) or any(s.suitable(hedef) for s in siteler if s.ie_key() != "Reddit")):
                return {"_type": "url_transparent", "url": hedef, "title": baslik, "alt_title": baslik}
            if tur in ("image", "gallery", "text"):
                raise LinkHatasi("Bu gönderide video yok.")
            if tur == "link" and not reddit_dosyasi(hedef):
                raise LinkHatasi("Bu gönderi başka bir siteye link veriyor, içinde inecek video yok.")
            return None

    return Reddit


def reddit_dosyasi(adres) -> bool:
    """Reddit'in kendi video sunucularından birinin adresi mi."""
    parca = urlparse(str(adres or ""))
    return parca.scheme == "https" and (parca.hostname or "").endswith(".redd.it")


# ---------------------------------------------------------------- linkler

PLATFORMLAR = {
    "youtube": (
        {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"},
        re.compile(r"^/(shorts|live|embed|v)/[\w-]+"),
    ),
    "instagram": (
        {"instagram.com", "www.instagram.com", "m.instagram.com", "instagr.am", "www.instagr.am"},
        re.compile(r"^/([\w.]+/)?(p|tv|reels?)/[\w-]+"),
    ),
    "twitter": (
        {"twitter.com", "www.twitter.com", "mobile.twitter.com", "x.com", "www.x.com", "mobile.x.com"},
        re.compile(r"^/(i/web|\w+)/status(es)?/\d+"),
    ),
    "tiktok": (
        {"tiktok.com", "www.tiktok.com", "m.tiktok.com", "lite.tiktok.com", "vm.tiktok.com", "vt.tiktok.com"},
        re.compile(r"^/(@[\w.-]*/video/\d+|t/\w+|embed/\d+|share/video/\d+)"),
    ),
    "reddit": (
        {"reddit.com", "www.reddit.com", "old.reddit.com", "new.reddit.com", "m.reddit.com", "np.reddit.com", "sh.reddit.com",
         "amp.reddit.com", "embed.reddit.com", "redd.it", "v.redd.it"},
        re.compile(r"^/(((r|u|user)/[\w-]+/)?comments/\w+|(r|u|user)/[\w-]+/s/\w+|video/\w+)"),
    ),
}


# Instagram'ın "Paylaş" linki: videonun değil, ona yönlendiren bir ara sayfanın adresi
PAYLASIM = re.compile(r"^/share/((p|tv|reels?)/)?[\w-]+/?$")
REDDIT_GONDERI = re.compile(r"^/(?:(r|u|user)/([\w-]+)/)?comments/(\w+)(?:/([^/]+))?")
KISA_ADRESLER = {"youtu.be", "vm.tiktok.com", "vt.tiktok.com", "redd.it", "v.redd.it"}
TARAYICI_KIMLIGI = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Mobile Safari/537.36"


class LinkHatasi(Exception):
    pass


VIDEO_DEGIL = "Bu link bir videoya gitmiyor. Profilin ya da listenin değil, videonun linkini yapıştır."


def linki_coz(metin: str) -> tuple[str, str]:
    """Yapıştırılan metindeki linki bulur, (platform, link) döndürür.

    Uygulamaların paylaş menüsü bazen linkin yanına yazı da ekler;
    bu yüzden metnin içindeki ilk linke bakılır.
    """
    bulunan = re.search(r"https?://\S+", metin)
    if not bulunan:
        raise LinkHatasi("Burada bir link yok. Videonun linkini kopyalayıp yapıştır.")
    link = bulunan.group().rstrip(".,;)\"'")
    parca = urlparse(link)
    if parca.hostname in PLATFORMLAR["tiktok"][0] and (eski := re.match(r"^/v/(\d+)\.html$", parca.path)):
        parca = parca._replace(path=f"/@/video/{eski[1]}")
    for ad, (adresler, video_yolu) in PLATFORMLAR.items():
        if parca.hostname not in adresler:
            continue
        kisa_link = parca.hostname in KISA_ADRESLER
        paylasim = ad == "instagram" and PAYLASIM.match(parca.path)
        izleme = parca.path == "/watch" and "v" in parse_qs(parca.query)
        if (kisa_link and len(parca.path) > 1) or (ad == "youtube" and izleme) or paylasim or video_yolu.match(parca.path):
            # yt-dlp bu iki siteyi m. ya da lite. gibi alt adreslerle tanımıyor
            if ad in ("instagram", "tiktok") and not kisa_link:
                link = parca._replace(scheme="https", netloc=f"www.{ad}.com").geturl()
            if ad == "reddit":   # sondaki takip bilgisi atılır, uzun linkler tek biçime girer
                adres = parca.hostname if kisa_link else "www.reddit.com"
                link = reddit_gonderisi(link) or f"https://{adres}{parca.path}"
            return ad, link
        raise LinkHatasi(VIDEO_DEGIL)
    raise LinkHatasi("Bu site desteklenmiyor. YouTube, Instagram, X, TikTok ya da Reddit linki yapıştır.")


def reddit_gonderisi(adres: str) -> str | None:
    """Adres bir Reddit gönderisiyse sade halini verir."""
    parca = urlparse(adres)
    if parca.hostname not in PLATFORMLAR["reddit"][0] or parca.hostname in KISA_ADRESLER or not (m := REDDIT_GONDERI.match(parca.path)):
        return None
    tur, yer, no, ad = m.groups()
    return "https://www.reddit.com" + (f"/{'r' if tur == 'r' else 'user'}/{yer}" if yer else "") + f"/comments/{no}/" + (f"{ad}/" if ad else "")


class Yonlendirmesiz(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


def instagram_videosu(adres: str) -> str | None:
    """Adres bir Instagram videosuna gidiyorsa onu, giriş sayfasıysa dönülecek adresteki videoyu verir."""
    for _ in range(3):
        parca = urlparse(adres)
        if parca.scheme != "https" or parca.hostname not in PLATFORMLAR["instagram"][0]:
            return None
        if not PAYLASIM.match(parca.path) and PLATFORMLAR["instagram"][1].match(parca.path):
            return f"https://www.instagram.com{parca.path}"
        sonraki = parse_qs(parca.query).get("next")
        if not sonraki:
            return None
        adres = urljoin(adres, sonraki[0])
    return None


def paylasimi_coz(link: str) -> str:
    """instagram.com/share/... linkinin gittiği videonun adresini bulur.

    Instagram bu adreste sade bir istemciyi doğrudan videoya yönlendiriyor, tarayıcıya ise
    bir sayfa veriyor. Bu yüzden önce sade istek denenir, olmazsa sayfanın içindeki adrese bakılır.
    """
    acici = urllib.request.build_opener(Yonlendirmesiz)
    kimlik = urlparse(link).path.strip("/").split("/")[-1]
    kisa = f"https://www.instagram.com/share/{kimlik}/"
    cerez = cerezleri_oku().get("instagram")
    tarayici = {"User-Agent": TARAYICI_KIMLIGI}
    denemeler = [(link, {"User-Agent": "curl/8.10.1"}), (kisa, {"User-Agent": "curl/8.10.1"}),
                 (link, tarayici | ({"Cookie": cerez} if cerez else {}))]
    baglandi = baska_yer = False
    son = None
    for adres, basliklar in denemeler:
        try:
            for _ in range(4):
                try:
                    with acici.open(urllib.request.Request(adres, headers=basliklar), timeout=15) as y:
                        baglandi = True
                        sayfa = y.read(3_000_000).decode("utf-8", "replace")
                    etiketler = re.findall(r"<(?:link|meta)\b[^>]*(?:canonical|og:url)[^>]*>", sayfa)
                    hedefler = [unescape(u) for e in etiketler for u in re.findall(r"(?:href|content)=[\"'](https://[^\"']+)", e)]
                    if video := next(filter(None, map(instagram_videosu, hedefler)), None):
                        return video
                    break
                except urllib.error.HTTPError as yanit:
                    baglandi = True
                    yer = yanit.headers.get("Location")
                    yanit.close()
                    if yanit.code not in (301, 302, 303, 307, 308) or not yer:
                        break
                    adres = urljoin(adres, yer)
                    if video := instagram_videosu(adres):
                        return video
                    parca = urlparse(adres)
                    if parca.scheme != "https" or parca.hostname not in PLATFORMLAR["instagram"][0]:
                        break   # Instagram dışına çıkma
                    if "/login" in parca.path:
                        break
                    if not PAYLASIM.match(parca.path):
                        baska_yer = True
                        break
        except OSError as hata:
            son = hata
        if baska_yer:
            raise LinkHatasi(VIDEO_DEGIL)
    if not baglandi:
        raise motoru_yukle().yt.utils.DownloadError(f"connection: {son}")
    if ayar["mobil"] and not cerez:
        raise motoru_yukle().yt.utils.DownloadError("login required for share link")
    raise LinkHatasi("Instagram bu paylaşım linkini açmadı. Linki tarayıcıda aç, adres çubuğundaki /reel/ ile başlayan linki kopyalayıp yapıştır.")


def reddit_linkini_coz(link: str) -> str:
    """Uygulamadaki Paylaş'ın verdiği /s/ linkini ve redd.it kısa linklerini gönderinin adresine çevirir."""
    toplulugu_belli = lambda a: a and not a.startswith("https://www.reddit.com/comments/")
    if toplulugu_belli(hazir := reddit_gonderisi(link)):
        return hazir
    acici = urllib.request.build_opener(Yonlendirmesiz)
    cerez = cerezleri_oku().get("reddit")
    adres, bulunan = link, hazir
    for _ in range(6):
        parca = urlparse(adres)
        basliklar = {"User-Agent": TARAYICI_KIMLIGI, "Accept": "text/html"}
        if cerez and parca.hostname == "www.reddit.com":
            basliklar["Cookie"] = cerez
        try:
            with acici.open(urllib.request.Request(adres, headers=basliklar), timeout=15) as y:
                sayfa = y.read(2_000_000).decode("utf-8", "replace")
            etiketler = re.findall(r"<(?:link|meta|shreddit-redirect)\b[^>]*>", sayfa)
            hedefler = [unescape(u) for e in etiketler if re.search("canonical|og:url|shreddit-redirect", e)
                        for u in re.findall(r"(?:href|content)=[\"'](/[^\"']+|https://[^\"']+)", e)]
            bulunan = next(filter(None, (reddit_gonderisi(urljoin(adres, h)) for h in hedefler)), bulunan)
            break
        except urllib.error.HTTPError as yanit:
            yer = yanit.headers.get("Location")
            yanit.close()
            if yanit.code not in (301, 302, 303, 307, 308) or not yer:
                break
            adres = urljoin(adres, yer)
            if gonderi := reddit_gonderisi(adres):
                bulunan = gonderi
                if toplulugu_belli(gonderi):
                    break
            parca = urlparse(adres)
            if parca.scheme != "https" or parca.hostname not in PLATFORMLAR["reddit"][0] or "/login" in parca.path:
                break   # Reddit dışına çıkma
        except OSError as hata:
            if bulunan:
                break
            raise motoru_yukle().yt.utils.DownloadError(f"connection: {hata}")
    if bulunan:
        return bulunan
    if video := re.match(r"^https://(?:v\.redd\.it|www\.reddit\.com/video)/(\w+)", link):
        return f"https://v.redd.it/{video[1]}"   # gönderisi bulunamadı, video yine de iner
    if ayar["mobil"] and not cerez:
        raise motoru_yukle().yt.utils.DownloadError("login required for share link")
    raise LinkHatasi("Reddit bu kısa linki açmadı. Linki tarayıcıda aç, adres çubuğundaki uzun linki kopyalayıp yapıştır.")


# ---------------------------------------------------------------- geçmiş

def gizli_yaz(dosya: Path, metin: str) -> None:
    """Sadece bu kullanıcının okuyabileceği bir dosya yazar."""
    yeni = dosya.with_suffix(".yeni")
    yeni.unlink(missing_ok=True)
    with os.fdopen(os.open(yeni, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        f.write(metin)
    yeni.replace(dosya)


def gecmisi_oku() -> list[dict]:
    try:
        return json.loads(GECMIS_DOSYASI.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def gecmise_ekle(yeni: dict) -> None:
    liste, kac = [], {}
    for g in [yeni, *gecmisi_oku()]:
        p = g["platform"]
        kac[p] = kac.get(p, 0) + 1
        if kac[p] <= GECMIS_SINIRI:
            liste.append(g)
    gecmisi_yaz(liste)


def gecmisi_yaz(liste: list[dict]) -> None:
    gecici_dosya = GECMIS_DOSYASI.with_suffix(".tmp")
    gecici_dosya.write_text(json.dumps(liste, ensure_ascii=False, indent=1), encoding="utf-8")
    gecici_dosya.replace(GECMIS_DOSYASI)
    global gecmis_no
    gecmis_no += 1


# ---------------------------------------------------------------- indirme

def ffmpeg_yolu() -> str | None:
    if yol := os.environ.get("FFMPEG_YOLU"):
        return yol
    if yol := shutil.which("ffmpeg"):
        return yol
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        return None


def baslik_sec(bilgi: dict, platform: str) -> str:
    """YouTube ve Reddit'in kendi başlığı var; diğerlerinde gönderi yazısının ilk satırı daha anlamlı."""
    adaylar = [bilgi.get("title")]
    if platform == "reddit":
        adaylar.insert(0, bilgi.get("alt_title"))   # yt-dlp title'ı 72 harfte keser, bu tam hali
    elif platform != "youtube":
        adaylar.insert(0, bilgi.get("description"))
    for aday in adaylar:
        satirlar = [s.strip() for s in (aday or "").splitlines() if s.strip()]
        if satirlar:
            ilk = satirlar[0]
            return ilk if len(ilk) <= 120 else ilk[:119].rstrip() + "…"
    return "Adsız video"


GIRIS_IPUCLARI = ("login", "logged-in", "logged in", "log in", "sign in", "cookies", "empty media response")


def giris_istiyor(hata: str) -> bool:
    return "private" not in hata.lower() and any(k in hata.lower() for k in GIRIS_IPUCLARI)


def dosya_adi(isim: dict, no: int) -> str:
    """Telefonun kabul edeceği uzunlukta (bayt sınırlı) ve karakterlerde bir ad."""
    ad = motoru_yukle().yt.utils.sanitize_filename(isim["baslik"]).encode()[:150].decode("utf-8", "ignore").strip(" .") or "video"
    ek = f" ({no + 1})" if len(isim["_dosyalar"]) > 1 else ""
    return f"{ad}{ek}{isim['_dosyalar'][no].suffix}"


def cerezleri_ekle(ydl, platform: str) -> None:
    """Telefonda uygulama içinden yapılan girişi yt-dlp'ye tanıtır."""
    kayit = cerezleri_oku().get(platform)
    if not kayit:
        return
    for parca in kayit.split(";"):
        ad, _, deger = parca.strip().partition("=")
        if ad:
            ydl.cookiejar.set_cookie(http.cookiejar.Cookie(
                0, ad, deger, None, False, CEREZ_ALANLARI[platform], True, True, "/", True,
                True, int(time.time()) + 30 * 86400, False, None, None, {}))


CEREZ_ALANLARI = {"instagram": ".instagram.com", "twitter": ".x.com", "tiktok": ".tiktok.com", "reddit": ".reddit.com"}


def cerezleri_oku() -> dict:
    try:
        return json.loads(CEREZ_DOSYASI.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def hatayi_cevir(hata: str) -> str:
    h = hata.lower()
    if "subreddit" in h and "private" in h:
        return "Bu gönderi gizli bir toplulukta."
    if any(k in h for k in ("private", "only available for registered users who follow")):
        return "Bu video gizli bir hesaba ait."
    if giris_istiyor(hata):
        if ayar["mobil"]:
            return "Bu video giriş istiyor."
        return "Bu video giriş istiyor. Bilgisayarda hesabına Firefox'tan gir, programı --tarayici firefox ile aç."
    if any(k in h for k in ("no video", "there is no video", "unsupported url", "no suitable extractor", "no media found")):
        return "Bu gönderide video yok."
    if "obtain file audio codec" in h:
        return "Bu videonun sesi yok."
    if "video is processing" in h:
        return "Video sitede hâlâ işleniyor. Biraz sonra tekrar dene."
    if any(k in h for k in ("429", "too many requests", "unable to access the reddit api")):
        return "Site şu an çok istek geldiğini söylüyor. Birkaç dakika sonra tekrar dene."
    if any(k in h for k in ("unavailable", "not available", "removed", "404", "does not exist")):
        return "Video kaldırılmış ya da bu ülkede açık değil."
    if any(k in h for k in ("resolve", "timed out", "connection", "connect", "network", "proxy")):
        return "Siteye bağlanılamadı. İnternetini kontrol et."
    ayar["guncelleme_iste"]()
    ayrinti = re.sub(r"^ERROR: |; please report this issue.*", "", hata, flags=re.S).strip()[:160]
    return f"İndirilemedi. Sürüm eskimiş olabilir. Ayrıntı: {ayrinti}"


BICIMLER = ("MP4", "WebM", "MP3")
VIDEO_KALITELERI = (2160, 1440, 1080, 720, 480)
SES_KALITELERI = (320, 192, 128)


def bicim_secenekleri(bicim: str, kalite: int) -> dict:
    """Seçilen biçim ve kaliteyi yt-dlp ayarlarına çevirir."""
    if bicim == "MP3":
        return {"format": "ba/b", "postprocessors": [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": str(kalite)}]}
    if bicim == "WebM":
        # Instagram ve TikTok WebM sunmaz. Yeniden kodlamak dakikalar süreceği için o zaman MP4 kalır.
        return {"format": "bv*[ext=webm]+ba[ext=webm]/b[ext=webm]/bv*+ba/b", "merge_output_format": "webm/mp4",
                "format_sort": [f"res:{kalite}", "vcodec:vp9", "acodec:opus"]}
    # Telefonda sorunsuz açılsın diye H.264 + AAC öncelikli. 1080p üstünde bu yoksa VP9 ya da AV1 gelir.
    return {"format": "bv*+ba/b", "merge_output_format": "mp4",
            "format_sort": [f"res:{kalite}", "vcodec:h264", "acodec:aac"],
            "postprocessors": [{"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}]}


def bilgiyi_al(ydl, isim: dict) -> dict:
    """Videonun başlığını ve dosya adreslerini bulur."""
    if isim["platform"] == "youtube":
        # Önce JavaScript şifresi çözmeyi gerektirmeyen yol; telefonda en çok beklenen adım oydu.
        ydl.params["extractor_args"] = {"youtube": {"player_client": ["visionos"]}}
        try:
            bilgi = ydl.extract_info(isim["link"], download=False)
            en_iyi = max((f.get("height") or 0 for f in bilgi.get("formats") or []), default=0)
            if isim["bicim"] == "MP3" or en_iyi >= min(720, isim["_kalite"]):
                return bilgi
        except motoru_yukle().yt.utils.DownloadError:
            pass
        ydl.params["extractor_args"] = {}
    return ydl.extract_info(isim["link"], download=False)


def kapak_hazirla(ydl, bilgi: dict, isim: dict, dosyalar: list[Path] | None = None) -> None:
    """Geçmişte görünecek küçük kapağı kaydeder: önce sitenin kapağı, olmazsa videodan bir kare."""
    ffmpeg = ffmpeg_yolu()
    if not ffmpeg:
        return
    KAPAKLAR.mkdir(parents=True, exist_ok=True)
    hedef = KAPAKLAR / f"{isim['id']}.jpg"
    try:
        if dosyalar is None:
            ham = gecici / f"{isim['id']}.kapak"
            ham.write_bytes(ydl.urlopen(bilgi["thumbnail"]).read())
            girdi = [str(ham)]
        else:
            girdi = ["-ss", "0.5", "-i", str(dosyalar[0])]
        komut = [ffmpeg, "-loglevel", "error", "-y", *(girdi if "-i" in girdi else ["-i", *girdi]),
                 "-frames:v", "1", "-vf", "scale=360:-2", "-q:v", "5", str(hedef)]
        subprocess.run(komut, check=True, timeout=30, stdin=subprocess.DEVNULL, capture_output=True)
        isim["kapak"] = hedef.exists()
        if dosyalar is None:
            ham.unlink(missing_ok=True)
    except Exception as hata:  # kapaksız da olur
        print("kapak:", hata)


def kalite_yazisi(bilgi: dict, isim: dict) -> str:
    if isim["bicim"] == "MP3":
        return f"{isim['_kalite']} kbps"
    for akis in bilgi.get("requested_formats") or [bilgi]:
        if akis.get("height"):
            return f"{min(akis['height'], akis.get('width') or akis['height'])}p"
    return ""


def sureyi_olc(dosya: Path) -> int:
    """Site süreyi vermediyse dosyadan okur."""
    if not (ffmpeg := ffmpeg_yolu()):
        return 0
    cikti = subprocess.run([ffmpeg, "-hide_banner", "-i", str(dosya)], capture_output=True, stdin=subprocess.DEVNULL).stderr
    bulunan = re.search(rb"Duration: (\d+):(\d+):(\d+)", cikti)
    return sum(int(x) * k for x, k in zip(bulunan.groups(), (3600, 60, 1))) if bulunan else 0


def indir(is_id: str) -> None:
    isim = isler[is_id]
    klasor = gecici / is_id
    klasor.mkdir()
    ilerleme = {"bitmis": 0, "dosya": None}

    def iptale_bak() -> None:
        if isim["_iptal"]:
            raise motoru_yukle().yt.utils.DownloadCancelled("iptal")

    def kanca(d: dict) -> None:
        iptale_bak()
        # Görüntü ve ses ayrı ayrı iner; ikisini tek bir yüzdede topla.
        if d["status"] not in ("downloading", "finished"):
            return
        akislar = isim["_akislar"] or [d.get("info_dict") or {}]
        if d["filename"] != ilerleme["dosya"]:
            if ilerleme["dosya"] is not None:
                ilerleme["bitmis"] += 1
            ilerleme["dosya"] = d["filename"]
        inen = d.get("downloaded_bytes") or 0
        toplam = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
        oran = 1 if d["status"] == "finished" else (inen / toplam if toplam else 0)
        boyutlar = [a.get("filesize") or a.get("filesize_approx") or 0 for a in akislar]
        n = min(ilerleme["bitmis"], len(akislar) - 1)
        if all(boyutlar):
            yuzde = (sum(boyutlar[:n]) + oran * boyutlar[n]) / sum(boyutlar)
        else:
            yuzde = (n + oran) / len(akislar)
        isim["yuzde"] = max(isim["yuzde"], min(99, int(yuzde * 100)))
        isim["durum"] = "iniyor"

    def son_islem(d: dict) -> None:
        if d["status"] == "started" and d["postprocessor"] in ("Merger", "ExtractAudio"):
            isim["durum"] = "birlesiyor" if d["postprocessor"] == "Merger" else "ses"

    secenekler = {
        "outtmpl": str(klasor / "%(autonumber)03d.%(ext)s"),
        "noplaylist": True,
        "playlist_items": "1-10",
        "concurrent_fragment_downloads": 4,
        "progress_hooks": [kanca],
        "postprocessor_hooks": [son_islem],
        "js_runtimes": {"quickjs": {"path": os.environ["QJS_YOLU"]}} if "QJS_YOLU" in os.environ else {"deno": {}, "node": {}},
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "reddit_akisi": isim["_akis"],
        **bicim_secenekleri(isim["bicim"], isim["_kalite"]),
    }
    if ffmpeg := ffmpeg_yolu():
        secenekler["ffmpeg_location"] = ffmpeg
    elif isim["bicim"] == "MP3":
        isim.update(durum="hata", hata="Ses çıkarmak için ffmpeg gerekiyor.", _bitis=time.time())
        return
    else:
        secenekler |= {"format": "b", "postprocessors": []}
    if ayar["tarayici"]:
        secenekler["cookiesfrombrowser"] = (ayar["tarayici"],)

    try:
        with sira, indirici_ac(secenekler) as ydl:
            hata_turu = motoru_yukle().yt.utils.DownloadError
            iptale_bak()
            basla = time.time()
            cerezleri_ekle(ydl, isim["platform"])
            if isim["platform"] == "instagram" and PAYLASIM.match(urlparse(isim["link"]).path):
                isim["link"] = paylasimi_coz(isim["link"])
                iptale_bak()
            if isim["platform"] == "reddit":
                isim["link"] = reddit_linkini_coz(isim["link"])
                iptale_bak()
            bilgi = bilgiyi_al(ydl, isim)
            isim["bulma"] = round(time.time() - basla, 1)
            parcalar = [p for p in bilgi["entries"] if p] if "entries" in bilgi else [bilgi]
            if not parcalar:
                raise hata_turu("no video")
            if any(p.get("is_live") for p in parcalar):
                raise LinkHatasi("Bu bir canlı yayın. Yayın bitince indirebilirsin.")
            isim["baslik"] = baslik_sec({**parcalar[0], "title": bilgi.get("title") or parcalar[0].get("title"),
                                         "description": bilgi.get("description") or parcalar[0].get("description")},
                                        isim["platform"])
            if isim["baslik"] in ("Adsız video", "Reddit videosu"):
                isim["baslik"] = cevir(isim["baslik"], isim["_dil"])
            isim["kalite"] = kalite_yazisi(parcalar[0], isim)
            isim["sure"] = int(parcalar[0].get("duration") or 0)
            isim["_akislar"] = [a for p in parcalar for a in (p.get("requested_formats") or [p])]
            kapak = None
            if parcalar[0].get("thumbnail"):
                kapak = threading.Thread(target=kapak_hazirla, args=(ydl, parcalar[0], isim), daemon=True)
                kapak.start()
            basla = time.time()
            for parca in parcalar:
                iptale_bak()
                ydl.process_ie_result(parca, download=True)
            isim["indirme"] = round(time.time() - basla, 1)
            if kapak:
                kapak.join(10)
        dosyalar = sorted(d for d in klasor.iterdir() if d.suffix not in (".part", ".ytdl"))
        if not dosyalar:
            raise hata_turu("no video")
        if not isim["kapak"] and isim["bicim"] != "MP3":
            kapak_hazirla(None, {}, isim, dosyalar)
        isim["sure"] = isim["sure"] or sureyi_olc(dosyalar[0])
        iptale_bak()
        isim["bicim"] = {"webm": "WebM"}.get(dosyalar[0].suffix[1:], dosyalar[0].suffix[1:].upper())
        isim["boyut"] = sum(d.stat().st_size for d in dosyalar)
        isim.update(durum="hazir", yuzde=100, _dosyalar=dosyalar, _bitis=time.time())
    except LinkHatasi as hata:
        isim.update(durum="hata", hata=str(hata), _bitis=time.time())
    except BaseException as hata:  # program tek bir video yüzünden kapanmasın
        if isim["_iptal"]:
            isi_sil(is_id)
            return
        print(f"[{isim['platform']}] {isim['link']}\n  {hata}")
        giris = ayar["mobil"] and isim["platform"] in CEREZ_ALANLARI and giris_istiyor(str(hata))
        isim.update(durum="hata", hata=hatayi_cevir(str(hata)), giris=giris, _bitis=time.time())


def isi_sil(is_id: str) -> None:
    with kilit:
        i = isler.pop(is_id, None)
        shutil.rmtree(gecici / is_id, ignore_errors=True)
        if i and not i["_teslim"]:
            (KAPAKLAR / f"{is_id}.jpg").unlink(missing_ok=True)


def sahipsiz_kapaklari_sil() -> None:
    bilinen = {g["id"] for g in gecmisi_oku()}
    for f in KAPAKLAR.glob("*.jpg"):
        if f.stem not in bilinen:
            f.unlink(missing_ok=True)


def temizlikci() -> None:
    """Telefona inmiş videoların geçici kopyalarını siler."""
    while True:
        time.sleep(30)
        simdi = time.time()
        with kilit:
            for is_id, i in list(isler.items()):
                if not i["_bitis"]:
                    continue
                sure = TESLIMDEN_SONRA if i["_teslim"] else TESLIM_EDILMEYEN
                if simdi - (i["_teslim"] or i["_bitis"]) > sure:
                    isi_sil(is_id)


def eski_kalintilari_sil() -> None:
    """Pencere çarpıdan kapatılırsa geride kalan geçici klasörleri sonraki açılışta siler."""
    for klasor in gecici.parent.glob("video-indirici-*"):
        if klasor != gecici and time.time() - klasor.stat().st_mtime > 2 * 3600:
            shutil.rmtree(klasor, ignore_errors=True)


# ---------------------------------------------------------------- güvenlik

@app.before_request
def kapidaki_kontrol():
    # Başka bir sitenin alan adı üzerinden bu programa ulaşmasını engeller.
    ev_sahibi = (urlparse(f"//{request.host}").hostname or "")
    if ev_sahibi != "localhost":
        try:
            ipaddress.ip_address(ev_sahibi)
        except ValueError:
            abort(403)
    # Ağa açıkken sadece terminaldeki özel adresi bilen cihaz girebilir.
    if ayar["anahtar"] and (ayar["mobil"] or request.remote_addr != "127.0.0.1"):
        verilen = request.args.get("k") or request.cookies.get("anahtar") or ""
        if not secrets.compare_digest(verilen.encode(), ayar["anahtar"].encode()):
            return cevir("Terminalde yazan adresin tamamını aç (sonunda ?k= olan).", istek_dili()), 403


def icerik_kurali() -> str:
    """Sayfada sadece kendi kodumuz çalışır ve sayfa sadece bu programla konuşabilir."""
    sayfa = (ARAYUZ / "index.html").read_text(encoding="utf-8")
    ozetler = " ".join(
        f"'sha256-{base64.b64encode(hashlib.sha256(kod.encode()).digest()).decode()}'"
        for kod in re.findall(r"<script>(.*?)</script>", sayfa, flags=re.S))
    return (f"default-src 'none'; script-src 'self' {ozetler}; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            "font-src 'self'; connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


ICERIK_KURALI = icerik_kurali()


@app.after_request
def guvenlik_basliklari(yanit):
    yanit.headers["Content-Security-Policy"] = ICERIK_KURALI
    yanit.headers["X-Content-Type-Options"] = "nosniff"
    yanit.headers["Referrer-Policy"] = "no-referrer"
    return yanit


# ---------------------------------------------------------------- sayfalar

@app.get("/")
def ana_sayfa():
    if "k" in request.args:
        yanit = make_response(redirect("/"))
        yanit.set_cookie("anahtar", request.args["k"], max_age=365 * 24 * 3600, httponly=True, samesite="Lax")
        return yanit
    return send_from_directory(ARAYUZ, "index.html")


@app.get("/arayuz/<path:ad>")
def arayuz_dosyasi(ad):
    return send_from_directory(ARAYUZ, ad)


def logo_bul(platform: str) -> str | None:
    # X'in logosu x.png ya da twitter.png olabilir
    for ad in (["x", "twitter"] if platform == "twitter" else [platform]):
        for uzanti in (".svg", ".png", ".webp"):
            if (LOGOLAR / f"{ad}{uzanti}").exists():
                return f"{ad}{uzanti}"
    return None


@app.get("/logo/<platform>")
def logo(platform):
    """logolar/youtube.png gibi bir dosya varsa sekmede o görünür."""
    if platform in PLATFORMLAR and (dosya := logo_bul(platform)):
        return send_from_directory(LOGOLAR, dosya)
    abort(404)


@app.get("/api/durum")
def durum():
    dil = istek_dili()
    with kilit:
        acik = [
            {k: v for k, v in i.items() if not k.startswith("_")}
            | {"dosyalar": [dosya_adi(i, n) for n in range(len(i["_dosyalar"]))], "hata": i["hata"] and cevir(i["hata"], dil)}
            for i in isler.values() if not i["_teslim"] and not i["_iptal"]
        ]
        logolar = [p for p in PLATFORMLAR if logo_bul(p)]
        return jsonify(isler=acik[::-1], gecmis_no=gecmis_no, logolar=logolar,
                       motor=motor.surum if motor else None, motor_yeni=ayar["motor_yeni"])


@app.post("/api/indir")
def indirmeyi_baslat():
    istek = request.get_json() or {}
    try:
        platform, link = linki_coz(str(istek.get("link", "")))
    except LinkHatasi as hata:
        return jsonify(hata=cevir(str(hata), istek_dili())), 400
    bicim, kalite = istek.get("bicim", "MP4"), istek.get("kalite", 1080)
    if bicim not in BICIMLER or kalite not in (SES_KALITELERI if bicim == "MP3" else VIDEO_KALITELERI):
        abort(400)
    akis = {"akis": istek["akis"], "baslik": str(istek.get("baslik") or "")[:300]} if platform == "reddit" and reddit_dosyasi(istek.get("akis")) else None
    with kilit:
        for i in isler.values():
            if (i["link"], i["_istenen"], i["_kalite"]) == (link, bicim, kalite) and not i["_bitis"] and not i["_iptal"]:
                return jsonify(hata=cevir("Bu video zaten iniyor.", istek_dili())), 409
        is_id = secrets.token_hex(6)
        isler[is_id] = {
            "id": is_id, "platform": platform, "link": link, "baslik": None, "bicim": bicim, "kalite": "",
            "durum": "araniyor", "yuzde": 0, "hata": None, "giris": False, "boyut": 0, "sure": 0, "kapak": False,
            "bulma": 0, "indirme": 0, "_kalite": kalite, "_istenen": bicim, "_iptal": False, "_dil": istek_dili(),
            "_akis": akis, "_akislar": [], "_dosyalar": [], "_bitis": None, "_teslim": None,
        }
    threading.Thread(target=indir, args=(is_id,), daemon=True).start()
    return jsonify(id=is_id, platform=platform)


@app.get("/api/dosya/<is_id>/<int:no>")
def dosyayi_ver(is_id, no):
    """Videoyu tarayıcıya yollar; tarayıcı da telefonun Downloads klasörüne kaydeder."""
    with kilit:
        i = isler.get(is_id)
        if not i or i["durum"] != "hazir" or no >= len(i["_dosyalar"]):
            abort(404)
        dosya = i["_dosyalar"][no]
        if not i["_teslim"]:
            i["_teslim"] = time.time()
            alanlar = ("id", "platform", "baslik", "bicim", "kalite", "boyut", "sure", "kapak", "bulma", "indirme")
            gecmise_ekle({k: i[k] for k in alanlar} | {"zaman": int(time.time())})
    return send_file(dosya, as_attachment=True, download_name=dosya_adi(i, no))


@app.delete("/api/is/<is_id>")
def isi_kapat(is_id):
    with kilit:
        i = isler.get(is_id)
        if i:
            i["_iptal"] = True   # süren indirme ilk fırsatta kendini siler
            if i["_bitis"]:
                isi_sil(is_id)
    return "", 204


@app.get("/api/kapak/<is_id>")
def kapak(is_id):
    return send_from_directory(KAPAKLAR, f"{is_id}.jpg", max_age=7 * 86400)


@app.get("/api/gecmis")
def gecmis():
    with kilit:
        return jsonify(gecmisi_oku())


@app.delete("/api/gecmis")
@app.delete("/api/gecmis/<is_id>")
def gecmisten_sil(is_id=None):
    """Tek kayıt, bir platformun kayıtları (?platform=youtube) ya da hepsi."""
    global son_silinen
    platform = request.args.get("platform")
    with kilit:
        son_silinen, kalan = [], []
        for g in gecmisi_oku():
            silinsin = is_id in (None, g["id"]) and platform in (None, g["platform"])
            (son_silinen if silinsin else kalan).append(g)
        gecmisi_yaz(kalan)
    return "", 204


@app.post("/api/gecmis/geri")
def silineni_geri_al():
    global son_silinen
    request.get_json()   # başka siteden gelen basit formları reddeder
    with kilit:
        liste = gecmisi_oku() + son_silinen
        son_silinen = []
        gecmisi_yaz(sorted(liste, key=lambda g: g.get("zaman", 0), reverse=True))
    return "", 204


@app.post("/api/giris")
def girisi_kaydet():
    if not ayar["mobil"]:   # bilgisayarda çerez tarayıcıdan okunur, dışarıdan alınmaz
        abort(404)
    veri = request.get_json() or {}
    if veri.get("platform") not in CEREZ_ALANLARI:
        abort(400)
    with kilit:
        gizli_yaz(CEREZ_DOSYASI, json.dumps(cerezleri_oku() | {veri["platform"]: str(veri.get("cerez", ""))}))
    return "", 204


# ---------------------------------------------------------------- başlat

def yerel_ip() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))  # paket gitmez, sadece hangi ağ kartının seçildiğine bakılır
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def eski_yerden_tasi() -> None:
    """İlk sürümler verileri kodun yanına yazıyordu; varsa yeni yerine alır."""
    VERI.mkdir(parents=True, exist_ok=True)
    for ad in ("gecmis.json", "anahtar.txt", "cerezler.json", "kapaklar"):
        if VERI != KOK and (KOK / ad).exists() and not (VERI / ad).exists():
            shutil.move(KOK / ad, VERI / ad)


def anahtari_al() -> str:
    """Telefonun adresindeki anahtar. Eskiden 8 haneydi, denenerek bulunamasın diye 16 oldu."""
    anahtar = ANAHTAR_DOSYASI.read_text(encoding="utf-8").strip() if ANAHTAR_DOSYASI.exists() else ""
    if len(anahtar) < 16:
        anahtar = secrets.token_hex(8)
        gizli_yaz(ANAHTAR_DOSYASI, anahtar)
    return anahtar


def main() -> None:
    dil = sistem_dili()
    parser = argparse.ArgumentParser(description="Save It!")
    parser.add_argument("--ag", action="store_true", help=cevir("aynı Wi-Fi'daki telefondan açılabilsin", dil))
    parser.add_argument("--tarayici", help=cevir("hesabına girdiğin tarayıcı (ör. firefox)", dil))
    parser.add_argument("--port", type=int, default=8080)
    secim = parser.parse_args()
    ayar["tarayici"] = secim.tarayici
    eski_yerden_tasi()

    print("\n ", cevir("Bilgisayardan aç:", dil), f"http://localhost:{secim.port}")
    if secim.ag:
        ayar["anahtar"] = anahtari_al()
        print(" ", cevir("Telefondan aç:", dil), f"http://{yerel_ip()}:{secim.port}/?k={ayar['anahtar']}")
    if not ffmpeg_yolu():
        print(" ", cevir("Uyarı: ffmpeg yok, videolar düşük kalitede inebilir.", dil))
    print(" ", cevir("Kapatmak için Ctrl+C", dil) + "\n")

    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    flask.cli.show_server_banner = lambda *_: None
    eski_kalintilari_sil()
    sahipsiz_kapaklari_sil()
    threading.Thread(target=motoru_yukle, daemon=True).start()
    threading.Thread(target=temizlikci, daemon=True).start()
    try:
        app.run(host="0.0.0.0" if secim.ag else "127.0.0.1", port=secim.port, threaded=True)
    finally:
        shutil.rmtree(gecici, ignore_errors=True)


if __name__ == "__main__":
    main()
