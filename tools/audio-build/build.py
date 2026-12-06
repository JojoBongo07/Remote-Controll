import sys, os, re, json, subprocess, numpy as np
S='/tmp/claude-0/-home-user-Remote-Controll/6c0ad908-2c0f-51c5-84f9-de596883bd41/scratchpad'
sys.path.insert(0,S+'/tools')
import aud, soundfile as sf
SR=44100
DL=S+'/dl'
OUT='/home/user/Remote-Controll/sounds'
TMP=S+'/build_tmp'; os.makedirs(TMP,exist_ok=True)
def P(pack,rel): return pack+'/raw/x/'+rel
def L(src,ss=0,t=None,filt=None,g=0,d=0,semis=0):
    return dict(src=src,ss=ss,t=t,filt=filt,g=g,d=d,semis=semis)
def db(x): return 10**(x/20)

def render(layers, ch=1):
    parts=[]
    for l in layers:
        f=[]
        f.append('aresample=%d'%SR)
        if l['semis']: f.append('asetrate=%d*%f,aresample=%d'%(SR,2**(l['semis']/12),SR))
        if l['filt']: f.append(l['filt'])
        a=aud.load(DL+'/'+l['src'],ss=l['ss'],dur=l['t'],filt=','.join(f),ch=ch)
        pk=np.abs(a).max()+1e-9
        a=a/pk*db(l['g'])
        parts.append((int(l['d']*SR),a))
    n=max(o+len(a) for o,a in parts)
    out=np.zeros((n,)+((ch,) if ch>1 else ()),dtype=np.float32)
    for o,a in parts: out[o:o+len(a)]+=a
    return out

def fade(a,fin,fout):
    a=a.copy(); n=len(a)
    fi=int(fin*SR); fo=int(fout*SR)
    if fi>0: 
        r=np.linspace(0,1,min(fi,n),dtype=np.float32); a[:len(r)]*= (r if a.ndim==1 else r[:,None])
    if fo>0:
        r=np.linspace(1,0,min(fo,n),dtype=np.float32); a[n-len(r):]*= (r if a.ndim==1 else r[:,None])
    return a

def trim_sfx(a,tmax=None,tail=0.03):
    env=np.abs(a if a.ndim==1 else a.max(axis=1))
    pk=env.max()
    idx=np.where(env>pk*db(-42))[0]
    s=max(0,idx[0]-int(0.002*SR)); e=min(len(a),idx[-1]+int(tail*SR))
    a=a[s:e]
    cut=False
    if tmax and len(a)>tmax*SR: a=a[:int(tmax*SR)]; cut=True
    return fade(a,0.0005,0.06 if cut else 0.025)

def active_rms_db(a):
    m=a if a.ndim==1 else a.mean(axis=1)
    h=int(0.01*SR); n=len(m)//h
    if n==0: return -60
    pw=np.array([ (m[i*h:(i+1)*h]**2).mean() for i in range(n)])
    thr=pw.max()*10**(-2.5)
    return 10*np.log10(pw[pw>=thr].mean()+1e-12)

def norm_sfx(a,target=-18.0,peak=-1.0):
    r=active_rms_db(a); pkdb=20*np.log10(np.abs(a).max()+1e-9)
    g=min(target-r, peak-pkdb)
    return a*db(g)

def lufs(path):
    p=subprocess.run(['ffmpeg','-nostdin','-hide_banner','-i',path,'-af','ebur128=peak=true','-f','null','-'],capture_output=True,text=True)
    m=re.findall(r'I:\s+(-?[\d.]+) LUFS',p.stderr); return float(m[-1]) if m else -23.0

def loopify(a,cf):
    n=len(a); c=int(cf*SR)
    if n<=2*c: raise Exception('too short')
    t=np.linspace(0,1,c,dtype=np.float32); fi=np.sin(t*np.pi/2); fo=np.cos(t*np.pi/2)
    if a.ndim>1: fi=fi[:,None]; fo=fo[:,None]
    out=a[:n-c].copy()
    out[:c]=a[:c]*fi + a[n-c:]*fo
    return out

