import json, hashlib, pathlib, subprocess as sp, os, re, textwrap
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps
import sys, io, functools
from datetime import datetime
ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=ROOT/'series-output'
OUT.mkdir(exist_ok=True)
DATA=json.loads((ROOT/'series/episodes.json').read_text())
NAMES={'weather-university':'Weather University','weather-history':'Weather History','villain-files':'Villain Files','weather-drama':'Weather Drama of the Hour','meteorologist-discussions':'Meteorologist Discussions'}
COLORS={'weather-university':'#5ddcda','weather-history':'#f2ce8b','villain-files':'#c8a8f9','weather-drama':'#ffdb74','meteorologist-discussions':'#8fbfff'}
def check(ok,msg):
 if not ok:raise RuntimeError(msg)
def cmd(*args):sp.run(args,check=True,stdin=sp.DEVNULL)
def probe(path):return json.loads(sp.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(path)]))
def font(n,bold=False):return ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans'+('-Bold' if bold else '')+'.ttf',round(n*1.5))
def fit(draw,text,maxw,size,bold=False):
 while size>=16:
  f=font(size,bold)
  if draw.textlength(text,font=f)<=maxw*1.5:return f
  size-=1
 raise ValueError('Text overflow')
def lines(draw,text,w,size,bold=False):
 f=font(size,bold); out=[]; line=''
 for word in text.split():
  p=(line+' '+word).strip()
  if draw.textlength(p,font=f)>w*1.5 and line:out.append(line);line=word
  else:line=p
 out.append(line)
 return f,out
sys.path.insert(0,str(ROOT/'studio'))
import wardrobe
import studio_cast
@functools.lru_cache(maxsize=6)
def portrait(voice,production,framing="half"):
 host={'ava':'ava-hart','elena':'elena-frost'}[voice]
 return studio_cast.shot(host,production,framing)

def preflight(data,index,day):
 keys=dict(zip(NAMES,['university','history','villain','drama','discussion']))
 check(index['format']=='SWC original series playout v1','inventory')
 existing=set(sp.check_output(['git','ls-tree','-r','--name-only','HEAD','series-output'],cwd=ROOT,text=True).splitlines())
 prior=[r for b in index['batches'] for r in b['episodes']]
 check(len(data)==len(keys) and {e['key'] for e in data}==set(keys),'series coverage')
 titles={r['title'].strip().casefold() for r in prior}
 for e in data:
  ident=day.strftime('%Y%m%d')+'-'+keys[e['key']]+'-01'
  check(e['id']==ident and not any(x['id']==ident or (x['series']==e['key'] and x['id'][:8]==ident[:8]) for x in prior),'duplicate or invalid production day')
  title=e['title'].strip().casefold()
  check(title and title not in titles,'duplicate title')
  titles.add(title)
  check(4<=len(e['segments'])<=6 and e['source'] and e['urls'] and all(u.startswith('https://') for u in e['urls']),'metadata')
  for who,heading,detail,speech in e['segments']:
   check(who in ('ava','elena') and 15<=len(speech.split())<=65,'speaker or length')
  check('series-output/'+ident+'.mp4' not in existing,'already rendered')

