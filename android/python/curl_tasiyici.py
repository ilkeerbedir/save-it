"""yt-dlp için tarayıcı gibi davranan bağlantı katmanı (Android).

Instagram ve TikTok, tarayıcıya benzemeyen bağlantıları reddedebiliyor. yt-dlp bunun için
curl_cffi kullanır; onun derlenmiş kitaplığı telefondaki Python sürümüne uymadığından
içindeki libcurl burada doğrudan çağrılıyor.

Gövde bir boru (pipe) üzerinden okunur; böylece curl'e Python fonksiyonu vermek gerekmez.
"""

import ctypes
import email.parser
import io
import math
import os
import threading
import types
import urllib.parse
import urllib.request
from ctypes import c_char_p, c_int, c_long, c_longlong, c_void_p

import certifi
from yt_dlp.networking._helper import get_redirect_method
from yt_dlp.networking.common import Features, Response, register_preference, register_rh
from yt_dlp.networking.exceptions import (
    CertificateVerifyError,
    HTTPError,
    IncompleteRead,
    ProxyError,
    SSLError,
    TransportError,
)
from yt_dlp.networking.impersonate import ImpersonateRequestHandler, ImpersonateTarget
from yt_dlp.utils.networking import select_proxy

curl = ctypes.CDLL(os.environ["CURL_KITAPLIGI"])
curl.curl_easy_init.restype = c_void_p
curl.curl_easy_perform.argtypes = [c_void_p]
curl.curl_easy_cleanup.argtypes = [c_void_p]
curl.curl_easy_impersonate.argtypes = [c_void_p, c_char_p, c_int]
curl.curl_easy_strerror.restype = c_char_p
curl.curl_slist_append.argtypes = [c_void_p, c_char_p]
curl.curl_slist_append.restype = c_void_p
curl.curl_slist_free_all.argtypes = [c_void_p]
curl.curl_global_init(c_long(3))

libc = ctypes.CDLL(None)
libc.fdopen.argtypes = [c_int, c_char_p]
libc.fdopen.restype = c_void_p
libc.fclose.argtypes = [c_void_p]
libc.setvbuf.argtypes = [c_void_p, c_char_p, c_int, ctypes.c_size_t]

# curl/curl.h içindeki seçenek numaraları
WRITEDATA, URL, PROXY, ERRORBUFFER = 10001, 10002, 10004, 10010
POSTFIELDS, LOW_SPEED_LIMIT, LOW_SPEED_TIME, HTTPHEADER = 10015, 19, 20, 10023
HEADERDATA, CUSTOMREQUEST, NOBODY, HTTPPROXYTUNNEL = 10029, 10036, 44, 61
CAINFO, NOSIGNAL, SUPPRESS_CONNECT_HEADERS, ACCEPT_ENCODING = 10065, 99, 265, 10102
POSTFIELDSIZE_LARGE, CONNECTTIMEOUT_MS, PROXY_CAINFO = 30120, 156, 10246

HATA_PROXY = {5, 97}
HATA_SERTIFIKA = {60}
HATA_SSL = {35}
HATA_YARIM = {18}


def _metin(deger):
    return c_char_p(deger.encode() if isinstance(deger, str) else deger)


