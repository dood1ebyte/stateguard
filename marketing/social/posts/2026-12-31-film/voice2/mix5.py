import numpy as np,soundfile as sf,json,sys,subprocess
from scipy.signal import butter,sosfilt,resample_poly,fftconvolve
_c=np.convolve
def conv(a,k,mode='same'): return fftconvolve(a,k,mode)
D=sys.argv[1];CK=json.load(open(D+'/clock.json'));SR=48000;T=CK['end'];N=int(T*SR);TB=np.array(CK['table']);inv=lambda r:float(np.interp(r,TB,np.arange(len(TB))*CK['step']));Q=json.load(open('cues2.json'));Q['crash'],Q['heal']=24.3,25.75
S='deb/x_sonic-pi-samples/usr/share/sonic-pi/samples/'
def rd(p):
    y,sr=sf.read(p,always_2d=True); y=np.repeat(y,2,1) if y.shape[1]==1 else y[:,:2]
    if sr!=SR: g=np.gcd(sr,SR); y=resample_poly(y,SR//g,sr//g,axis=0)
    return y
sm=lambda n,**k:rd(S+n+'.flac')
db=lambda d:10**(d/20)
AIR=0
def filt(y,k,f,o=4): return sosfilt(butter(o,f,k,fs=SR,output='sos'),y,axis=0)
fx=np.zeros((N,2));vo=np.zeros((N,2))
class Rl(float): pass
F=lambda t:Rl(t)
R=lambda t:t if isinstance(t,Rl) else t+3
def put(b,y,t,g=0,pan=0,speed=1,cut=None,fade=.01):
    if speed!=1: n=int(len(y)/speed); y=np.stack([np.interp(np.linspace(0,len(y)-1,n),np.arange(len(y)),y[:,c]) for c in(0,1)],1)
    if cut: y=y[:int(cut*SR)].copy(); f=min(len(y),int(.08*SR)); y[-f:]*=np.linspace(1,0,f)[:,None]
    y=y/ (np.abs(y).max()+1e-9)*db(g); y=y*np.array([min(1,1-pan),min(1,1+pan)]); i=int(R(t)*SR); 
    if i<0: y=y[-i:]; i=0
    y=y[:max(0,N-i)]; b[i:i+len(y)]+=y
def whoosh(d=.5,lo=300,hi=5000,seed=0):
    r=np.random.default_rng(seed);n=int(d*SR);x=r.standard_normal((n,2));e=np.sin(np.linspace(0,np.pi,n))**2.4;a=filt(x,'band',[lo,hi/2],2);b=filt(x,'band',[hi/3,hi],2);k=np.linspace(0,1,n)[:,None]
    return (a*(1-k)+b*k)*e[:,None]
def riser(d,seed=3):
    r=np.random.default_rng(seed);n=int(d*SR);x=filt(r.standard_normal((n,2)),'band',[700,9000],2);p=np.linspace(0,1,n)[:,None];f=np.cumsum(180*2**(p[:,0]*2.5))/SR;return x*p**2.2*.6+np.sin(2*np.pi*f)[:,None]*p**2*.25
def boom(d=1.4,f0=95,f1=38):
    t=np.arange(int(d*SR))/SR;f=f1+(f0-f1)*np.exp(-t*16);y=np.sin(2*np.pi*np.cumsum(f)/SR)*np.exp(-t*3.6);y=np.tanh(y*1.8);return np.stack([y,y],1)
def bell(f,d=.5):
    t=np.arange(int(d*SR))/SR;y=(np.sin(2*np.pi*f*t)+.35*np.sin(2*np.pi*2*f*t)*np.exp(-t*8))*np.exp(-t*9);return np.stack([y,y],1)
nt=lambda m:440*2**((m-69)/12)
# --- effects (exact film time) ---
P=lambda y,t,*a,**k:put(fx,y,F(inv(t)),*a,**k)
P(sm('perc_impact1'),0,-9);P(sm('drum_splash_hard'),1,-22);P(sm('vinyl_rewind'),2.6,-9,cut=.6)
P(sm('elec_pop'),3.0,-12)
for a_,b_ in((3.5,4.0),(5.0,5.5),(6.5,7.0)): P(whoosh(b_-a_+.2,seed=int(a_*10)),a_-.05,-14)
P(sm('perc_impact2'),4.0,-10);P(boom(.6),4.0,-12);P(boom(.9),7.0,-6);P(sm('perc_impact2'),7.0,-8)
for h_ in (4.0,7.0):
    for i in range(6): P(sm('elec_tick'),h_+.03+i*.06,-14,speed=.8)
P(sm('perc_till'),4.4,-17,cut=1);P(sm('glitch_perc3'),5.5,-9,cut=.5);P(sm('elec_twip'),5.5,-15)
P(whoosh(.35,500,8000,9),7.7,-9);P(sm('misc_cineboom'),7.98,-6,cut=1.1);P(boom(1.0,120,36),8.0,-3);P(sm('perc_till'),8.05,-12,cut=.9)
P(riser(.6),11.4,-15);P(boom(1.6,120,36),12,-5);P(sm('drum_cymbal_open'),12,-19);P(whoosh(.5,300,7000,4),12.15,-16);P(sm('ambi_glass_hum'),12.3,-28,cut=1.5)
P(whoosh(.4,seed=5),13.9,-18);P(sm('perc_impact1'),15,-6);P(sm('elec_bong'),15,-13);P(sm('elec_blip2'),16.6,-16)
for i,k in enumerate((77,81,84)): P(bell(nt(k),.7),17.1+i*.07,-15)
P(whoosh(.55,300,7000,6),17.8,-13);P(sm('elec_chime'),18.05,-22,cut=1.2)
P(whoosh(.35,seed=8),19.4,-17)
for t_,k in((19.75,72),(21.15,74),(21.67,76),(22.45,77),(23.22,79),(23.32,81),(23.42,84),(23.55,86)): P(sm('elec_pop'),t_,-15);P(bell(nt(k),.5),t_,-17)
P(whoosh(.35,300,7000,12),24.05,-15)
for t_ in(24.45,27.05,28.65): P(sm('elec_blup'),t_,-18)
P(sm('elec_flip'),25.68,-12);P(bell(nt(81),.6),25.7,-14)
P(sm('elec_fuzz_tom'),27.15,-18,cut=.2);P(bell(nt(77),.5),27.85,-15);P(bell(nt(84),.6),27.93,-15)
P(sm('elec_twip'),29.45,-14);P(sm('elec_blip2'),29.5,-15);P(whoosh(.4,300,6000,7),30.2,-15)
for i in range(24): P(sm('elec_tick'),33.65+i*.036,-19,pan=np.sin(i)*.5)
P(boom(.9),34.5,-10);P(sm('perc_impact2'),34.5,-13)
for i,k in enumerate((69,72,76,81,84)): P(bell(nt(k),.8),36.65+i*.05,-15)
P(whoosh(.8,300,7500,8),37.05,-15);P(whoosh(.4,600,9000,10),37.6,-14)
P(sm('perc_impact1'),38.2,-9);P(boom(1.3),38.2,-8);P(sm('elec_pop'),39.7,-13);P(bell(nt(84),.7),39.72,-17)
# --- the voices ---
def tidy(p,thr=.01):
    v=rd(p);nz=np.where(np.abs(v[:,0])>thr)[0];v=v[max(0,nz[0]-200):];return filt(v,'high',85,2)
v=rd(D+'/narration.wav')[:N];v=np.pad(v,((0,N-len(v)),(0,0)));v=filt(v,'high',75,2);loud=np.abs(v[:,0])>np.abs(v).max()*.06;v=v/np.sqrt((v[loud]**2).mean())*db(-17)
g=np.abs(v).max(1);h=480;e=np.interp(np.arange(N),np.arange(0,N,h),np.maximum.reduceat(g,np.arange(0,N,h)));gain=np.where(e>.3,(np.maximum(e,.3)/.3)**-.35,1);gain=conv(gain,np.ones(1920)/1920,'same');nar=v*gain[:,None];nar+=filt(nar,'high',9000,1)*float(AIR)
ir0=np.random.default_rng(9).standard_normal((int(.18*SR),2))*np.exp(-np.arange(int(.18*SR))/SR*30)[:,None];w0=np.stack([fftconvolve(nar[:,c],ir0[:,c])[:N] for c in(0,1)],1);nar+=w0/np.abs(w0).max()*db(-31)
v=tidy('vo/lie2-am_michael-1.0.wav');v=v/np.abs(v).max();put(vo,v,F(CK['quote']-.02),-5)
ir=np.random.default_rng(5).standard_normal((int(.9*SR),2))*np.exp(-np.arange(int(.9*SR))/SR*6)[:,None];ir=filt(ir,'band',[250,5000],2);wet=np.stack([fftconvolve(vo[:,c],ir[:,c])[:N] for c in(0,1)],1);vo+=wet/np.abs(wet).max()*db(-19)
talk=np.abs(nar).max(1)>.012;talk=conv(talk.astype(float),np.ones(int(.22*SR)),'same')>.5;talk=conv(talk.astype(float),np.ones(int(.16*SR))/int(.16*SR),'same')
def env(pts):
    t=np.arange(N)/SR; return np.interp(t,[p[0] for p in pts],[db(p[1]) for p in pts])[:,None]
def song(which):
    y=rd(f'mus/{which}s.wav');out=np.zeros((N,2));D_=16.036 if which=='836' else 18.005
    a=y[int(D_*SR):int((D_+inv(2.72))*SR)].copy();a[-600:]*=np.linspace(1,0,600)[:,None];out[:len(a)]+=a
    i0,i1=int(inv(2.98)*SR),int(inv(9.0)*SR);b=y[int((D_-8.02)*SR):int((D_-8.02)*SR)+i1-i0]
    b=(b*db(13) if which=='836' else filt(b,'low',420,4)*db(-4)).copy();b[:2400]*=np.linspace(0,1,2400)[:,None];b[-1500:]*=np.linspace(1,0,1500)[:,None];out[i0:i1]+=b
    i2=int(inv(12)*SR);c=y[int(D_*SR):int(D_*SR)+N-i2];out[i2:i2+len(c)]+=c
    out*=env([(0,0),(T-1.0,0),(T-.45,-3),(T-.05,-60)]);ref=np.sqrt((out[int(inv(13)*SR):int(inv(35)*SR)]**2).mean());return out/ref*db(-15.5 if which=='836' else -17.2)*(10**(-DUCK*talk/20))[:,None]
DUCK=9.5
duck=np.ones(N);f=np.abs(fx).max(1);h=480;e=np.maximum.reduceat(f,np.arange(0,N,h));e=np.interp(np.arange(N),np.arange(len(e))*h,e);duck=1-.22*np.clip(e/.4,0,1)
for w,name in(('836','A'),('1048','B'),(None,'C')):
    m=(song(w)*duck[:,None] if w else 0)+fx*db(-3)*(10**(-4*talk/20))[:,None]+vo*db(-3)+nar*db(1.5);m=np.tanh(m*1.12)/1.12;m[-400:]*=np.linspace(1,0,400)[:,None];sf.write(f'{D}/n{name}.wav',m,SR,subtype='FLOAT')
    subprocess.run(f'ffmpeg -v error -y -i {D}/n{name}.wav -af "acompressor=threshold=-14dB:ratio=2:attack=12:release=140:makeup=1.5dB,volume={sys.argv[2] if len(sys.argv)>2 else 1.5}dB,alimiter=limit=0.84:attack=3:release=60:level=disabled" -ar 48000 {D}/nm{name}.wav',shell=True,check=True)
    r=subprocess.run(f'ffmpeg -hide_banner -i {D}/nm{name}.wav -af ebur128=peak=true -f null -',shell=True,capture_output=True,text=True).stderr.split('Summary')[1];print(name,' '.join(r.split()))
    y,_=sf.read(f'{D}/nm{name}.wav');m=y.mean(1);print('  per second dB',[int(20*np.log10(np.sqrt((m[i*SR:(i+1)*SR]**2).mean())+1e-6)) for i in range(int(T))])

sf.write(D+'/voiceonly.wav',nar+vo*db(-3),SR)
