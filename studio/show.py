from captions import current
import numpy as np, subprocess as sp, json, math, functools,sys
from PIL import Image,ImageDraw,ImageFont
lens=json.load(open('lens'));episode=json.load(open('episode.json'));lines=episode['lines'];import os;total=int(os.environ['TOTAL'])
cues=json.load(open("captions.json"))
assert len(cues)==len(lines)==len(lens)
starts=np.cumsum([0]+lens)
W,H=1920,1080
def hd(*coords):return tuple(round(1.5*v) for v in coords)
mint='#5ef3de';white='#f6fbff';gold='#ffbe68';blue='#90bce9';navy='#071733'
@functools.lru_cache(None)
def font(n,b):
 return ImageFont.truetype('/usr/share/fonts/truetype/dejavu/'+['DejaVuSans','DejaVuSans-Bold','DejaVuSans-Bold'][b]+'.ttf',int(1.5*n*(.82 if b==2 else .91)))
def txt(x,y,s,n,c=white,b=1,a='lm'):
 width={118:345,630:350,76:850,615:590,616:590,640:1190}.get(x,1090)
 while font(n,b).getlength(s)>width*1.5:n-=1
 d.text(hd(x,y),s,font=font(n,b),fill=c,anchor=a)
def box(x,y,w,h,c):
 d.rectangle(hd(x,y,x+w-1,y+h-1),fill=c)
def snow(x,y,r,c,phase=0):
 for k in range(6):
  a=k*math.pi/3+phase;u=math.cos(a)*r;v=math.sin(a)*r
  d.line(hd(x,y,x+u,y+v),c,max(1,int(r*.07)))
  for j in (-1,1):d.line(hd(x+u*.52,y+v*.52,x+u*.78-v*.23*j,y+v*.78+u*.23*j),c,max(1,int(r*.06)))
y,x=np.mgrid[:H,:W];g=np.exp(-((x-1050)/975)**2-((y-420)/510)**2)
bg=Image.fromarray(np.uint8(np.stack([5+10*g,16+42*g,39+73*g],axis=2)))
d=ImageDraw.Draw(bg)
for k in range(8):d.arc(hd(470-39*k,130-k*35,1420+39*k,970+k*35),160,350,fill='#18436a',width=1)
mark=Image.open('mark.png').convert('RGB').resize((96,96))
pics=[Image.open(n+'-selected.png') for n in ('ava-hart','elena-frost')]
import studio_cast,io,studio_scene
seated=studio_scene.seated(episode["id"])
wide=[Image.open(io.BytesIO(studio_cast.shot(n,episode['id'],'full')[0])).resize(hd(175,525),Image.Resampling.LANCZOS) for n in ('ava-hart','elena-frost')]
names=['Ava Hart','Elena Frost']
def graphic(i,t):
 k=min(2,max(0,int((i-3)*3/(len(lines)-6))))
 title,sub=episode['cards'][k]
 txt(615,163,'WEATHER EXPLAINED    /    0'+str(k+1),21,mint)
 txt(615,231,title,54,white,2)
 txt(616,294,sub,27,blue,0)
 for j,(a,b) in enumerate(episode['cards']):
  y=367+57*j
  box(616,y-18,5,36,mint if j==k else '#426386')
  txt(648,y,'0'+str(j+1),22,gold if j==k else blue)
  txt(705,y,a,24,white if j==k else blue)
def render(f,i,pic,offset):
 global im,d
 t=f/25;im=bg.copy();d=ImageDraw.Draw(im)
 for j in range(48):
  x=(j*397+int(14*math.sin(t+j)))%1280;y=int((j*71+t*(12+j%16))%710)
  d.ellipse(hd(x,y,x+2,y+2),'#719abe')
 box(0,0,1280,86,navy);im.paste(mark,hd(39,11))
 txt(118,43,'STEVENS WEATHER CENTER',26,white,2);txt(630,43,'WEATHER  /  UNFILTERED',24,mint,2,'mm')
 if i<0:
  for n,photo in enumerate(wide):im.paste(photo,hd(884+177*n,115))
  txt(73,180,'AVA HART    +    ELENA FROST',28,mint)
  txt(70,278,'WEATHER',108,white,2);txt(70,392,'UNFILTERED',122,white,2)
  txt(76,507,episode['topic'],42,gold)
  txt(76,633,'STEVENSWEATHERCENTER.COM' if f<90 else episode['source'],23,blue)
  return im
 dual=i<4 or i>=len(lines)-4 or i%5 in (1,2)
 for a in ([0,1] if dual else [i%2]):
  x=68+629*a if dual else 57;w=511;h=431
  source=pic if a==i%2 else pics[a]
  # Switch only between turns, keeping shoulder/waist shots in natural proportion.
  tight=(i//2)%2==1
  if seated:
   # The source desk is square. Undo the exact encoder letterbox.
   if source.size==(418,640):source=source.crop((0,111,418,529))
   if tight:
    q=source.width
    source=source.crop((q//16,q//64,q-q//16,q*7//8))
  elif tight:source=source.crop((0,0,418,340))
  width=round(389*source.width/source.height)
  box(x,110,w,389,'#091733')
  im.paste(source.resize(hd(width,389),Image.Resampling.BICUBIC),hd(x+(w-width)//2,110))
  box(x,499,w,50,navy);box(x,499,6,50,mint if a==i%2 else '#48668a')
  txt(x+19,523,names[a],29)
  if a==i%2:
   for j in range(9):
    h=4+int(abs(math.sin(t*9+j*.68))*18);box(x+w-66+5*j,523-h//2,3,h,mint)
 if not dual:graphic(i,t)
 box(0,575,1280,145,'#07152c')
 rows=current(cues[i],offset)
 for j,s in enumerate(rows):txt(640,638+40*j-20*(len(rows)-1),s,30,white,1,'mm')
 box(0,712,int(1280*f/total)+1,8,mint)
 return im
def frames(n):
 p=sp.Popen(['ffmpeg','-v','error','-i',n+'.mp4','-f','rawvideo','-pix_fmt','rgb24','-'],stdout=sp.PIPE)
 while data:=p.stdout.read(418*640*3):yield Image.frombytes('RGB',(418,640),data)
 assert p.wait()==0
if __name__=='__main__':
 clips=[frames(str(a)) for a in range(2)]
 listen=[list(frames('listen'+str(a))) for a in range(2)]
 assert all(len(seq)>=100 for seq in listen)
 prev=-1
 for f in range(total):
  z=(f-85)*starts[-1]/(total-185);k=int(z);i=int(np.searchsorted(starts,k,'right')-1)
  if z<0 or i>=len(lines):im=render(f,-1,None,0)
  else:
   while prev<k:
    prev+=1
    a=(int(np.searchsorted(starts,prev,'right'))-1)%2
    pic=next(clips[a])
   a=1-i%2;pics[a]=listen[a][(f+30*a)%len(listen[a])]
   im=render(f,i,pic,z-starts[i])
  sys.stdout.buffer.write(im.tobytes())
 for clip in clips:
  for unused in clip:pass