def encode(a,name,ch,kbps):
    wav=TMP+'/'+name+'.wav'
    a=np.clip(a,-1,1)
    sf.write(wav,a,SR,subtype='PCM_16')
    mp3=OUT+'/'+name+'.mp3'
    subprocess.run(['ffmpeg','-y','-v','error','-nostdin','-i',wav,'-ac',str(ch),'-c:a','libmp3lame','-b:a','%dk'%kbps,mp3],check=True)
    return os.path.getsize(mp3)

def build(name,kind,layers,t=None,cf=0.0,target=None,tail=0.03):
    ch=2 if kind in ('amb','mus') else 1
    a=render(layers,ch=ch)
    if kind=='sfx':
        a=trim_sfx(a,t,tail); a=norm_sfx(a,target or -18.0); kb=96
    elif kind in ('loop','amb','mus'):
        if cf: a=loopify(a,cf)
        wav=TMP+'/m_'+name+'.wav'; sf.write(wav,a,SR,subtype='PCM_16')
        tg=target or {'loop':-22,'amb':-27,'mus':-24}[kind]
        g=tg-lufs(wav); pk=np.abs(a).max(); g=min(g,-1.0-20*np.log10(pk+1e-9))
        a=a*db(g); kb={'loop':96,'amb':96,'mus':80}[kind]
    return encode(a,name,ch,kb)

SPEC=[]
def add(name,kind,layers,**kw): SPEC.append((name,kind,layers,kw))
def var(prefix,items,kind='sfx',**kw):
    for i,layers in enumerate(items,1): add('%s_%d'%(prefix,i),kind,layers,**kw)

R='80-cc0-rpg-sfx'; B75='75-cc0-breaking-falling-hit-sfx'; S1='100-cc0-sfx'; S2='100-cc0-sfx-2'; MW='100-cc0-metal-and-wood-sfx'
SF='50-cc0-sci-fi-sfx'; KN='sci-fi-sounds'; CR='80-cc0-creature-sfx'; CR2='80-cc0-creture-sfx-2'; WS='40-cc0-water-splash-slime-sfx'
FS='fantozzis-footsteps-grasssand-stone'; FSd='Fantozzi-footsteps/ogg/'
IM='impact'; UI='ui-sound-effects-button-clicks-user-feedback-notifications'; UI2='ui-sounds'
thumpS=lambda g=-5: L(P(IM,'qubodupImpact/qubodupImpactStone.flac'),filt='lowpass=f=500',g=g)
# ---------------- Abbau
var('mine_stein',[
 [L(P(S2,'sfx100v2_stones_01.ogg'),t=.5),thumpS()],
 [L(P(S2,'sfx100v2_stones_03.ogg'),t=.5),thumpS()],
 [L(P(R,'item_stone_04.ogg'),t=.4)],
 [L(P(R,'stones_04.ogg'),t=.4)]],t=.5)
var('mine_erz',[
 [L(P(MW,'metal_hit_01.ogg'),t=.7)],[L(P(MW,'metal_hit_05.ogg'),t=.7)],
 [L(P(KN,'impactMetal_000.ogg'),t=.7)],[L(P(KN,'impactMetal_002.ogg'),t=.7)]],t=.7)
var('mine_kristall',[
 [L(P(R,'item_gem_01.ogg'),t=.5)],[L(P(R,'item_gem_03.ogg'),t=.5)],
 [L(P(B75,'bfh1_glass_hit_01.ogg'),t=.5)],[L(P(S1,'glass_03.ogg'),t=.55)]],t=.6)
crk=lambda n,g=-6: L(P(MW,'wood_cracking_0%d.ogg'%n),t=.3,g=g)
var('mine_faser',[
 [L(P('20-rustles-dry-leaves','rustle/rustle10.flac'),t=.45),crk(1)],
 [L(P('20-rustles-dry-leaves','rustle/rustle09.flac'),t=.5),crk(3)],
 [L(P('20-rustles-dry-leaves','rustle/rustle12.flac'),t=.5)],
 [L(P('20-rustles-dry-leaves','rustle/rustle17.flac'),t=.5),crk(2)]],t=.5)
