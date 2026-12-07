#!/usr/bin/env bash
# Schritt 1: Arbeitskopie aus dem Original erzeugen (Original bleibt unverändert, schreibgeschützt).
#  - HDR (HLG/BT.2020) -> SDR (BT.709) per Hable-Tonemapping, volle Auflösung 1376x1824
#  - konstante 30 fps (Original: 30 fps mit leichtem Jitter, Container meldet 120)
#  - dichte Keyframes (alle 10 Frames) für schnelles, framegenaues Springen beim Rendern
#  - Stereo-Ton (Spur 3, AAC) als unkomprimiertes WAV für den ASMR-Mix
set -euo pipefail
cd "$(dirname "$0")"
SRC=media/source/Granola.mov
mkdir -p media/work
ffmpeg -hide_banner -v warning -stats -i "$SRC" -map 0:0 -an -fps_mode cfr -r 30 \
  -vf "zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p" \
  -c:v libx264 -preset fast -crf 12 -g 10 -bf 0 -colorspace bt709 -color_primaries bt709 -color_trc bt709 \
  -y media/work/granola_sdr.mp4
ffmpeg -hide_banner -v warning -i "$SRC" -map 0:2 -c:a pcm_s24le -ar 48000 -y media/work/granola_stereo.wav
echo "Arbeitskopie fertig."
