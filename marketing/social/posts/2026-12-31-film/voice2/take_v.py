# record the script passage by passage in one fixed voice: take_v.py <reference> <tag> <seeds> [passages] 
import torch,soundfile as sf,time,sys,os
torch.set_num_threads(int(os.environ.get('NT','4')))
if not hasattr(torch.jit,"script"): torch.jit.script=lambda f,*a,**k:f
from voxcpm import VoxCPM
REFT=open('cast.txt').read().strip().replace('the AI just tried','the AI just... tried')
P={1:"This shop's AI just paid a customer twice.",
2:"The first refund worked, but the reply got lost. So the AI just tried again. And then it said: Only one refund was issued.",
3:"StateGuard sits in between. It stops the repeat, and tells the AI to check first. Paid once.",
4:"And it's not just refunds. Emails, bookings, support tickets, even your own tools.",
5:"It also fixes small mistakes, restarts crashed tools, and tells you when a tool changes.",
6:"In two hundred and ninety tests, AI agents did the job twice, two hundred and twelve times. With StateGuard? Zero.",
7:"It's free, it's open source, and you can just ask your AI to add it."}
ref,tag,seeds=sys.argv[1:4]; which=[int(a) for a in sys.argv[4].split(',')] if len(sys.argv)>4 else list(P)
m=VoxCPM.from_pretrained('m/vox',load_denoiser=False,optimize=False); sr=m.tts_model.sample_rate
for s in seeds.split(','):
  for n in which:
    f=f'take/{tag}_{n}_{s}.wav'
    if os.path.exists(f): continue
    t=time.time(); torch.manual_seed(int(s)*100+n); w=m.generate(text=P[n],prompt_wav_path=ref,prompt_text=REFT,reference_wav_path=ref,cfg_value=2.0,inference_timesteps=10)
    sf.write(f,w,sr); print(tag,n,s,round(len(w)/sr,1),round(time.time()-t),flush=True)
