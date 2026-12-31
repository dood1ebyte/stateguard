# record all passages in one locked voice, several at once: take_b.py <reference> <tag> <seeds> [passages]
import torch,soundfile as sf,time,sys,os
torch.set_num_threads(int(os.environ.get('NT','4')))
from qwen_tts import Qwen3TTSModel
P={}; exec('P='+open('take_v.py').read().split('\nP=')[1].split('\nref,')[0])
REFT=open('cast.txt').read().strip().replace('the AI just tried','the AI just... tried')
ref,tag,seeds=sys.argv[1:4]; which=[int(a) for a in sys.argv[4].split(',')] if len(sys.argv)>4 else list(P)
m=Qwen3TTSModel.from_pretrained('m/base',device_map='cpu',dtype=torch.bfloat16); pr=m.create_voice_clone_prompt(ref_audio=ref,ref_text=REFT)
for s in seeds.split(','):
    t=time.time(); torch.manual_seed(int(s)); ws,sr=m.generate_voice_clone(text=[P[n] for n in which],language=['English']*len(which),voice_clone_prompt=pr*len(which) if len(pr)==1 else pr,max_new_tokens=260)
    for n,w in zip(which,ws): sf.write(f'take/{tag}_{n}_{s}.wav',w,sr)
    print(tag,s,[round(len(w)/sr,1) for w in ws],round(time.time()-t),flush=True)
