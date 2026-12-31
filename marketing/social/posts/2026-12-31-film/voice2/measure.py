# plain measurements of our own recordings: words heard, pace, pauses, pitch movement, loudness movement, brightness
import numpy as np,soundfile as sf,sys,os,json,re
from scipy.signal import resample_poly
from math import gcd
from faster_whisper import WhisperModel
w=WhisperModel('base.en',device='cpu',compute_type='int8',cpu_threads=2)
def load(f):
    y,sr=sf.read(f); y=y.mean(1) if y.ndim>1 else y; g=gcd(sr,16000); return resample_poly(y,16000//g,sr//g).astype('float32'),y,sr
def pitch(y,sr=16000,n=1024,h=160):
    out=[]; 
    for i in range(0,len(y)-n,h):
        s=y[i:i+n]*np.hanning(n); e=np.sqrt((s**2).mean())
        if e<.01: out.append(np.nan); continue
        a=np.fft.irfft(np.abs(np.fft.rfft(s,2*n))**2)[:n]; a/=a[0]; lo,hi=sr//400,sr//70; k=lo+a[lo:hi].argmax(); out.append(sr/k if a[k]>.45 else np.nan)
    return np.array(out)
norm=lambda s:re.sub(r'[^a-z0-9 ]','',s.lower().replace('-',' ')).split()
def werr(a,b):
    d=np.arange(len(b)+1)
    for i,x in enumerate(a,1):
        p=d.copy(); d[0]=i
        for j,z in enumerate(b,1): d[j]=min(p[j]+1,d[j-1]+1,p[j-1]+(x!=z))
    return d[-1]
REF=norm(open(sys.argv[1]).read())
for f in sys.argv[2:]:
    y,raw,sr=load(f); y=y/np.abs(y).max()*.7; seg,_=w.transcribe(y,word_timestamps=True,language='en'); W=[x for g in seg for x in g.words]; got=norm(' '.join(x.word for x in W))
    p=pitch(y); q=p[~np.isnan(p)]; st=12*np.log2(q/np.median(q)); st=st[np.abs(st)<11]
    e=np.sqrt(np.convolve(y**2,np.ones(320)/320,'same'))[::160]; quiet=e<.012; runs=[len(r) for r in ''.join('1' if a else '0' for a in quiet).strip('1').split('0') if len(r)>=12]
    talk=len(e)/100-sum(runs)/100; F=np.abs(np.fft.rfft(raw))**2; fr=np.fft.rfftfreq(len(raw),1/sr); floor=20*np.log10(np.percentile(e,3)+1e-6)
    print(f"{os.path.basename(f):22s} wrong words {werr(REF,got)}/{len(REF)}  words/s {len(REF)/talk:.2f}  pitch {np.median(q):3.0f}Hz moves {np.percentile(st,95)-np.percentile(st,5):4.1f} st  pauses {len(runs)} avg {np.mean(runs or [0])/100:.2f}s  length {len(e)/100:4.1f}s  floor {floor:4.0f}dB  air {10*np.log10(F[fr>7000].sum()/F.sum()):.0f}dB",flush=True)
    if werr(REF,got): print('    heard:',' '.join(got))
