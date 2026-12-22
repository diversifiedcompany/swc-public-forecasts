"""Selected studio shots for SWC. Local map positions come only from a named forecast."""
from pathlib import Path
from hashlib import sha256
from datetime import datetime
from io import BytesIO
import studio_cast
HOSTS=("ava-hart","elena-frost")
SETS={"desk":("anchor-desk.jpg","f9460dd2231d9e62f46ab2b3b2c8ec434c23dee874938d234187a002ed59364a"),
      "wall":("weather-wall.jpg","295a6e572acc01dfdd12c10ff4bccddd1e81e099447e5bce5d8f36d75004caf5")}
HOLIDAY_SETS={'desk': ('holiday-anchor-desk.jpg', '5b4a865681cde3e1a5454e5573633f71255f563a732ec5581ccb2cb61af9adbb'), 'wall': ('holiday-weather-wall.jpg', 'ef8e898246062e4219f7f01e59f6b537f48b4e9c156ff812cbde75f24653de74')}
def camera(host,when):
 if host not in HOSTS:return None
 if isinstance(when,str):when=datetime.fromisoformat(when.replace('Z','+00:00'))
 if when.tzinfo is None:raise ValueError('production clock')
 # Rotate by broadcast hour and production day. All other desks keep their own graphics.
 hour=when.astimezone(studio_cast.CT).hour
 return ('desk','wall')[(HOSTS.index(host)+hour+studio_cast.day(when).toordinal())%2]
def shot(host,when,kind,seasonal=True):
 from PIL import Image
 _,base=studio_cast.shot(host,when,'full',seasonal=seasonal)
 slot=int(base['asset'][-1])
 filename,pin=(HOLIDAY_SETS if base['asset'].startswith('holiday-') else SETS)[kind]
 data=Path(__file__).with_name(filename).read_bytes()
 if sha256(data).hexdigest()!=pin:raise ValueError('studio source identity')
 with Image.open(BytesIO(data)) as src:
  assert src.size==(1254,1254)
  x=627*HOSTS.index(host);y=627*slot
  # Keep both sides clear of adjacent cameras. Even dimensions for H264.
  crop=src.crop((x+3,y+3,x+623,y+623)).convert('RGB')
  buf=BytesIO();crop.save(buf,format='PNG')
 raw=buf.getvalue()
 base.update(framing=kind,studioSource=filename,studioSha256=pin,portraitSha256=sha256(raw).hexdigest())
 return raw,base
def take(cues,limit=10.8):
 # Cut on measured phrase boundaries, before the character art. The narration never changes.
 seconds=cues[0][2]
 for kind,idx,length in cues[1:]:
  if kind!='forecast' or seconds+length>limit:break
  seconds+=length
 return seconds
def layout(kind,seconds):
 if kind=='wall':
  # A full-height keyed presenter stands on the left third. The data and map remain visible.
  return ("[1:v]fps=25,format=rgba,colorkey=0xff00ff:0.245:0.21,scale=774:774,setsar=1[host];"
        f"[0:v][host]overlay=-151:168:repeatlast=0:eof_action=pass:enable='lt(t,{seconds:.6f})',format=yuv420p[v]")
 if kind=='desk':
  return ("[1:v]fps=25,scale=736:736,setsar=1[host];"
        f"[0:v][host]overlay=40:180:repeatlast=0:eof_action=pass:enable='lt(t,{seconds:.6f})',format=yuv420p[v]")
 raise ValueError(kind)
def board(image,kind,name,city,items,map_png,xy,active=None,festive=False):
 """1920x1080 scene, retaining existing program header and source attribution."""
 from PIL import Image,ImageDraw,ImageFont
 im=image.copy()
 assert im.size==(1920,1080) and kind in SETS and len(items)>=1
 d=ImageDraw.Draw(im)
 def label(x,y,value,maxw,n,color='#f4f9ff',bold=True):
  while n>=15:
   font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans'+('-Bold' if bold else '')+'.ttf',n)
   if d.textlength(value,font=font)<=maxw:break
   n-=1
  if n<15:raise ValueError('studio text length')
  d.text((x,y),value,font=font,fill=color,anchor='lm')
 def condition_label(x,top,bottom,value,maxw):
  # Keep all official condition words inside the actual row, including four-row shots.
  for n in range(36,14,-1):
   font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',n)
   lines=[];line=''
   for word in value.split():
    candidate=(line+' '+word).strip()
    if d.textlength(candidate,font=font)<=maxw:line=candidate
    else:
     if line:lines.append(line)
     line=word
   if line:lines.append(line)
   if not lines or any(d.textlength(s,font=font)>maxw for s in lines):continue
   bounds=[d.textbbox((0,0),s,font=font,anchor='lm') for s in lines]
   lo=min(b[1] for b in bounds);hi=max(b[3] for b in bounds)
   stride=hi-lo+4
   height=(len(lines)-1)*stride+hi-lo
   if height>bottom-top:continue
   first=(top+bottom-height)/2-lo
   for i,s in enumerate(lines):d.text((x,first+i*stride),s,font=font,fill='#f4f9ff',anchor='lm')
   return
  raise ValueError('studio condition text length')
 d.rectangle((0,160,1919,958),fill='#0a2239')
 d.rectangle((0,160,1919,164),fill='#218a57' if festive else '#6ad1d8')
 if festive:d.rectangle((0,160,617,164),fill='#ad2639')
 if kind=='wall':
  u,v=xy
  assert 0<=u<=1 and 0<=v<=1
  d.rectangle((0,165,1359,937),fill='#102636')
  wall=Image.open(BytesIO(map_png)).convert('RGB')
  assert wall.size==(1000,656)
  im.paste(wall,(351,214))
  x,y=351+round(1000*u),214+round(656*v)
  d.ellipse((x-14,y-14,x+14,y+14),fill='#ffce68',outline='#091f34',width=4)
  tx=min(max(494,x-124),1098)
  ty=y+23 if y<525 else y-101
  d.rounded_rectangle((tx,ty,tx+244,ty+73),12,fill='#082039',outline='#ffce68',width=2)
  label(tx+13,ty+36,city,217,32)
  d.ellipse((128,909,335,932),fill='#081725')
  label(481,899,name.upper()+'    /    FORECAST MAP',825,26,'#9edfec')
  left=1372
 else:
  d.rectangle((35,175,780,919),fill='#115376')
  left=800
 w=1887-left
 label(left+22,226,'AT THE WEATHER DESK' if kind=='desk' else 'LOCAL OUTLOOK',w-38,26,'#78dce8')
 label(left+22,294,city,w-44,55)
 if kind=='desk':label(1285,296,name,w-522,33,'#a9d7ed')
 assert len(items)<=4
 step=143 if len(items)==4 else 191
 for i,(period,temp,condition) in enumerate(items):
  y=353+i*step
  d.rounded_rectangle((left,y,1887,y+step-14),17,fill='#235c80' if i==active else '#112f4c')
  d.rectangle((left,y,left+6,y+step-15),fill='#67d3db' if i==active else '#34668c')
  label(left+28,y+39,period,w-200,35,'#c5e3f4')
  label(1723,y+39,str(temp)+'°F',154,46,'#ffda89')
  condition_label(left+28,y+66,y+step-19,condition,w-53)
 return im
