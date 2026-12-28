"""Android uygulamasının içindeki sunucu. Java tarafı başlatır, "HAZIR <port>" satırını bekler."""

import hashlib
import io
import json
import os
import re
import shutil
import sys
import threading
import time
import traceback
import urllib.request
import zipfile
from pathlib import Path

KOK = Path(__file__).resolve().parent
VERI = Path(os.environ["VERI_KLASORU"])
GUNCEL = VERI / "motor-guncel"
SON_BAKIS = VERI / "son-guncelleme-bakisi"
PORT = 47823


def surum(klasor: Path) -> tuple:
    try:
        metin = (klasor / "yt_dlp" / "version.py").read_text(encoding="utf-8")
        return tuple(map(int, re.search(r"__version__ = '([\d.]+)'", metin).group(1).split(".")))
    except (OSError, AttributeError):
        return ()


def motoru_sec() -> None:
    """Sonradan inen yt-dlp daha yeniyse onu, değilse uygulamayla geleni kullanır."""
    paketli = surum(KOK / "paketler")
    adaylar = sorted((k for k in GUNCEL.glob("*") if k.is_dir()), key=surum, reverse=True)
    secilen = next((k for k in adaylar if not k.name.endswith(".yarim") and surum(k) > paketli), None)
    for k in adaylar:
        if k != secilen:
            shutil.rmtree(k, ignore_errors=True)
    if secilen:
        sys.path.insert(0, str(secilen))
        try:
            import yt_dlp  # noqa: F401
            import yt_dlp.networking.impersonate  # noqa: F401
        except Exception:
            traceback.print_exc()
            sys.path.remove(str(secilen))
            for ad in [m for m in sys.modules if m.split(".")[0] in ("yt_dlp", "yt_dlp_ejs")]:
                del sys.modules[ad]
            shutil.rmtree(secilen, ignore_errors=True)


def pypi(paket: str, istenen: str = "") -> tuple[dict, dict]:
    adres = f"https://pypi.org/pypi/{paket}/{istenen + '/' if istenen else ''}json"
    with urllib.request.urlopen(adres, timeout=20) as y:
        veri = json.load(y)
    tekerlek = next(u for u in veri["urls"] if u["filename"].endswith("-py3-none-any.whl"))
    return veri["info"], tekerlek


def tekerlegi_ac(tekerlek: dict, hedef: Path) -> None:
    if not tekerlek["url"].startswith("https://files.pythonhosted.org/"):
        raise ValueError("beklenmeyen indirme adresi")
    with urllib.request.urlopen(tekerlek["url"], timeout=60) as y:
        ham = y.read()
    if hashlib.sha256(ham).hexdigest() != tekerlek["digests"]["sha256"]:
        raise ValueError("inen dosya bozuk")
    with zipfile.ZipFile(io.BytesIO(ham)) as z:
        z.extractall(hedef, [a for a in z.namelist() if a.startswith(("yt_dlp/", "yt_dlp_ejs/"))])


def guncellemeye_bak(zorla: bool = False) -> None:
    """Siteler sık değiştiği için yt-dlp'nin yeni sürümünü resmî kaynağından (PyPI) indirir."""
    import video_indirici as v
    simdiki = tuple(map(int, v.motoru_yukle().surum.split(".")))
    try:
        if v.ayar["motor_yeni"]:
            return
        if not zorla and SON_BAKIS.exists() and time.time() - SON_BAKIS.stat().st_mtime < 12 * 3600:
            return
        bilgi, tekerlek = pypi("yt-dlp")
        SON_BAKIS.touch()
        yeni = tuple(map(int, bilgi["version"].split(".")))
        gereken = re.search(r">=\s*(\d+)\.(\d+)", bilgi.get("requires_python") or "")
        if yeni <= simdiki or (gereken and tuple(map(int, gereken.groups())) > sys.version_info[:2]):
            return
        yarim, hedef = GUNCEL / f"{bilgi['version']}.yarim", GUNCEL / bilgi["version"]
        shutil.rmtree(yarim, ignore_errors=True)
        yarim.mkdir(parents=True)
        tekerlegi_ac(tekerlek, yarim)
        ejs = next((m.group(1) for g in bilgi.get("requires_dist") or []
                    if (m := re.match(r"yt-dlp-ejs==([\w.]+)", g))), None)
        if ejs:
            tekerlegi_ac(pypi("yt-dlp-ejs", ejs)[1], yarim)
        shutil.rmtree(hedef, ignore_errors=True)
        yarim.rename(hedef)
        v.ayar["motor_yeni"] = bilgi["version"]
    except Exception as hata:  # güncelleme olmazsa eldeki sürümle devam
        print("guncelleme:", hata)


def java_gidince_kapan() -> None:
    while sys.stdin.buffer.read(1):
        pass
    os._exit(0)


def main() -> None:
    threading.Thread(target=java_gidince_kapan, daemon=True).start()
    sys.path.insert(0, str(KOK / "paketler"))

    import logging
    import video_indirici as v
    from werkzeug.serving import make_server

    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    kilit = threading.Lock()

    def motor_oncesi():
        motoru_sec()
        try:
            import curl_tasiyici  # noqa: F401
        except Exception:  # Instagram ve TikTok zorlaşır ama gerisi çalışır
            traceback.print_exc()

    def guncelle(zorla=False):
        with kilit:
            guncellemeye_bak(zorla)

    v.ayar.update(
        mobil=True, anahtar=os.environ["ANAHTAR"], motor_oncesi=motor_oncesi,
        guncelleme_iste=lambda: threading.Thread(target=guncelle, args=(True,), daemon=True).start())
    for klasor in v.gecici.parent.glob("video-indirici-*"):
        if klasor != v.gecici:
            shutil.rmtree(klasor, ignore_errors=True)

    try:
        sunucu = make_server("127.0.0.1", PORT, v.app, threaded=True)
    except (OSError, SystemExit):  # kapı doluysa boş bir tane al
        sunucu = make_server("127.0.0.1", 0, v.app, threaded=True)
    v.sahipsiz_kapaklari_sil()
    threading.Thread(target=v.temizlikci, daemon=True).start()
    threading.Thread(target=guncelle, daemon=True).start()
    print("HAZIR", sunucu.server_port, flush=True)
    sunucu.serve_forever()


if __name__ == "__main__":
    main()
