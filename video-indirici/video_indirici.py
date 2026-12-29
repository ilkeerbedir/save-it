"""
Save It! Kişisel video indirici: YouTube, Instagram, X, TikTok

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


# ---------------------------------------------------------------- yt-dlp

SITELER = ("Youtube", "Instagram", "Twitter", "TikTok")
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
            # 1.700'den fazla sitenin tamamı yerine sadece bu dördü yüklenir.
            siteler = [ie for ie in gen_extractor_classes() if ie.ie_key().startswith(SITELER)]
            motor = types.SimpleNamespace(yt=yt_dlp, siteler=siteler, surum=__version__)
    return motor


def indirici_ac(secenekler: dict):
    m = motoru_yukle()
    ydl = m.yt.YoutubeDL(secenekler, auto_init=False)
    for site in m.siteler:
        ydl.add_info_extractor(site)
    return ydl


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
}


# Instagram'ın "Paylaş" linki: videonun değil, ona yönlendiren bir ara sayfanın adresi
PAYLASIM = re.compile(r"^/share/((p|tv|reels?)/)?[\w-]+/?$")
KISA_ADRESLER = {"youtu.be", "vm.tiktok.com", "vt.tiktok.com"}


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
            return ad, link
        raise LinkHatasi(VIDEO_DEGIL)
    raise LinkHatasi("Bu site desteklenmiyor. YouTube, Instagram, X ya da TikTok linki yapıştır.")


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
    tarayici = {"User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Mobile Safari/537.36"}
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
    """YouTube'un kendi başlığı var; diğerlerinde gönderi yazısının ilk satırı daha anlamlı."""
    adaylar = [bilgi.get("title")]
    if platform != "youtube":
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


CEREZ_ALANLARI = {"instagram": ".instagram.com", "twitter": ".x.com", "tiktok": ".tiktok.com"}


def cerezleri_oku() -> dict:
    try:
        return json.loads(CEREZ_DOSYASI.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def hatayi_cevir(hata: str) -> str:
    h = hata.lower()
    if any(k in h for k in ("private", "only available for registered users who follow")):
        return "Bu video gizli bir hesaba ait."
    if giris_istiyor(hata):
        if ayar["mobil"]:
            return "Bu video giriş istiyor."
        return "Bu video giriş istiyor. Bilgisayarda hesabına Firefox'tan gir, programı --tarayici firefox ile aç."
    if any(k in h for k in ("no video", "there is no video", "unsupported url")):
        return "Bu gönderide video yok."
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
            return "Terminalde yazan adresin tamamını aç (sonunda ?k= olan).", 403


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
    with kilit:
        acik = [
            {k: v for k, v in i.items() if not k.startswith("_")}
            | {"dosyalar": [dosya_adi(i, n) for n in range(len(i["_dosyalar"]))]}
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
        return jsonify(hata=str(hata)), 400
    bicim, kalite = istek.get("bicim", "MP4"), istek.get("kalite", 1080)
    if bicim not in BICIMLER or kalite not in (SES_KALITELERI if bicim == "MP3" else VIDEO_KALITELERI):
        abort(400)
    with kilit:
        for i in isler.values():
            if (i["link"], i["_istenen"], i["_kalite"]) == (link, bicim, kalite) and not i["_bitis"] and not i["_iptal"]:
                return jsonify(hata="Bu video zaten iniyor."), 409
        is_id = secrets.token_hex(6)
        isler[is_id] = {
            "id": is_id, "platform": platform, "link": link, "baslik": None, "bicim": bicim, "kalite": "",
            "durum": "araniyor", "yuzde": 0, "hata": None, "giris": False, "boyut": 0, "sure": 0, "kapak": False,
            "bulma": 0, "indirme": 0, "_kalite": kalite, "_istenen": bicim, "_iptal": False,
            "_akislar": [], "_dosyalar": [], "_bitis": None, "_teslim": None,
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
    parser = argparse.ArgumentParser(description="Save It! video indirici")
    parser.add_argument("--ag", action="store_true", help="aynı Wi-Fi'daki telefondan açılabilsin")
    parser.add_argument("--tarayici", help="hesabına girdiğin tarayıcı (ör. firefox)")
    parser.add_argument("--port", type=int, default=8080)
    secim = parser.parse_args()
    ayar["tarayici"] = secim.tarayici
    eski_yerden_tasi()

    print("\n  Bilgisayardan aç: ", f"http://localhost:{secim.port}")
    if secim.ag:
        ayar["anahtar"] = anahtari_al()
        print("  Telefondan aç:    ", f"http://{yerel_ip()}:{secim.port}/?k={ayar['anahtar']}")
    if not ffmpeg_yolu():
        print("  Uyarı: ffmpeg yok, videolar düşük kalitede inebilir.")
    print("  Kapatmak için Ctrl+C\n")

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
