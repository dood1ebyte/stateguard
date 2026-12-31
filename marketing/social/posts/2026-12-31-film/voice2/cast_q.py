import torch,soundfile as sf,time,sys
from qwen_tts import Qwen3TTSModel
torch.set_num_threads(4)
TEXT="This shop's AI just paid a customer twice. The first refund actually worked, but the reply got lost. So the AI just... tried again."
TAIL=" Relaxed, conversational and unhurried, like telling a friend a true story over coffee, with natural pauses and small changes of pace. Close to the microphone. Not an announcer, not an advert, not reading aloud."
V={
'w_us':"A woman in her early thirties, warm and slightly low natural voice, general American accent, a little amused."+TAIL,
'w_uk':"A woman in her late twenties, soft and clear natural voice, light modern British accent, quietly surprised."+TAIL,
'w_in':"An Indian woman in her late twenties, warm natural voice, light urban Indian English accent, educated and friendly."+TAIL,
'm_us':"A man in his early thirties, warm natural voice with a little texture, general American accent, dry and friendly."+TAIL,
'm_uk':"A man in his thirties, calm natural voice, light modern British accent, dry and friendly."+TAIL,
'm_in':"An Indian man in his early thirties, warm natural voice, light urban Indian English accent, educated and friendly."+TAIL}
m=Qwen3TTSModel.from_pretrained('m/design',device_map='cpu',dtype=torch.bfloat16)
for s in (1,2):
  for k,d in V.items():
    t=time.time(); torch.manual_seed(s); w,sr=m.generate_voice_design(text=TEXT,language='English',instruct=d); sf.write(f'cast/qd_{k}_{s}.wav',w[0],sr); print(k,s,round(len(w[0])/sr,1),round(time.time()-t),flush=True)
del m
m=Qwen3TTSModel.from_pretrained('m/custom',device_map='cpu',dtype=torch.bfloat16); print(m.get_supported_speakers() if hasattr(m,'get_supported_speakers') else '')
for sp in ('Ryan','Aiden'):
  for s in (1,2):
    torch.manual_seed(s); w,sr=m.generate_custom_voice(text=TEXT,language='English',speaker=sp,instruct="Telling a friend a true story."+TAIL); sf.write(f'cast/qc_{sp}_{s}.wav',w[0],sr); print(sp,s,round(len(w[0])/sr,1),flush=True)