var('mine_spore',[[L(P(WS,'slime_%02d.ogg'%n),t=.5)] for n in (2,5,8,11)],t=.5)
fire=lambda ss,g=-3,d=.02: L(P('fire-crackling','fire-1.wav'),ss=ss,t=.4,g=g,d=d,filt='highpass=f=800')
var('mine_glut',[
 [L(P(R,'stones_01.ogg'),t=.5),fire(.2)],[L(P(B75,'bfh1_rock_falling_08.ogg'),t=.4),fire(.9)],
 [L(P(S2,'sfx100v2_stones_02.ogg'),t=.5),fire(1.5)],[L(P(B75,'bfh1_rock_hit_01.ogg')),fire(2.1,g=-1)]],t=.55)
ff=lambda n:L(P(KN,'forceField_00%d.ogg'%n),t=.9,g=-9,filt='lowpass=f=3500')
var('mine_leere',[
 [L(P(R,'item_gem_04.ogg'),t=.7,semis=-5),ff(0)],[L(P(B75,'bfh1_glass_hit_02.ogg'),t=.6,semis=-7),ff(1)],
 [L(P(R,'item_gem_01.ogg'),t=.6,semis=-6),ff(2)],[L(P(S1,'glass_04.ogg'),t=.9,semis=-4),ff(3)]],t=1.0)
var('mine_stern',[
 [L(P(S1,'gong_01.ogg'),t=1.1,semis=2)],[L(P(S1,'gong_02.ogg'),t=1.0)],
 [L(P(S2,'sfx100v2_metal_hit_01.ogg'),t=.8,semis=-3),L(P(S1,'gong_02.ogg'),t=.9,g=-8)],
 [L(P(S1,'bell_03.ogg'),t=1.2,semis=-5)]],t=1.2)
# ---------------- Knoten gebrochen
var('done_stein',[[L(P(B75,'bfh1_rock_breaking_0%d.ogg'%n),t=.9)] for n in (1,2,3)],t=.9)
var('done_erz',[[L(P(MW,'metal_falling_0%d.ogg'%n),t=.9)] for n in (1,2)],t=.9)
var('done_kristall',[[L(P(B75,'bfh1_glass_breaking_0%d.ogg'%n),t=1.0)] for n in (1,3,5)],t=1.0)
var('done_pflanze',[[L(P(MW,'wood_breaking_0%d.ogg'%n),t=.8)] for n in (1,2)],t=.8)
var('done_spore',[[L(P('8-wet-squish-slurp-impacts','impsplat/impactsplat0%d.mp3.flac'%n),t=.8)] for n in (1,3)],t=.8)
var('perfect',[[L(P(S1,'bell_02.ogg'),t=.5)],[L(P('pleasing-bell-sound-effect','pleasing-bell.wav'),t=.6)]],t=.6)
var('miss',[[L(P(S1,'hit_03.ogg'),t=.3)],[L(P(S1,'hit_04.ogg'),t=.3)]],t=.3)
# ---------------- Schritte
sand=lambda f:[L(P(FS,FSd+f),t=.4)]
var('step_0',[sand('Fantozzi-SandL1.ogg'),sand('Fantozzi-SandR1.ogg'),sand('Fantozzi-SandL2.ogg'),[L(P('different-steps-on-wood-stone-leaves-gravel-and-mud','gravel.ogg'),t=.45)]],t=.45)
var('step_1',[[L(P('4-dry-snow-steps','qubodup-snow_steps_dry/snow_step_dry-0%d.flac'%n),t=.45)] for n in (1,2,3,4)],t=.45)
cor=lambda n:[L(P('42-snow-and-gravel-footsteps','Corsica_S-Walking_in_Snow/Corsica_S-Walking_on_snow_covered_gravel_%02d.flac'%n),t=.4)]
var('step_2',[[L(P('different-steps-on-wood-stone-leaves-gravel-and-mud','leaves01.ogg'),t=.35)],[L(P('different-steps-on-wood-stone-leaves-gravel-and-mud','leaves02.ogg'),t=.35)],cor(1),cor(9)],t=.4)
var('step_3',[[L(P('25-cc0-mud-sfx','mud_%02d.ogg'%n),t=.4)] for n in (6,10,13,22)],t=.4)
var('step_4',[sand('Fantozzi-StoneL1.ogg'),sand('Fantozzi-StoneR1.ogg'),sand('Fantozzi-StoneL2.ogg'),sand('Fantozzi-StoneR2.ogg')],t=.4)
var('land',[
 [L(P(CR2,'stomp_01.ogg'),filt='lowpass=f=1800',t=.45),L(P(S2,'sfx100v2_footstep_01.ogg'),g=-4,t=.3)],
 [L(P(B75,'bfh1_rock_falling_02.ogg'),t=.5)],
 [L(P('different-steps-on-wood-stone-leaves-gravel-and-mud','stone01.ogg'),semis=-5,t=.4),thumpS(-3)]],t=.5,target=-17)