def frame(e,seg,i):
 voice,title,detail,spoken=seg
 im=Image.new('RGB',(1920,1080),'#0b1628');d=ImageDraw.Draw(im);a=COLORS[e['key']]
 for y in range(1080):
  d.line((0,y,1920,y),fill=(10+y//105,23+y//63,43+int(y/37.5)))
 d.rectangle((0,0,1920,158),fill='#101e33')
 logo=Image.open(ROOT/'studio/mark.png').convert('RGBA')
 logo.thumbnail((124,124),Image.Resampling.LANCZOS);im.paste(logo,(50,16),logo)
 d.text((212,36),'STEVENS WEATHER CENTER',font=font(20,True),fill='#e7eef9')
 d.text((212,78),NAMES[e['key']].upper(),font=fit(d,NAMES[e['key']].upper(),1050,29,True),fill=a)
 d.rectangle((0,158,1920,165),fill=a)
 img=Image.open(io.BytesIO(portrait(voice,e['id'][:8],'full' if i%4 in (0,1) else 'half')[0])).convert('RGB')
 pic=ImageOps.pad(img,(472,572),method=Image.Resampling.LANCZOS,color="#091733")
 im.paste(pic,(64,226))
 d.rectangle((64,798,537,868),fill='#11243b')
 d.text((87,814),'Ava Hart' if voice=='ava' else 'Elena Frost',font=font(23,True),fill='white')
 d.rounded_rectangle((585,225,1852,870),radius=36,fill='#142941',outline='#35506b',width=3)
 d.text((633,266),f'{wardrobe.day(e["id"]):%b %d, %Y}  /  {i+1:02d} OF {len(e["segments"]):02d}',font=font(19,True),fill=a)
 f,ls=lines(d,title,770,47,True);check(len(ls)<=3,'title overflow')
 y=362
 for line in ls:d.text((633,y),line,font=f,fill='white');y+=87
 y+=45
 f,ls=lines(d,detail,770,32);check(len(ls)<=3,'detail overflow')
 for line in ls:d.text((633,y),line,font=f,fill='#d0deed');y+=68
 d.text((64,924),e['source'],font=fit(d,e['source'],1190,21),fill='#c3d2e1')
 d.text((64,994),'STEVENSWEATHERCENTER.COM  /  NEW FORECASTS EVERY HOUR',font=font(19,True),fill=a)
 return im
def main():
 check(len(DATA)==5 and set(e['key'] for e in DATA)==set(NAMES),'series coverage')
 inventory=json.loads(sp.check_output(['git','show','HEAD:series-output/playout.json']))
 preflight(DATA,inventory,datetime.now(wardrobe.CT).date())
 index=int(os.environ['SERIES_INDEX'])
 check(0<=index<len(DATA),"series index")
 import torch
 from ampixa_talkinghead import Avatar,renderers
 check(torch.version.cuda is None and renderers.torch_device()=='cpu','CPU only')
 torch.set_num_threads(2);torch.set_num_interop_threads(1)
 from kokoro_onnx import Kokoro
 import soundfile as sf
 engine=Kokoro(str(pathlib.Path(os.environ['MODELS'])/'kokoro-v1.0.onnx'),str(pathlib.Path(os.environ['MODELS'])/'voices-v1.0.bin'))
 rows=[]
 for e in DATA[index:index+1]:
  check(4<=len(e['segments'])<=6 and all(u.startswith('https://') for u in e['urls']),'script metadata')
  temp=OUT/(e['id']+'-work');temp.mkdir()
  pieces=[];shots=[]
  for i,seg in enumerate(e['segments']):
   voice,_,_,speech=seg
   check(15<=len(speech.split())<=65,'segment word count')
   wave,sr=engine.create(speech,voice={'ava':'af_heart','elena':'af_sarah'}[voice],speed=1.0,lang='en-us')
   check(sr==24000 and np.isfinite(wave).all() and max(abs(wave))>.02,'speech')
   wave=np.pad(wave,(2400,6000))
   sec=len(wave)/sr
   check(4<sec<40,'narration duration')
   png=temp/f'{i}.png';wav=temp/f'{i}.wav';mp4=temp/f'{i}.mp4'
   frame(e,seg,i).save(png);sf.write(wav,wave,sr)
   host={'ava':'ava-hart','elena':'elena-frost'}[voice]
   src=temp/'turn.png'; raw=temp/'speaking.mp4'
   # Host-specific turns. Keep science graphics and dates legible throughout.
   framing='desk' if e['key']=='meteorologist-discussions' else 'full' if i%4 in (0,1) else 'half'
   look=studio_cast.animate(host,e['id'],framing,src,raw,
       lambda: Avatar(str(src),renderer='realtime',network_backend='onnx').speak(
            str(wav),str(raw),emotion='neutral',head_motion=.72,gestures='auto',seed=int(hashlib.sha256((host+'|'+e['id']+'|'+str(i)).encode()).hexdigest()[:8],16)&0x7fffffff))
   check(abs(float(probe(raw)['format']['duration'])-sec)<.26,'neural speech timing')
   shots.append(look)
   # The very same waveform drives voice and face. Never reuse a speaking loop.
   window='[2:v]fps=25,scale=472:572:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=472:572:(ow-iw)/2:(oh-ih)/2:color=0x091733,setsar=1[face];[0:v][face]overlay=64:226:repeatlast=1,format=yuv420p[scene]'
   cmd('ffmpeg','-nostdin','-v','error','-y','-loop','1','-framerate','25','-i',str(png),'-i',str(wav),'-i',str(raw),'-filter_complex_threads','1','-filter_complex',window,'-map','[scene]','-map','1:a:0','-af','highpass=f=75,loudnorm=I=-17:TP=-2:LRA=9','-c:v','libx264','-threads','2','-preset','veryfast','-crf','19','-pix_fmt','yuv420p','-c:a','aac','-ar','48000','-ac','2','-b:a','128k','-t',f'{sec:.3f}',str(mp4))
   pieces.append(mp4)
  concat=temp/'concat.txt';concat.write_text(''.join("file '"+p.name+"'\n" for p in pieces))
  dest=OUT/(e['id']+'.mp4')
  cmd('ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',str(concat),'-c','copy','-movflags','+faststart',str(dest))
  cmd('ffmpeg','-v','error','-xerror','-i',str(dest),'-f','null','-')
  data=probe(dest);streams=data['streams'];duration=float(data['format']['duration'])
  check(len(streams)==2 and any(s['codec_type']=='video' and s['codec_name']=='h264' and s['width']==1920 and s['height']==1080 for s in streams) and any(s['codec_type']=='audio' and s['codec_name']=='aac' for s in streams),'format')
  check(35<duration<180 and 100000<dest.stat().st_size<15000000,'length or size')
  rows.append(dict(id=e['id'],wardrobe=shots,series=e['key'],title=e['title'],urls=e['urls'],source=e['source'],duration=duration,bytes=dest.stat().st_size,sha256=hashlib.sha256(dest.read_bytes()).hexdigest(),format='H264/AAC 1920x1080',motion='speech-driven neural face and head per turn',synthetic=True))
  import shutil;shutil.rmtree(temp)
  print('VERIFIED_MEDIA',json.dumps(rows[-1]),flush=True)
 (OUT/f'receipt-{index}.json').write_text(json.dumps({'format':'SWC original series admission v1' ,'source_commit':os.environ['GITHUB_SHA'],'scripts_sha256':hashlib.sha256((ROOT/'series/episodes.json').read_bytes()).hexdigest(),'episodes':rows},indent=2)+'\n')
if __name__=='__main__':main()