class _Aktarim:
    """Tek bir isteği ayrı bir iş parçacığında yürütür."""

    def __init__(self, url, yontem, basliklar, veri, hedef, proxy, ca, zaman_asimi):
        self.kod = None
        self._hata = ctypes.create_string_buffer(256)
        self._sakla = []  # curl işini bitirene kadar bellekte kalması gerekenler
        self.tutamac = curl.curl_easy_init()
        ayarla = self._ayarla
        kod = curl.curl_easy_impersonate(self.tutamac, hedef.encode(), 1)
        if kod:
            curl.curl_easy_cleanup(self.tutamac)
            raise TransportError(f"desteklenmeyen tarayıcı: {hedef}")

        ayarla(ERRORBUFFER, self._hata)
        ayarla(URL, _metin(url))
        ayarla(ACCEPT_ENCODING, _metin("gzip, deflate, br, zstd"))
        ayarla(NOSIGNAL, c_long(1))
        ayarla(CONNECTTIMEOUT_MS, c_long(int(zaman_asimi * 1000)))
        ayarla(LOW_SPEED_LIMIT, c_long(1))
        ayarla(LOW_SPEED_TIME, c_long(math.ceil(zaman_asimi)))
        ayarla(CAINFO, _metin(ca))
        ayarla(SUPPRESS_CONNECT_HEADERS, c_long(1))
        if proxy:
            ayarla(PROXY, _metin(proxy))
            ayarla(PROXY_CAINFO, _metin(ca))
            if url.startswith("https:"):
                ayarla(HTTPPROXYTUNNEL, c_long(1))
        if veri is not None:
            ayarla(POSTFIELDSIZE_LARGE, c_longlong(len(veri)))
            ayarla(POSTFIELDS, _metin(veri))
        if yontem == "HEAD":
            ayarla(NOBODY, c_long(1))
        elif yontem != ("GET" if veri is None else "POST"):
            ayarla(CUSTOMREQUEST, _metin(yontem))

        self._liste = None
        for ad, deger in basliklar.items():
            satir = f"{ad}: {deger}" if deger else f"{ad};"
            self._liste = curl.curl_slist_append(self._liste, satir.encode("latin-1", "replace"))
        if self._liste:
            ayarla(HTTPHEADER, c_void_p(self._liste))

        self.govde, govde_yaz = os.pipe()
        self._baslik, baslik_yaz = os.pipe()
        self._dosyalar = [libc.fdopen(govde_yaz, b"w"), libc.fdopen(baslik_yaz, b"w")]
        for d in self._dosyalar:
            libc.setvbuf(d, None, 2, 0)  # 2 = _IONBF: her parça beklemeden boruya yazılsın
        ayarla(WRITEDATA, c_void_p(self._dosyalar[0]))
        ayarla(HEADERDATA, c_void_p(self._dosyalar[1]))
        self._is = threading.Thread(target=self._yurut, daemon=True)
        self._is.start()

    def _ayarla(self, secenek, deger):
        self._sakla.append(deger)
        curl.curl_easy_setopt(c_void_p(self.tutamac), c_int(secenek), deger)

    def _yurut(self):
        self.kod = curl.curl_easy_perform(self.tutamac)
        curl.curl_easy_cleanup(self.tutamac)
        if self._liste:
            curl.curl_slist_free_all(self._liste)
        for d in self._dosyalar:
            libc.fclose(d)

    def basliklari_oku(self):
        """Son yanıtın durum kodunu, açıklamasını ve başlıklarını döndürür."""
        ham, blok = b"", b""
        while True:
            while b"\r\n\r\n" not in ham:
                parca = os.read(self._baslik, 65536)
                if not parca:
                    os.close(self._baslik)
                    self.hata_firlat()
                    raise TransportError("sunucu yanıt vermedi")
                ham += parca
            blok, ham = ham.split(b"\r\n\r\n", 1)
            ilk, _, kalan = blok.decode("latin-1").partition("\r\n")
            parcalar = ilk.split(" ", 2)
            durum = int(parcalar[1])
            if durum >= 200:  # 1xx ara yanıtlardır, asıl yanıt arkadan gelir
                break
        threading.Thread(target=self._basliklari_bosalt, daemon=True).start()
        return durum, (parcalar[2] if len(parcalar) > 2 else None), email.parser.HeaderParser().parsestr(kalan)

    def _basliklari_bosalt(self):
        while os.read(self._baslik, 65536):
            pass
        os.close(self._baslik)

    def hata_firlat(self, okunan=0):
        self._is.join()
        if not self.kod:
            return
        mesaj = self._hata.value.decode("utf-8", "replace") or curl.curl_easy_strerror(self.kod).decode()
        mesaj = f"curl: ({self.kod}) {mesaj}"
        if self.kod in HATA_YARIM:
            raise IncompleteRead(partial=okunan)
        if self.kod in HATA_SERTIFIKA:
            raise CertificateVerifyError(mesaj)
        if self.kod in HATA_SSL:
            raise SSLError(mesaj)
        if self.kod in HATA_PROXY or "CONNECT" in mesaj:
            raise ProxyError(mesaj)
        raise TransportError(mesaj)


class _Govde(io.RawIOBase):
    def __init__(self, aktarim):
        self._aktarim = aktarim
        self._okunan = 0
        self._bitti = False

    def readable(self):
        return True

    def read(self, boyut=-1):
        if self._bitti or self.closed:
            return b""
        parcalar, kalan = [], (boyut if boyut is not None and boyut >= 0 else None)
        while kalan is None or kalan > 0:
            parca = os.read(self._aktarim.govde, min(kalan or 1 << 18, 1 << 18))
            if not parca:
                self._bitti = True
                break
            parcalar.append(parca)
            self._okunan += len(parca)
            if kalan is not None:
                kalan -= len(parca)
        if self._bitti:
            os.close(self._aktarim.govde)
            self._aktarim.hata_firlat(self._okunan)
        return b"".join(parcalar)

    def close(self):
        if not self.closed and not self._bitti:
            self._bitti = True
            os.close(self._aktarim.govde)  # curl yazacak yer bulamayınca kendisi durur
        super().close()


