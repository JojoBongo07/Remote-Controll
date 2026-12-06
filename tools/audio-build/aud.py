import subprocess, numpy as np, os, sys, glob
SR=44100
def load(path, ss=0, dur=None, filt=None, sr=SR, ch=1):
    cmd=['ffmpeg','-v','error','-nostdin']
    if ss: cmd+=['-ss',str(ss)]
    cmd+=['-i',path]
    if dur: cmd+=['-t',str(dur)]
    f=[]
    if filt: f.append(filt)
    cmd+=(['-af',','.join(f)] if f else [])+['-ac',str(ch),'-ar',str(sr),'-f','f32le','-']
    p=subprocess.run(cmd,capture_output=True)
    a=np.frombuffer(p.stdout,dtype=np.float32)
    if ch>1: a=a.reshape(-1,ch)
    return a.copy()
def feats(a):
    if len(a)==0: return None
    pk=np.abs(a).max()+1e-9; env=np.abs(a)
    idx=np.where(env>pk*0.03)[0]
    act=(idx[-1]-idx[0])/SR if len(idx) else 0
    pp=np.argmax(env)/SR
    sp=np.abs(np.fft.rfft(a[:SR*2]*np.hanning(min(len(a),SR*2))))
    fr=np.fft.rfftfreq(min(len(a),SR*2),1/SR)
    cen=(sp*fr).sum()/(sp.sum()+1e-9)
    rms=np.sqrt((a**2).mean())
    return dict(dur=len(a)/SR,act=act,pk_t=pp,peakdb=20*np.log10(pk),crest=20*np.log10(pk/(rms+1e-9)),cen=cen)
if __name__=='__main__':
    for pat in sys.argv[1:]:
        for f in sorted(glob.glob(pat)):
            a=load(f); r=feats(a)
            if r: print('%-60s dur%5.2f act%5.2f pk@%.3f pk%5.1f crest%5.1f cen%6.0f'%(os.path.relpath(f)[-60:],r['dur'],r['act'],r['pk_t'],r['peakdb'],r['crest'],r['cen']))
