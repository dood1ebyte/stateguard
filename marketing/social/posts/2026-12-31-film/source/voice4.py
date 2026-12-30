import numpy as np, soundfile as sf, json
from scipy.signal import resample_poly
from kokoro_onnx import Kokoro
from faster_whisper import WhisperModel
k=Kokoro('kok/kokoro-v1.0.onnx','kok/voices-v1.0.bin'); w=WhisperModel('base.en',device='cpu',compute_type='int8',cpu_threads=4)
L=[("hook","This shop's AI just paid a customer twice."),
("worked","The first refund worked."),("lost","But the reply got lost."),("again","So the AI tried again."),
("said","Then it said:"),("guard","StateGuard sits in between."),
("stop","It stops the repeat,"),("check","and tells the AI to check first."),("once","Paid once."),
("notjust","And it's not just refunds."),("kinds","Emails. Bookings. Support tickets. Your own tools."),
("fix","It also fixes small mistakes the AI makes,"),("crash","brings crashed tools back,"),("change","and tells you when a tool changes."),
("tests","In 290 tests, AI agents did the job twice, 212 times."),("zero","With StateGuard? Zero."),
("free","It's free, and open source."),("ask","Just ask your AI to add it.")]
out={}
for n,s in L:
    a,sr=k.create(s,voice='af_heart',speed=1.05,lang='en-us'); nz=np.where(np.abs(a)>.012)[0]; a=a[max(0,nz[0]-240):nz[-1]+960]
    sf.write(f'vo3/{n}.wav',a,sr); seg,_=w.transcribe(resample_poly(a,2,3).astype('float32'),word_timestamps=True,language='en')
    W=[(round(float(x.start),2),round(float(x.end),2),x.word.strip()) for g in seg for x in g.words]; out[n]={'d':round(len(a)/sr,2),'w':W}
    print(n,out[n]['d'],' '.join(f'{x[2]}@{x[0]}' for x in W))
a,sr=sf.read('vo/lie2-am_michael-1.0.wav'); nz=np.where(np.abs(a)>.01)[0]; print('quote',round((nz[-1]-nz[0])/sr,2))
json.dump(out,open('vo3/t.json','w')); print('total',round(sum(v['d'] for v in out.values()),2))
