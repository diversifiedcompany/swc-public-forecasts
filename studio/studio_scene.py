"""Use the verified seated camera for SWC original discussion turns."""
from pathlib import Path
from hashlib import sha256
from io import BytesIO
import studio_cast
HOSTS=("ava-hart","elena-frost")
SETS={"desk":("anchor-desk.jpg","f9460dd2231d9e62f46ab2b3b2c8ec434c23dee874938d234187a002ed59364a")}
def shot(host,when,kind):
 from PIL import Image
 _,base=studio_cast.shot(host,when,'close')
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