# ---------------- Ablieferung, Kauf, Rakete
var('dep',[[L(P(R,'item_coins_0%d.ogg'%n),t=.5)] for n in (1,2,3,4)],t=.5)
var('buy',[[L(P(UI,'Ding.ogg'),t=1.0),L(P('level-up-power-up-coin-get-13-sounds','Coin01.aif'),t=1.2,g=-6,d=.03)],
           [L(P(UI,'ding_deep.ogg'),t=1.2),L(P('level-up-power-up-coin-get-13-sounds','Coin01.aif'),t=1.2,g=-6,d=.03)]],t=1.3)
var('buy_big',[[L(P('level-up-power-up-coin-get-13-sounds','Upper01.aif'),t=2.8)],[L(P('level-up-power-up-coin-get-13-sounds','Rise05.aif'),t=2.8)]],t=2.8,tail=.2)
var('fanfare',[[L(P(UI2,'complete.ogg'),t=3.2)]],t=3.2,tail=.2)
# ---------------- UI
var('click',[[L(P(UI,'click_2.ogg'),t=.2)],[L(P(UI,'click_3.ogg'),t=.2)],[L(P(S1,'switch_01.ogg'),t=.2)]],t=.2)
var('tick',[[L(P(SF,'terminal_0%d.ogg'%n),t=.18)] for n in (1,5,7)],t=.18)
var('open',[[L(P(KN,'doorOpen_00%d.ogg'%n),t=.5)] for n in (0,1)],t=.5)
var('close',[[L(P(KN,'doorClose_00%d.ogg'%n),t=.5)] for n in (0,1)],t=.5)
var('deny',[[L(P(UI,'negative_sound.ogg'),t=.6)],[L(P(UI,'negative_sound2.ogg'),t=.6)]],t=.6)
# ---------------- Gefahr
var('heart',[[L(P('heartbeat-sounds','heartbeat_slow_0.wav'),t=.62)],[L(P('heartbeat-sounds','heartbeat_fast_0.wav'),t=.5)],
             [L(P('heartbeat-single-sound','heartbeat.mp3_.flac'),ss=.14,t=.6)]],t=.62,target=-20)
var('ko',[[L(P(KN,'lowFrequency_explosion_001.ogg'),t=1.0,filt='lowpass=f=500'),L(P(S1,'slam_02.ogg'),g=-4,t=.5,filt='lowpass=f=900')],
          [L(P(S1,'slam_02.ogg'),semis=-4,t=.7,filt='lowpass=f=700'),L(P(R,'stones_01.ogg'),g=-8,t=.3)]],t=1.0,target=-17)
# ---------------- Meteor
var('whoosh',[[L(P(SF,'rocket_01.ogg'),t=1.9,filt='lowpass=f=6000')],
              [L(P(S2,'sfx100v2_air_01.ogg'),t=1.0,filt='areverse,lowpass=f=6000'),L(P(S2,'sfx100v2_air_01.ogg'),t=1.4,d=1.0,g=0,filt='lowpass=f=6000')]],t=2.3,tail=.2,target=-20)
