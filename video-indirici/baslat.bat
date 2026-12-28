@echo off
cd /d "%~dp0"
title Video indirici
if not exist .ortam python -m venv .ortam
if not exist .ortam\Scripts\python.exe (
  echo Python bulunamadi. python.org adresinden Python 3.10 ya da ustunu kur.
  pause
  exit /b 1
)
echo Guncellemeler kontrol ediliyor...
.ortam\Scripts\python.exe -m pip install -q -U --disable-pip-version-check flask "yt-dlp[default,curl-cffi,deno]" imageio-ffmpeg
.ortam\Scripts\python.exe video_indirici.py --ag %*
pause
