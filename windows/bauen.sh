#!/bin/bash
# Baut windows/ausgabe/OpMan-Setup-<Version>.exe unter Linux.
# Braucht: apt-get install nsis, python3 mit pip und Pillow, curl, unzip
set -euo pipefail
cd "$(dirname "$0")/.."
PY=3.12.10
V=$(cat VERSION)
B=windows/bau
rm -rf "$B/paket"; mkdir -p "$B/paket/app" "$B/laden" windows/ausgabe

# Python für Windows aus dem offiziellen NuGet-Paket der Python Software Foundation
[ -f "$B/laden/python-$PY.zip" ] || curl -sfL -o "$B/laden/python-$PY.zip" "https://api.nuget.org/v3-flatcontainer/python/$PY/python.$PY.nupkg"
rm -rf "$B/py"; unzip -q "$B/laden/python-$PY.zip" 'tools/*' -d "$B/py"
mv "$B/py/tools" "$B/paket/python"
( cd "$B/paket/python"; rm -rf include libs Lib/test Lib/idlelib Lib/ensurepip Lib/venv Lib/site-packages/* )

# colorama fehlt sonst: pip wertet Windows-Bedingungen hier für Linux aus
python3 -m pip install -q --target "$B/paket/python/Lib/site-packages" --platform win_amd64 --python-version 3.12 \
  --implementation cp --only-binary=:all: --no-compile -r requirements.txt colorama 2>&1 | grep -v 'WARNING' || true
[ -d "$B/paket/python/Lib/site-packages/gevent" ]
rm -rf "$B/paket/python/Lib/site-packages/bin"

cp -- *.py VERSION requirements.txt "$B/paket/app/"
rm -f "$B/paket/app/run.py" "$B/paket/app/gen_cert.py"
cp -r templates static "$B/paket/app/"
cp windows/starten.py windows/Anleitung.html "$B/paket/"

python3 - "$B/paket/opman.ico" "$B/seite.bmp" <<'PY'
import sys
from PIL import Image, ImageDraw
b = Image.new("RGBA", (256, 256))
d = ImageDraw.Draw(b)
d.rounded_rectangle((8, 8, 248, 248), 52, fill="#5b9dff")
for r in (92, 62):
    d.arc((128 - r, 150 - r, 128 + r, 150 + r), 215, 325, fill="white", width=16)
d.ellipse((106, 128, 150, 172), fill="white")
d.rounded_rectangle((119, 150, 137, 218), 8, fill="white")
b.save(sys.argv[1], sizes=[(s, s) for s in (16, 32, 48, 64, 128, 256)])
seite = Image.new("RGB", (164, 314), "#0f1720")        # Bild links im Assistenten
klein = b.resize((96, 96), Image.LANCZOS)
seite.paste(klein, (34, 96), klein)
seite.save(sys.argv[2])
PY

makensis -V2 -INPUTCHARSET UTF8 -DVERSION="$V" -DQUELLE="$PWD/$B/paket" -DBILD="$PWD/$B/seite.bmp" -DAUSGABE="$PWD/windows/ausgabe/OpMan-Setup-$V.exe" windows/setup.nsi
ls -lh windows/ausgabe
