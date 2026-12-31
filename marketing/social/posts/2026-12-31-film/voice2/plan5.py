# place one long reading on the film: python plan5.py full.wav out_dir  -> narration.wav, clock.json (film clock for every moment), words.txt
import numpy as np,soundfile as sf,json,sys,re,os
from scipy.signal import resample_poly
from scipy.interpolate import PchipInterpolator
from faster_whisper import WhisperModel
src,out=sys.argv[1:3]; TEMPO=float(sys.argv[3]) if len(sys.argv)>3 else 1.0; os.makedirs(out,exist_ok=True)
y,sr=sf.read(src); y=y.mean(1) if y.ndim>1 else y
SR=48000; g=np.gcd(sr,SR); y=resample_poly(y,SR//g,sr//g)
w=WhisperModel('small.en',local_files_only=True,device='cpu',compute_type='int8',cpu_threads=4)
a=resample_poly(y,1,3).astype('float32'); a=a/np.abs(a).max()*.8
seg,_=w.transcribe(a,word_timestamps=True,language='en',initial_prompt='StateGuard'); W=[[float(x.start),float(x.end),x.word.strip()] for s in seg for x in s.words]
print(' '.join(f'{b[2]}@{b[0]:.2f}' for b in W)); json.dump(W,open(f'{out}/words.json','w'))
if 'place' not in sys.argv: sys.exit()
key=[re.sub(r'[^a-z0-9]','',b[2].lower()) for b in W]
def at(words,after=0):
    ks=words.split()
    for i in range(after,len(key)-len(ks)+1):
        if all(key[i+j].startswith(k) for j,k in enumerate(ks)): return i
    raise SystemExit(f'not found: {words} after {after}: {key[after:after+14]}')
e=np.sqrt(np.convolve(y**2,np.ones(480)/480,'same')); TH=np.percentile(e,97)*.03
def gapat(i):   # the longest real silence around the start of word i: (sound ends, sound starts)
    if i==0: k=int(np.argmax(e>TH)); return 0,k
    if i==len(W): k=len(e)-int(np.argmax(e[::-1]>TH)); return k,len(e)
    lo=int((W[i-1][0]+.05)*SR); hi=int((W[i][1]+.25)*SR); q=e[lo:hi]<TH; d=np.diff(np.r_[0,q.astype(int),0]); A=np.nonzero(d==1)[0]; B=np.nonzero(d==-1)[0]; k=int(np.argmax(B-A)); return lo+int(A[k]),lo+int(B[k])
def edges(i0,i1):
    k=gapat(i0)[1]; z=gapat(i1+1)[0]
    return max(0,k-int(.03*SR)),min(len(y),z+int(.09*SR))
CAP=float(sys.argv[sys.argv.index('--cap')+1]) if '--cap' in sys.argv else .3
def tighten(s0,s1):   # shorten long silences inside a passage; returns the sound and a map of old to new time
    q=e[s0:s1]<TH; cut=np.zeros(s1-s0,bool); d=np.diff(np.r_[0,q.astype(int),0]); 
    for a0,b0 in zip(np.nonzero(d==1)[0],np.nonzero(d==-1)[0]):
        L=(b0-a0)/SR
        if L>CAP and a0>0 and b0<s1-s0: n=int((L-CAP-.25*(L-CAP))*SR); m=(a0+b0)//2; cut[m-n//2:m-n//2+n]=True
    keep=~cut; p=y[s0:s1][keep].copy(); new=np.cumsum(keep)/SR
    for j in np.nonzero(np.diff(cut.astype(int))==-1)[0]:
        k=int(keep[:j+1].sum()); f=240; p[max(0,k-f):k]*=np.linspace(1,0,min(f,k)); p[k:k+f]*=np.linspace(0,1,len(p[k:k+f]))
    return p,new
P=[]; c=0
for name,first in (('hook','this'),('worked','the first'),('said','and then'),('guard','state'),('once','paid'),('just','and its not'),('kinds','emails'),('fix','it also'),('tests','in 290'),('free','its free')):
    i=at(first,c); P.append([name,i]); c=i+1
P=[(n,i,(P[j+1][1]-1 if j+1<len(P) else len(W)-1)) for j,(n,i) in enumerate(P)]
GAP=json.load(open(sys.argv[sys.argv.index('--gaps')+1])) if '--gaps' in sys.argv else {}
gap=dict(hook=.25,worked=.42,said=1.45,guard=0,once=.5,just=.85,kinds=.28,fix=.6,tests=.5,free=.75); gap.update(GAP)
nar=np.zeros(int(70*SR)); real={}; t=0; info=[]
for n,i,j in P:
    s,z=edges(i,j); p,new=tighten(s,z); f=int(.012*SR); p[:f]*=np.linspace(0,1,f); p[-3*f:]*=np.linspace(1,0,3*f)
    t+=gap[n]
    if n=='guard': t=quote+1.62+.72
    k=int(t*SR); nar[k:k+len(p)]+=p; info.append((n,round(t,2),round(t+len(p)/SR,2)))
    for m in range(i,j+1): real[m]=tuple(t+float(new[int(np.clip(v*SR-s,0,len(new)-1))]) for v in W[m][:2])
    t+=len(p)/SR
    if n=='said': quote=t+.22
end=t+1.35
S=lambda ws,after='hook':real[at(ws,dict((n,i) for n,i,_ in P)[after])][0]; Z=lambda ws,after='hook':real[at(ws,dict((n,i) for n,i,_ in P)[after])][1]
A=[(0,0),(S('the first')-.12,3.0),(S('worked','worked'),4.0),(S('lost','worked'),5.42),(S('tried','worked')-.05,6.4),(Z('again','worked')-.08,7.0),(Z('again','worked')+.55,8.0),(S('and then','said')-.06,9.02),(quote,9.92),(quote+1.83,11.75),(S('state','guard')-.36,12.0),(S('state','guard')+.05,12.45),(S('it stops','guard')-.05,14.3),(S('repeat','guard')+.04,15.0),(S('check','guard')-.08,16.55),(Z('first','guard')-.05,17.05),(S('paid','once')-.02,18.02),(S('and its','just')-.08,19.5),(S('refunds','just'),20.0),(S('emails','kinds')+.02,21.15),(S('bookings','kinds')+.02,21.67),(S('support','kinds')+.02,22.45),(S('own tools','kinds')+.02,23.5),(S('it also','fix')-.1,24.27),(S('mistakes','fix')+.05,25.65),(S('restarts','fix')-.02,27.05),(S('tools','fix')+.1,27.85),(S('tells','fix')-.02,28.65),(S('changes','fix'),29.45),(S('in 290','tests')-.05,30.52),(S('tests','tests')+.1,31.3),(S('twice','tests')-.02,33.62),(Z('times','tests')+.1,35.75),(S('with','tests')-.02,36.1),(S('with','tests')+.42,36.5),(S('zero','tests')-.02,36.6),(S('its free','free')-.12,37.9),(S('just ask','free')+.05,39.68),(end,41.5)]
R=[r for r,_ in A];K=[k for _,k in A]
for (r0,k0),(r1,k1) in zip(A,A[1:]):
    v=(k1-k0)/(r1-r0) if r1>r0 else 99
    if not .5<v<1.8: print(f'  speed {v:.2f} between film {k0} and {k1} (real {r0:.2f} to {r1:.2f})')
assert all(b>a for a,b in zip(R,R[1:])),'cues out of order'
fps=30; end=np.ceil(end*fps)/fps; step=1/240; tb=np.arange(0,end+step,step); tab=np.clip(PchipInterpolator(R,K)(np.minimum(tb,R[-1])),0,41.5)
json.dump(dict(end=float(end),step=step,table=[round(float(v),5) for v in tab],quote=quote,passages=info),open(f'{out}/clock.json','w'))
for n,a0,b0 in info:
    v=nar[int(a0*SR):int(b0*SR)]; r=[20*np.log10(np.sqrt((x**2).mean())+1e-9) for x in (v[:960],v[-1920:])]
    if max(r)>-45: print('  !! cut into sound at',n,a0,b0,r)
sf.write(f'{out}/narration.wav',nar[:int(end*SR)],SR); print('length',round(end,2),'frames',round(end*fps)); print(info)
