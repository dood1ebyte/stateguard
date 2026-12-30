import numpy as np,soundfile as sf,json,sys,subprocess
from scipy.signal import butter,sosfilt,resample_poly,fftconvolve
SR=48000;T=41.5;N=int(T*SR);Q=json.load(open('cues2.json'));Q['crash'],Q['heal']=24.3,25.75
S='deb/x_sonic-pi-samples/usr/share/sonic-pi/samples/'
def rd(p):
    y,sr=sf.read(p,always_2d=True); y=np.repeat(y,2,1) if y.shape[1]==1 else y[:,:2]
    if sr!=SR: g=np.gcd(sr,SR); y=resample_poly(y,SR//g,sr//g,axis=0)
    return y
sm=lambda n,**k:rd(S+n+'.flac')
db=lambda d:10**(d/20)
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
# --- effects --- (F = exact film time; plain numbers from 20 up are 3 s later in the film)
P=lambda y,t,*a,**k:put(fx,y,F(t),*a,**k)
P(sm('perc_impact1'),0,-9);P(sm('drum_splash_hard'),1,-17);P(sm('vinyl_rewind'),2.1,-7,cut=.75)
P(sm('elec_pop'),2.5,-10);P(bell(nt(77)),2.5,-18);P(sm('elec_blup'),3.3,-14);P(sm('elec_pop'),3.95,-16)
for a_,b_ in((4.0,4.5),(5.5,6.0),(7.0,7.5)): P(whoosh(b_-a_+.2,seed=int(a_*10)),a_-.05,-13)
P(sm('perc_impact2'),4.5,-10);P(boom(.6),4.5,-13);P(boom(.9),7.5,-7);P(sm('perc_impact2'),7.5,-8)
for h_ in (4.5,7.5):
    for i in range(6): P(sm('elec_tick'),h_+.03+i*.06,-12,speed=.8)
P(sm('perc_till'),4.95,-15,cut=1)
P(sm('glitch_perc3'),6.0,-10,cut=.5);P(sm('elec_twip'),6.0,-15)
P(whoosh(.35,500,8000,9),8.2,-9);P(sm('misc_cineboom'),8.48,-6,cut=1.2);P(boom(1.0,120,36),8.5,-3);P(sm('perc_till'),8.55,-12,cut=.9)
P(riser(.72),11.28,-13)
P(boom(1.6,120,36),12,-5);P(sm('drum_cymbal_open'),12,-19)
P(sm('perc_impact1'),13,-8);P(sm('elec_bong'),13,-15)
P(whoosh(.6,300,7000,4),13.3,-14);P(sm('ambi_glass_hum'),13.5,-26,cut=1.5)
P(whoosh(.4,seed=5),16.05,-19);P(sm('perc_impact2'),17,-14)
for i in range(6): P(sm('elec_tick'),17.03+i*.05,-16,speed=.8)
P(sm('glitch_perc3'),17.5,-15,cut=.4);P(sm('perc_impact1'),18.5,-6);P(sm('elec_bong'),18.5,-13);P(sm('elec_blip2'),19.1,-17)
for i,k in enumerate((77,81,84)): P(bell(nt(k),.7),20.1+i*.07,-15)
P(whoosh(.55,300,7000,6),20.8,-13);P(sm('elec_chime'),21.1,-22,cut=1.2)
for i,c in enumerate(Q['fix']): put(fx,sm('elec_flip'),c-.02,-14);put(fx,bell(nt((74,77,81)[i]),.5),c,-14)
for i in range(16): put(fx,sm('elec_tick'),22.46+i*.027,-20)
put(fx,bell(nt(86),.8),22.9,-14);put(fx,whoosh(.4,300,6000,7),23.7,-16)
for k in range(9): put(fx,sm('elec_fuzz_tom'),Q['crash']+k*.06,-21,pan=(-.4,.4)[k%2],cut=.18)
for i,m in enumerate((65,69,72,74,77,81,84,86,89,93)): put(fx,bell(nt(m),.45),Q['heal']+i*.08,-16,pan=(-.35,.35)[i%2])
for i in range(24): put(fx,sm('elec_tick'),28+i*.032,-21,pan=np.sin(i)*.5)
for i,m in enumerate((69,72,76,81,84)): put(fx,bell(nt(m),.8),29.2+i*.05,-16)
put(fx,whoosh(.9,300,7500,8),30.15,-14);put(fx,whoosh(.4,600,9000,10),30.72,-12)
r=np.random.default_rng(1)
for i in range(16): put(fx,sm('elec_tick'),31.3+i*.039,-20+r.uniform(-2,1),speed=r.uniform(.75,1.05))
put(fx,sm('elec_pop'),32,-14);put(fx,sm('elec_wood'),32.5,-12)
for i,c in enumerate(Q['rows']): put(fx,bell(nt((77,81,84)[i]),.6),c+.1,-14)
put(fx,whoosh(.4,300,7000,12),34.66,-13);put(fx,sm('perc_impact1'),35.5,-8);put(fx,boom(1.3),35.5,-8)
put(fx,boom(1.6),38,-10)
# --- the agent's voice ---
v=rd('vo/lie2-am_michael-1.0.wav');nz=np.where(np.abs(v[:,0])>.01)[0];v=v[nz[0]-200:];v=filt(v,'high',90,2);v=v/np.abs(v).max();put(vo,v,F(9.56),-2)
ir=np.random.default_rng(5).standard_normal((int(.9*SR),2))*np.exp(-np.arange(int(.9*SR))/SR*6)[:,None];ir=filt(ir,'band',[250,5000],2);wet=np.stack([fftconvolve(vo[:,c],ir[:,c])[:N] for c in(0,1)],1);vo+=wet/np.abs(wet).max()*db(-17)
# --- song ---
def env(pts):
    t=np.arange(N)/SR; return np.interp(t,[p[0] for p in pts],[db(p[1]) for p in pts])[:,None]
def song(which):
    y=rd(f'mus/{which}s.wav');out=np.zeros((N,2));D=16.036 if which=='836' else 18.005
    a=y[int(D*SR):int((D+2.22)*SR)].copy();a[-600:]*=np.linspace(1,0,600)[:,None];out[:len(a)]+=a
    i0,i1=int(2.48*SR),int(9.5*SR)
    if which=='836': b=y[int((D-8.02)*SR):int((D-8.02)*SR)+i1-i0]*db(13)
    else: b=filt(y[int((D-8.02)*SR):int((D-8.02)*SR)+i1-i0],'low',420,4)*db(-4)
    b=b.copy();b[:2400]*=np.linspace(0,1,2400)[:,None];b[-1500:]*=np.linspace(1,0,1500)[:,None];out[i0:i1]+=b
    c=y[int(D*SR):int(D*SR)+N-12*SR];out[12*SR:12*SR+len(c)]+=c
    out*=env([(0,0),(40.4,0),(41,-3),(41.45,-60)]);ref=np.sqrt((out[int(13*SR):int(35*SR)]**2).mean());return out/ref*db(-15.5 if which=='836' else -17.2)
duck=np.ones(N);f=np.abs(fx).max(1);h=480;e=np.maximum.reduceat(f,np.arange(0,N,h));e=np.interp(np.arange(N),np.arange(len(e))*h,e);duck=1-.22*np.clip(e/.4,0,1)
for w,name in(('836','A'),('1048','B'),(None,'C')):
    m=(song(w)*duck[:,None] if w else 0)+fx*db(-3)+vo*db(-3);m=np.tanh(m*1.12)/1.12;m[-400:]*=np.linspace(1,0,400)[:,None];sf.write(f'out/mix{name}.wav',m,SR,subtype='FLOAT')
    subprocess.run(f'ffmpeg -v error -y -i out/mix{name}.wav -af "acompressor=threshold=-14dB:ratio=2:attack=12:release=140:makeup=1.5dB,volume={sys.argv[1] if len(sys.argv)>1 else 1.5}dB,alimiter=limit=0.84:attack=3:release=60:level=disabled" -ar 48000 out/master{name}.wav',shell=True,check=True)
    r=subprocess.run(f'ffmpeg -hide_banner -i out/master{name}.wav -af ebur128=peak=true -f null -',shell=True,capture_output=True,text=True).stderr.split('Summary')[1];print(name,' '.join(r.split()))
    y,_=sf.read(f'out/master{name}.wav');m=y.mean(1);print('  per second dB',[int(20*np.log10(np.sqrt((m[i*SR:(i+1)*SR]**2).mean())+1e-6)) for i in range(41)])
