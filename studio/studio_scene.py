"""Selected studio shots for SWC. Local map positions come only from a named forecast."""
from pathlib import Path
from hashlib import sha256
from datetime import datetime
from io import BytesIO
import studio_cast
HOSTS=("ava-hart","elena-frost")
SETS={"desk":("anchor-desk.jpg","f9460dd2231d9e62f46ab2b3b2c8ec434c23dee874938d234187a002ed59364a"),
      "wall":("weather-wall.jpg","295a6e572acc01dfdd12c10ff4bccddd1e81e099447e5bce5d8f36d75004caf5")}
def camera(host,when):
 if host not in HOSTS:return None
 if isinstance(when,str):when=datetime.fromisoformat(when.replace('Z','+00:00'))
 if when.tzinfo is None:raise ValueError('production clock')
 # Rotate by broadcast hour and production day. All other desks keep their own graphics.
 hour=when.astimezone(studio_cast.CT).hour
 return ('desk','wall')[(HOSTS.index(host)+hour+studio_cast.day(when).toordinal())%2]
def shot(host,when,kind):
 from PIL import Image
 _,base=studio_cast.shot(host,when,'full')
 slot={'a0':0,'a1':1}[base['asset']]
 filename,pin=SETS[kind]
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
def seated(episode):
 # Episodes are produced at three-hour intervals. Keep both hosts at the same set.
 return (int(episode[9:11])//3+studio_cast.day(episode).toordinal())%2==1
def discussion(host,episode):
 if seated(episode):return shot(host,episode,'desk')
 return studio_cast.shot(host,episode,'half')
