#!/bin/bash
# APK'yı derler. Gerekenler: aapt2, dx, zipalign, apksigner, JDK, python3.12
set -euo pipefail
cd "$(dirname "$0")"
unset _JAVA_OPTIONS
T=/tmp/apk; Y=$T/derleme; J=$T/dis/ap/android-34/android.jar
JL=$T/dis/yda/library/src/main/jniLibs/arm64-v8a; JF=$T/dis/yda/ffmpeg/src/main/jniLibs/arm64-v8a
rm -rf $Y; mkdir -p $Y/{sinif,assets,apk/lib/arm64-v8a,uygulama}

python3 topla.py >/dev/null
P312=/usr/bin/python3.12
$P312 -m compileall -q --invalidation-mode unchecked-hash $T/motor/lib/python3.12 || true

cp -r python/mobil.py python/curl_tasiyici.py ../video-indirici/video_indirici.py ../video-indirici/arayuz $Y/uygulama/
cp -r $T/site $Y/uygulama/paketler
rm -rf $Y/uygulama/paketler/{bin,share}
find $Y/uygulama -name __pycache__ -prune -exec rm -rf {} +
$P312 -m compileall -q --invalidation-mode unchecked-hash $Y/uygulama
(cd $T/motor && zip -qr -9 -X $Y/assets/motor.zip .)
(cd $Y/uygulama && zip -qr -9 -X $Y/assets/uygulama.zip .)
cat $Y/assets/motor.zip $Y/assets/uygulama.zip | sha256sum | cut -c1-16 > $Y/assets/surum.txt

# Renkler ve logo arayüzün tasarım dosyasından gelir, iki yerde ayrı ayrı tutulmaz.
python3 - <<'P'
import json, shutil
r = json.loads(open('../video-indirici/arayuz/tasarim.js', encoding='utf-8').read().split('window.TASARIM =', 1)[1].rstrip().rstrip(';'))['renkler']
open('res/values/renkler.xml', 'w').write(f'<?xml version="1.0" encoding="utf-8"?>\n<resources>\n    <color name="ust">{r["ust"]}</color>\n    <color name="alt">{r["gecmisAlt"]}</color>\n</resources>\n')
shutil.copy('../video-indirici/arayuz/logo.png', 'res/drawable-nodpi/logo.png')
P
aapt2 compile --dir res -o $Y/res.zip
aapt2 link -o $Y/taban.apk -I $J --manifest AndroidManifest.xml --java $Y/gen -A $Y/assets -0 zip --auto-add-overlay $Y/res.zip
javac -nowarn -encoding UTF-8 -source 8 -target 8 -bootclasspath $J -d $Y/sinif $(find java $Y/gen -name '*.java') 2>&1 | grep -v -E "^(Picked|warning|Note|[0-9]+ warning)" || true
dalvik-exchange --dex --min-sdk-version=29 --output=$Y/apk/classes.dex $Y/sinif
cp $JL/libpython.so $JL/libqjs.so $JF/libffmpeg.so $JF/libffprobe.so $Y/apk/lib/arm64-v8a/
cp $Y/taban.apk $Y/imzasiz.apk
(cd $Y/apk && zip -qr -X $Y/imzasiz.apk classes.dex lib)
zipalign -f -p 4 $Y/imzasiz.apk $Y/hizali.apk

# İmza anahtarı bilerek proje klasörünün dışında durur ve depoya hiç girmez.
IMZA="${IMZA_KLASORU:-$HOME/save-it-imza}"
if [ ! -f "$IMZA/imza.p12" ] || [ ! -f "$IMZA/sifre.txt" ]; then
  echo "İmza anahtarı yok: $IMZA içinde imza.p12 ve sifre.txt olmalı." >&2
  echo "Başka bir anahtarla imzalanan APK, telefondaki uygulamanın üstüne kurulmaz." >&2
  exit 1
fi
apksigner sign --ks "$IMZA/imza.p12" --ks-pass "file:$IMZA/sifre.txt" --min-sdk-version 29 --v2-signing-enabled true --v3-signing-enabled true --out ../Save-It.apk $Y/hizali.apk
rm -f ../Save-It.apk.idsig
ls -la ../Save-It.apk
