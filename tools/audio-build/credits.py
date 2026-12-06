import sys,os,json,re,collections
sys.argv=['x']
import build
S=build.S; OUT=build.OUT
packs=collections.OrderedDict(); out_src=collections.OrderedDict()
def meta(pack):
    m={}
    for l in open(S+'/dl/'+pack+'/meta.txt',encoding='utf8'):
        if '=' in l and not l.startswith('file='): k,v=l.rstrip('\n').split('=',1); m[k]=v
    return m
for name,kind,layers,kw in build.SPEC:
    for l in layers:
        pack=l['src'].split('/')[0]; f=os.path.basename(l['src'])
        packs.setdefault(pack,meta(pack)); out_src.setdefault(name,[]).append((pack,f))
for p,m in packs.items(): assert m['license']=='CC0',(p,m)
# manifest
files=sorted(f[:-4] for f in os.listdir(OUT) if f.endswith('.mp3'))
json.dump({'v':1,'files':files},open(OUT+'/manifest.json','w'),separators=(',',':'))
tot=sum(os.path.getsize(OUT+'/'+f+'.mp3') for f in files)
L=[]
L.append('# Sound credits\n')
L.append('All audio in this folder is derived from **CC0 1.0 (public domain)** recordings from OpenGameArt.org (no CC-BY/CC-BY-SA/NC material is used).')
L.append('The files were trimmed, loudness-normalised, partly layered/pitched and encoded to MP3 with ffmpeg (`tools/audio-build/build.py`); loops are crossfaded.')
L.append('CC0 requires no attribution; credit is given anyway. Kenney.nl itself was unreachable, but Kenney\'s "Sci-Fi Sounds" (CC0) is mirrored by its author on OpenGameArt and was used from there.\n')
L.append('Total size: %d files, %.2f MB.\n'%(len(files),tot/1048576))
L.append('## Source packs\n')
L.append('| Pack | Author | License | Source page |\n|---|---|---|---|')
for p,m in packs.items(): L.append('| %s | %s | %s | %s |'%(m['title'],m['author'],m['license'],m['url']))
L.append('\n## Output files and their sources\n')
L.append('| Output | Source files (pack / original file) |\n|---|---|')
groups=collections.OrderedDict()
for n,src in out_src.items():
    g=re.sub(r'_\d+$','',n); groups.setdefault(g,[]).append((n,src))
for g,items in groups.items():
    for n,src in items:
        L.append('| %s.mp3 | %s |'%(n,'; '.join('%s / `%s`'%(packs[p]['title'],f) for p,f in src)))
open(OUT+'/CREDITS.md','w',encoding='utf8').write('\n'.join(L)+'\n')
auth=sorted({m['author'] for m in packs.values()},key=str.lower)
print(len(files),tot, ', '.join(auth))
