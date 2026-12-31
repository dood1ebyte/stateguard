# choose the best take of each passage and join them: pick.py <tag> <reference.wav> <out.wav> [n:take ...]
import numpy as np,soundfile as sf,sys,glob,re,os
sys.argv,av=['x','cast.txt'],sys.argv
exec(open('measure.py').read().split("REF=norm(")[0])
tag,ref,out=av[1:4]; force=dict(a.split(':') for a in av[4:])
P={}; exec('P='+open('take_v.py').read().split('\nP=')[1].split('\nref,')[0])
nums=lambda s:re.sub(r'\btwo hundred and twelve\b','212',re.sub(r'\btwo hundred and ninety\b','290',s)).replace('state guard','stateguard').replace('crash tools','crashed tools').replace('ais','ai s')
def spec(y): 
    e=np.sqrt(np.convolve(y**2,np.ones(400)/400,'same')); v=y[e>e.max()*.1]; n=len(v)//512; F=np.abs(np.fft.rfft(v[:n*512].reshape(n,512)*np.hanning(512),axis=1))**2; b=np.array_split(F.mean(0)[2:230],24); s=10*np.log10(np.array([x.mean() for x in b])+1e-12); return s-s.mean()
ry,_,_=load(ref); rs=spec(ry); rp=np.nanmedian(pitch(ry/np.abs(ry).max()*.7)); parts=[]
for n in sorted({int(f.split('_')[-2]) for f in glob.glob(f'take/{tag}_*_*.wav')}):
    want=norm(nums(' '.join(norm(P[n])))); best=None
    for f in sorted(glob.glob(f'take/{tag}_{n}_*.wav')):
        y,raw,sr=load(f); y=y/np.abs(y).max()*.7; seg,_=w.transcribe(y,word_timestamps=True,language='en',initial_prompt='StateGuard.'); W=[x for g in seg for x in g.words]; got=norm(re.sub(r'\b0\b','zero',nums(' '.join(norm(' '.join(x.word for x in W))))))
        if n==2:
            ks=[norm(x.word)[:1] for x in W]; hit=[i for i,k in enumerate(ks) if k==['said']]
            if hit:
                a=int((W[hit[-1]].end-.12)*16000); b=int((W[hit[-1]+1].start+.12)*16000) if hit[-1]+1<len(W) else len(y); en=np.convolve(y**2,np.ones(320)/320,'same')[a:b]; c=a+int(en.argmin()); y=y[:c]; raw=raw[:int(c/16000*sr)]
        p=pitch(y); q=p[~np.isnan(p)]; st=12*np.log2(q/np.median(q)); st=st[np.abs(st)<11]; mv=np.percentile(st,95)-np.percentile(st,5)
        e=np.sqrt(np.convolve(y**2,np.ones(320)/320,'same'))[::160]; on=e>.012; talk=on.sum()/100; pace=len(want)/talk; idx=np.nonzero(on)[0]; tail=(len(e)-idx[-1])/100
        gaps=[len(r) for r in ''.join('0' if a else '1' for a in on[idx[0]:idx[-1]]).split('0') if len(r)>=12]; d=np.sqrt(((spec(y)-rs)**2).mean()); dp=abs(12*np.log2(np.median(q)/rp)); err=werr(want,got)
        score=-6*err+min(mv,13)*.35-d*.35-dp*.35-abs(pace-3.6)*1.2-max(0,max(gaps or [0])/100-.7)*2
        print(f'{os.path.basename(f):16s} wrong {err} pitch moves {mv:4.1f} tone off {d:.1f}dB/{dp:.1f}st pace {pace:.2f} longest gap {max(gaps or [0])/100:.2f} tail {tail:.2f} score {score:.2f}'+('  heard: '+' '.join(got) if err else ''),flush=True)
        if force.get(str(n)) and not f.endswith(f'_{force[str(n)]}.wav'): continue
        if best is None or score>best[0]: best=(score,f,raw,sr,idx)
    s,f,raw,sr,idx=best; r=raw[max(0,int((idx[0]/100-.05)*sr)):int((idx[-1]/100+.14)*sr)].astype('float64'); L=np.abs(r)>np.abs(r).max()*.06; r=r/np.sqrt((r[L]**2).mean())*.09; k=int(.008*sr); r[:k]*=np.linspace(0,1,k); r[-6*k:]*=np.linspace(1,0,6*k); parts+=[r,np.zeros(int(.45*sr))]; print('   use',os.path.basename(f))
z=np.concatenate(parts); sf.write(out,z,sr); print('joined',round(len(z)/sr,1),'s')
