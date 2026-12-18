import json, re, hashlib, os, sys, subprocess as sp
from pathlib import Path
from datetime import datetime
def validate(e):
 assert re.fullmatch(r'20\d{6}-(07|10|13|16|19|22)',e['id'])
 datetime.strptime(e['id'],'%Y%m%d-%H')
 assert 4<=len(e['topic'])<=44 and len(e['source'])<=52
 assert 1<=len(e['urls'])<=6 and all(u.startswith('https://') for u in e['urls'])
 assert len(e['cards'])==3 and all(len(a)<=26 and len(b)<=48 for a,b in e['cards'])
 assert 14<=len(e['lines'])<=34 and len(e['lines'])%2==0
 assert all(2<=len(s)<=260 and '\n' not in s for s in e['lines'])
 assert 320<=len(' '.join(e['lines']).split())<=475
def speak(e):
 import numpy as np, soundfile as sf, torch, cv2
 from kokoro_onnx import Kokoro
 from ampixa_talkinghead import Avatar
 torch.set_num_threads(2);torch.set_num_interop_threads(1)
 root=Path(os.environ['MODELS'])
 engine=Kokoro(str(root/'kokoro-v1.0.onnx'),str(root/'voices-v1.0.bin'))
 from captions import voice_turn
 waves=[];cues=[]
 for i,line in enumerate(e['lines']):
  def synth(phrase):
   return engine.create(phrase,voice=['af_heart','af_sarah'][i%2],speed=1.0,lang='en-us')
  wave,timing=voice_turn(line,synth)
  waves.append(wave);cues.append(timing)
 Path('captions.json').write_text(json.dumps(cues))
 lengths=[len(w)//960 for w in waves]
 print('Voice seconds',sum(lengths)/25,flush=True)
 assert 100<=sum(lengths)/25<=207
 Path('lens').write_text(json.dumps(lengths))
 sf.write('dialog.wav',np.concatenate(waves),24000)
 del engine
 for i in range(2):
  sf.write(f'host{i}.wav',np.concatenate(waves[i::2]+[np.zeros(6*24000,dtype=np.float32)]),24000)
 # Keep a bounded window for the pilot model, leaving time for the newsroom renderer.
 motion='SadTalker'
 result=sp.run(['timeout','-k','20s','32m','bash','sad.sh','0','1'])
 if result.returncode:
  print('SadTalker unavailable, using SWC forecast renderer',result.returncode,flush=True)
  motion='Ampixa'
  for i,name in enumerate(('ava-hart','elena-frost')):
   Path(f'raw{i}.mp4').unlink(missing_ok=True)
   print('Animating',name,flush=True)
   av=Avatar(name+'-selected.png',renderer='realtime',network_backend='onnx')
   av.speak(f'host{i}.wav',f'raw{i}.mp4',emotion='neutral',head_motion=.75,gestures='auto',seed=22+i)
   del av
 Path('motion.txt').write_text(motion)
 print('Motion renderer',motion,flush=True)
 for i in range(2):
  print('Verifying host',i,flush=True)
  cap=cv2.VideoCapture(f'raw{i}.mp4');prev=None;changed=n=0
  while True:
   ok,b=cap.read()
   if not ok:break
   thumb=cv2.resize(b,(72,72)).astype(float)
   if prev is not None and np.mean(np.abs(thumb-prev))>.06:changed+=1
   n+=1;prev=thumb
  cap.release()
  assert changed>n//8 and n>500
  sp.run(['ffmpeg','-loglevel','error','-i',f'raw{i}.mp4','-vf','fps=25,scale=418:640:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=418:640:(ow-iw)/2:(oh-ih)/2:color=0x091733,setsar=1','-an','-preset','veryfast',f'{i}.mp4'],check=True)
  frames=int(sp.check_output(['ffprobe','-v','error','-select_streams','v','-show_entries','stream=nb_frames','-of','csv=p=0',f'{i}.mp4']))
  end=sum(lengths[i::2])
  assert abs(frames-end-150)<=12
  # Neutral reactions generated with this episode's same outfit and model.
  sp.run(['ffmpeg','-loglevel','error','-y','-i',f'{i}.mp4','-vf',f'trim=start_frame={end+15}:end_frame={end+130},setpts=PTS-STARTPTS','-an','-preset','veryfast',f'listen{i}.mp4'],check=True)
def encode(e):
 n=sum(json.loads(Path('lens').read_text()))
 rate=min(1.14,max(.90,n/4300))
 total=round(n/rate)+185
 duration=total/25
 print('Runtime',duration,flush=True)
 assert 115<=duration<=200
 os.environ.update(TOTAL=str(total))
 mix=f'[1:a]atempo={rate},highpass=f=75,loudnorm=I=-17:TP=-2:LRA=9,adelay=3400:all=1[sp];[2:a]asplit[a][b];[a]atrim=0:5,afade=t=out:st=2:d=3,volume=-6dB[intro];[b]atrim=10:15,asetpts=PTS-STARTPTS,afade=t=in:st=0:d=1.5,afade=t=out:st=4:d=1,adelay={int((duration-5)*1000)}:all=1,volume=-7dB[outro];[sp][intro][outro]amix=inputs=3:normalize=0,alimiter=limit=.92:level=0[s]'
 with sp.Popen([sys.executable,'show.py'],stdout=sp.PIPE) as gen:
  sp.run(['ffmpeg','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s','1920x1080','-framerate','25','-i','-','-i','dialog.wav','-i','theme.m4a','-filter_complex',mix,'-map','0:v','-map','[s]','-c:v','libx264','-preset','veryfast','-threads','3','-crf','22','-pix_fmt','yuv420p','-c:a','aac','-ar','48000','-ac','2','-b:a','128k','-movflags','+faststart','episode.mp4'],stdin=gen.stdout,check=True)
  assert gen.wait()==0
 f=Path('episode.mp4');assert 500000<f.stat().st_size<45000000
 sp.run(['ffmpeg','-nostdin','-v','error','-xerror','-i',f,'-f','null','-'],check=True)
 streams=json.loads(sp.check_output(['ffprobe','-v','error','-show_streams','-of','json',f]))['streams']
 assert len(streams)==2 and all(abs(float(s['duration'])-duration)<.16 for s in streams)
 assert (streams[0]['width'],streams[0]['height'])==(1920,1080)
 assert int(streams[0]['nb_frames'])==total
 Path('receipt.json').write_text(json.dumps(dict(id=e['id'],wardrobe=outfits,motion=Path('motion.txt').read_text(),title=e['topic'],urls=e['urls'],duration=duration,sha256=hashlib.sha256(f.read_bytes()).hexdigest(),bytes=f.stat().st_size)))
if __name__=='__main__':
 e=json.loads(Path('episode.json').read_text());validate(e)
 import studio_cast
 outfits=[]
 for name in ('ava-hart','elena-frost'):
  import studio_scene
  data,rec=studio_scene.discussion(name,e['id'])
  Path(name+'-selected.png').write_bytes(data)
  outfits.append(rec)
 print('SWC wardrobe',json.dumps(outfits),flush=True)
 speak(e)
 encode(e)