@register_rh
class CurlTasiyiciRH(ImpersonateRequestHandler):
    RH_NAME = "curl_tasiyici"
    _SUPPORTED_URL_SCHEMES = ("http", "https")
    _SUPPORTED_FEATURES = (Features.NO_PROXY, Features.ALL_PROXY)
    _SUPPORTED_PROXY_SCHEMES = ("http", "https", "socks4", "socks4a", "socks5", "socks5h")
    _SUPPORTED_IMPERSONATE_TARGET_MAP = {
        ImpersonateTarget("chrome", "152", "windows", "10"): "chrome152",
        ImpersonateTarget("chrome", "146", "macos", "26"): "chrome146",
        ImpersonateTarget("safari", "26.0", "macos", "26"): "safari260",
        ImpersonateTarget("firefox", "147", "macos", "26"): "firefox147",
    }

    def _check_extensions(self, extensions):
        super()._check_extensions(extensions)
        for ad in ("impersonate", "cookiejar", "timeout", "legacy_ssl", "keep_header_casing"):
            extensions.pop(ad, None)

    def send(self, request):
        hedef = self._get_request_target(request)
        try:
            yanit = super().send(request)
        except HTTPError as e:
            e.response.extensions["impersonate"] = hedef
            raise
        yanit.extensions["impersonate"] = hedef
        return yanit

    def _send(self, request):
        kavanoz = self._get_cookiejar(request)
        proxyler = self._get_proxies(request)
        tarayici = self._SUPPORTED_IMPERSONATE_TARGET_MAP[
            self._get_request_target(request) or next(iter(self._SUPPORTED_IMPERSONATE_TARGET_MAP))]
        ca = os.environ.get("SSL_CERT_FILE") or certifi.where()
        url, yontem, veri = request.url, request.method, request.data
        if veri is not None and not isinstance(veri, bytes):
            veri = b"".join(veri)
        basliklar = self._get_impersonate_headers(request)
        elle_cerez = any(b.lower() == "cookie" for b in basliklar)

        for _ in range(6):
            giden = dict(basliklar)
            if not elle_cerez and (cerez := kavanoz.get_cookie_header(url)):
                giden["Cookie"] = cerez
            aktarim = _Aktarim(url, yontem, giden, veri, tarayici, select_proxy(url, proxyler),
                               ca, self._calculate_timeout(request))
            try:
                durum, aciklama, gelen = aktarim.basliklari_oku()
            except Exception:
                os.close(aktarim.govde)
                raise
            kavanoz.extract_cookies(types.SimpleNamespace(info=lambda g=gelen: g), urllib.request.Request(url))
            # curl gövdeyi kendisi açar; eski uzunluk ve sıkıştırma bilgisi artık geçersiz
            if gelen.get("Content-Encoding"):
                del gelen["Content-Encoding"], gelen["Content-Length"]
            yanit = Response(fp=_Govde(aktarim), url=url, headers=gelen, status=durum, reason=aciklama)
            if durum not in (301, 302, 303, 307, 308) or not gelen.get("Location"):
                break
            yeni_yontem = get_redirect_method(yontem, durum)
            if yeni_yontem != yontem:
                yontem, veri = yeni_yontem, None
                basliklar = {k: v for k, v in basliklar.items() if k.lower() not in ("content-type", "content-length")}
            onceki, url = url, urllib.parse.urljoin(url, gelen["Location"])
            if urllib.parse.urlsplit(onceki).hostname != urllib.parse.urlsplit(url).hostname:
                basliklar = {k: v for k, v in basliklar.items() if k.lower() not in ("authorization", "cookie")}
                elle_cerez = False
            yanit.close()
        else:
            raise HTTPError(yanit, redirect_loop=True)

        if not 200 <= durum < 300:
            raise HTTPError(yanit)
        return yanit


@register_preference(CurlTasiyiciRH)
def _tercih(rh, request):
    return -100  # sadece tarayıcı taklidi istendiğinde devreye girsin
