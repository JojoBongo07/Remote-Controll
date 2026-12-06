#!/bin/bash
# dlpack.sh slug -> downloads all files into dl/<slug>/ (raw) ; writes meta.txt
S=/tmp/claude-0/-home-user-Remote-Controll/6c0ad908-2c0f-51c5-84f9-de596883bd41/scratchpad
s=$1; d=$S/dl/$s; mkdir -p $d/raw; cd $d
curl -s -m 25 "https://opengameart.org/content/$s" -o page.html
python3 -I - page.html $s > meta.txt <<'PY'
import re,sys,html
t=open(sys.argv[1],encoding='utf8',errors='ignore').read()
title=html.unescape(re.search(r'<title>(.*?) \|',t,re.S).group(1))
i=t.find('Author:'); au=re.search(r'>([^<>\s][^<>]*)<',t[i+10:i+900]) if i>=0 else None
lic2=re.findall(r'field-name-field-art-licenses.*?</div>\s*</div>',t,re.S)
lt=re.findall(r'(CC0|CC-BY-SA [0-9.]+|CC-BY [0-9.]+|CC-BY-NC[^<]*|GPL[^<]*|OGA-BY[^<]*)',lic2[0] if lic2 else '')
print('title=%s\nauthor=%s\nlicense=%s\nurl=https://opengameart.org/content/%s'%(title,au.group(1).strip() if au else '?',','.join(lt),sys.argv[2]))
for u in dict.fromkeys(re.findall(r'href="(https://opengameart.org/sites/default/files/[^"]+)"',t)):
    if '/styles/' in u: continue
    print('file='+u)
PY
[ -d raw/x ] && { head -4 meta.txt; exit; }
grep '^file=' meta.txt | cut -d= -f2- | while read u; do curl -s -m 120 -O --output-dir raw "$u"; done
cd raw; for f in *.zip; do [ -f "$f" ] && mkdir -p x && unzip -q -o -j "$f" '*.wav' '*.ogg' '*.mp3' '*.flac' -d x 2>/dev/null; done
for f in *.7z; do [ -f "$f" ] && $S/tools/venv/bin/python -I -c "
import py7zr,sys,os
with py7zr.SevenZipFile(sys.argv[1]) as z:
    names=[n for n in z.getnames() if n.lower().endswith(('.wav','.ogg','.mp3','.flac'))]
    z.extract(path='x',targets=names)
" "$f"; done
for f in *.ogg *.wav *.mp3 *.flac; do [ -f "$f" ] && { mkdir -p x; mv "$f" x/; }; done
cat ../meta.txt | head -4; find x -type f 2>/dev/null | wc -l; du -sh . | cut -f1