var('boom',[[L(P(KN,'explosionCrunch_002.ogg'),t=1.3)],[L(P(KN,'explosionCrunch_004.ogg'),t=2.0)],
            [L(P(KN,'lowFrequency_explosion_000.ogg'),t=2.0),L(P(KN,'explosionCrunch_000.ogg'),g=-5,t=.8)]],t=2.0,tail=.2,target=-16)
add('boom_far_1','sfx',[L(P('muffled-distant-explosion','NenadSimic%20-%20Muffled%20Distant%20Explosion.wav'),t=4.5)],t=4.5,tail=.3,target=-20)
# ---------------- Krümler, Schockpuls
var('squeak',[[L(P(CR,'cute_0%d.ogg'%n),t=.45)] for n in (1,2,3,5)],t=.45,target=-19)
var('squeal',[[L(P(CR,'hurt_04.ogg'),semis=5,t=.4)],[L(P(CR,'scream_02.ogg'),semis=7,t=.7)],[L(P(CR,'cute_10.ogg'),semis=4,t=.5)]],t=.7,target=-18)
var('zap',[[L(P(KN,'laserLarge_002.ogg'),t=.7,filt='lowpass=f=5000'),L(P(KN,'lowFrequency_explosion_001.ogg'),g=-8,t=.5,filt='lowpass=f=300',d=.04)],
           [L(P(KN,'forceField_002.ogg'),t=.9),L(P(KN,'lowFrequency_explosion_001.ogg'),g=-8,t=.5,filt='lowpass=f=300',d=.04)]],t=.9,target=-18)
var('count',[[L(P(SF,'beep_02.ogg'),t=.4)],[L(P(SF,'beep_03.ogg'),t=.4)]],t=.4)
# ---------------- Schleifen
add('loop_jet','loop',[L(P(KN,'thrusterFire_003.ogg'))],cf=.4,target=-22)
add('loop_drill','loop',[L(P(SF,'loop_machine_01.ogg'))],cf=.25,target=-24)
add('loop_roar_lo','loop',[L(P('rocket-engine','rocket_engine.001.wav'),t=6.0),L(P(KN,'spaceEngineLow_001.ogg'),g=-4)],cf=.6,target=-20)
add('loop_roar_hi','loop',[L(P(KN,'spaceEngineLarge_002.ogg'))],cf=.5,target=-26)
# ---------------- Ambience (Stereo)
add('amb_z0','amb',[L(P('wind1','wind1.wav'),ss=5,t=24)],cf=3,target=-30)
add('amb_z1','amb',[L(P('wind1','wind5.wav'),ss=12,t=24,semis=3,filt='highpass=f=250')],cf=3,target=-31)
add('amb_z2','amb',[L(P('fireplace-sound-loop','fire.wav'),ss=2,t=26,filt='lowpass=f=9000'),L(P('underwater-or-space-engine-rumble','deep_rumble.ogg'),ss=10,t=26,g=-14,filt='lowpass=f=200')],cf=3,target=-28)
add('amb_z3','amb',[L(P('swamp-environment-audio','swamp.ogg'),ss=30,t=26)],cf=3,target=-29)
add('amb_z4','amb',[L(P('loopable-dungeon-ambience','dungeon_ambient_1_0.ogg'),ss=20,t=24),L(P('dripping-water-loop','atmosbasement.mp3_.flac'),ss=0,t=24,g=-5)],cf=3,target=-30)
add('amb_cricket','amb',[L(P('swamp-environment-audio','cricket_2.ogg'),t=13.7)],cf=1.5,target=-32)
# ---------------- Musik (Stereo)
add('mus_day','mus',[L(P('another-space-background-track','ObservingTheStar.ogg'),ss=24,t=72)],cf=6,target=-25)
add('mus_night','mus',[L(P('galactic-temple','GalacticTemple.ogg'),ss=32,t=72)],cf=6,target=-26)

if __name__=='__main__':
    only=sys.argv[1:] 
    tot=0; sizes={}
    for name,kind,layers,kw in SPEC:
        if only and not any(name.startswith(o) for o in only): continue
        try: sz=build(name,kind,layers,**kw)
        except Exception as e: print('FAIL',name,e); continue
        sizes[name]=sz; tot+=sz
    print('built',len(sizes),'files',tot//1024,'KB')
