"""Recurring seven-presenter pre-air production; public official weather inputs only."""
import datetime as dt, hashlib, json, os, pathlib as pl, re, sys, subprocess as sp, concurrent.futures as cf
from urllib.request import Request,urlopen
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
U=dt.timezone.utc; CT=ZoneInfo("America/Chicago")
DESKS=[
("ava-hart","Ava Hart","af_heart","en-us","Current forecast","876ab9ff9e37092bc18f7c0ddf0e6c30c3756928"),
("grant-mercer","Grant Mercer","am_puck","en-us","Upcoming forecast","0b58a6fa69b3dae718dd565dd7fd8a4003ad4fda"),
("elena-frost","Elena Frost","af_bella","en-us","Extended outlook","2d950417260750df95ef6b69d4b20b9202b367c4"),
("noah-skye","Noah Skye","bm_george","en-gb","National weather","c05bb358c58c04758286c40a64487ff7692dc527"),
("lila-stone","Lila Stone","bf_emma","en-gb","World weather","d79d052af0fb32f4d06bf24c7f0d631ec25fd9a4"),
("tyler-gale","Tyler Gale","am_onyx","en-us","Official weather alerts","124b8fe4e5b8eabb876c30e89cc804d289f6ba6c"),
("marina-cross","Marina Cross","af_kore","en-us","Tropical and coastal weather","e7a47fc422563729bf8bd9f5c03bafa5d0cc1f75")]
CITIES={"Chicago":"41.8781,-87.6298","New York":"40.7128,-74.0060","Dallas":"32.7767,-96.7970","Seattle":"47.6062,-122.3321","Miami":"25.7617,-80.1918","Denver":"39.7392,-104.9903","Boston":"42.3601,-71.0589"}
def now():return dt.datetime.now(U)
def stamp(v): 
 t=dt.datetime.fromisoformat(v.replace("Z","+00:00"));assert t.tzinfo;return t
def fmt(t):return t.astimezone(CT).strftime("%b %d %I:%M %p %Z")
NUMBERS=("zero","one","two","three","four","five","six","seven","eight","nine","ten","eleven","twelve","thirteen","fourteen","fifteen","sixteen","seventeen","eighteen","nineteen")
TENS=("","","twenty","thirty","forty","fifty")
def number_word(n):
 if n<20:return NUMBERS[n]
 return TENS[n//10]+(" "+NUMBERS[n%10] if n%10 else "")
def spoken_time(t,zone=CT):
 # Fully spelled-out times avoid the neural model reading AM as the word "am".
 local=t.astimezone(zone)
 hour=number_word(local.hour%12 or 12)
 minute=local.minute
 minute_text=(" oh "+number_word(minute) if minute<10 else " "+number_word(minute)) if minute else " o'clock"
 return hour+minute_text+(" in the morning" if local.hour<12 else " in the afternoon" if local.hour<18 else " in the evening")

def p_label(air):return air.astimezone(CT).strftime("%I %p CENTRAL").lstrip("0")
def target(t):
 # UTC arithmetic distinguishes repeated hours at the fall daylight-saving transition.
 air=t.astimezone(U).replace(minute=0,second=0,microsecond=0)+dt.timedelta(hours=1)
 local=air.astimezone(CT)
 key=local.strftime("%Y-%m-%d-%H")+("-fold1" if local.fold else "")
 label=local.strftime("%I %p CENTRAL").lstrip("0")
 return air,key,label
def window(air,capture=False,late=False):
 delta=(air-now()).total_seconds()
 valid=(-2100<delta<=0) if late and not capture else (-480<=delta<=0) if late else (-600<delta<=900) if not capture else (300<=delta<=900)
 assert valid,"Outside authorized hourly production window"
 assert air.astimezone(CT).hour not in (6,12,18),"Reserved flagship slot"
def requested_plan(root,air,t=None):
 t=t or now()
 local=air.astimezone(CT)
 key=local.strftime("%Y-%m-%d-%H")+("-fold1" if local.fold else "")
 delta=(air-t).total_seconds()
 late=-480<=delta<=0
 eligible=air.minute==air.second==air.microsecond==0 and local.hour not in (6,12,18) and (late or 300<=delta<=900) and not (root/"recovery"/key).exists()
 return dict(eligible=eligible,slot=key,airAt=air.isoformat(),label=local.strftime("%I %p CENTRAL").lstrip("0"),late=late)
def plan(root,t=None):
 t=t or now()
 air,key,label=target(t)
 eligible=45<=t.minute<=54 and air.astimezone(CT).hour not in (6,12,18) and not (root/"recovery"/key).exists()
 return dict(eligible=eligible,slot=key,airAt=air.isoformat(),label=label)
def check_plan():
 # Independent time-window, weekday, midnight, DST and duplicate tests.
 import tempfile
 with tempfile.TemporaryDirectory() as d:
  p=pl.Path(d)
  for hour in range(24):
   t=dt.datetime(2026,12,12,hour,47,tzinfo=U)
   q=plan(p,t);a=stamp(q["airAt"])
   assert (a-t).total_seconds()==780
   assert q["eligible"]==(a.astimezone(CT).hour not in (6,12,18))
  assert not plan(p,dt.datetime(2026,12,12,9,10,tzinfo=U))["eligible"]
  assert not plan(p,dt.datetime(2026,12,12,9,55,tzinfo=U))["eligible"]
  t=dt.datetime(2026,12,12,9,47,tzinfo=U);q=plan(p,t)
  assert q["slot"]=="2026-12-12-04" and q["eligible"]
  (p/"recovery"/q["slot"]).mkdir(parents=True)
  assert not plan(p,t)["eligible"]
  assert target(dt.datetime(2026,11,1,5,20,tzinfo=U))[1]=="2026-11-01-01"
  assert target(dt.datetime(2026,11,1,6,20,tzinfo=U))[1]=="2026-11-01-01-fold1"
  assert target(dt.datetime(2026,3,8,7,20,tzinfo=U))[1]=="2026-03-08-03"
 assert spoken_time(dt.datetime(2026,12,12,10,0,tzinfo=U))=="four o'clock in the morning"
 assert spoken_time(dt.datetime(2026,12,12,9,5,tzinfo=U))=="three oh five in the morning"
 assert spoken_time(dt.datetime(2026,12,12,9,45,tzinfo=U))=="three forty five in the morning"
 assert spoken_time(dt.datetime(2026,12,12,18,0,tzinfo=U))=="twelve o'clock in the afternoon"
 assert spoken_time(dt.datetime(2026,12,13,1,30,tzinfo=U))=="seven thirty in the evening"
 assert spoken_geo("10 NM from Chicago, IL")=="10 nautical miles from Chicago, Illinois"
 assert spoken_geo("Santa Fe, NM")=="Santa Fe, New Mexico"
 assert "local time" in world_words(dict(city="Tokyo",temp=50,valid="2026-12-12T11:00:00Z"))
 assert "indicated valid time" not in world_words(dict(city="Tokyo",temp=50,valid="2026-12-12T11:00:00Z"))
 assert "products" not in alert_words([dict(event="High Wind Warning",area="Los Angeles, CA",end="2026-12-12T23:00:00Z")])
 with tempfile.TemporaryDirectory() as d:
  p=pl.Path(d);air=dt.datetime(2026,12,12,10,tzinfo=U)
  assert requested_plan(p,air,air+dt.timedelta(minutes=2))["eligible"]
  assert not requested_plan(p,air,air+dt.timedelta(minutes=9))["eligible"]
  assert requested_plan(p,air,air-dt.timedelta(minutes=12))["eligible"]
  assert not requested_plan(p,air,air-dt.timedelta(minutes=30))["eligible"]
  (p/"recovery"/"2026-12-12-04").mkdir(parents=True)
  assert not requested_plan(p,air,air+dt.timedelta(minutes=2))["eligible"]
 print("All hourly scheduling, spoken time, geography and nonduplication tests passed.")
def get(url,limit=2000000,age=600,binary=False):
 hosts={"api.weather.gov","stevensweathercenter.com","www.nhc.noaa.gov"}
 assert urlsplit(url).scheme=="https" and urlsplit(url).hostname in hosts
 req=Request(url,headers={"User-Agent":"StevensWeatherCenter/1.0 (https://stevensweathercenter.com)","Cache-Control":"no-cache","Accept":"*/*"})
 with urlopen(req,timeout=20) as f:
  assert f.status==200 and urlsplit(f.url).hostname in hosts
  assert 0<=int(f.headers.get("Age","0"))<=age
  assert f.headers.get("X-SWC-Cache")!="STALE"
  b=f.read(limit+1);assert 0<len(b)<=limit
 return b if binary else json.loads(b)
def safe(s,n=160):
 assert isinstance(s,str) and s.strip() and len(s)<=n and all(c.isprintable() for c in s)
 return " ".join(s.split())
def point(pair,air):
 city,coord=pair;u=get("https://api.weather.gov/points/"+coord)["properties"]["forecast"]
 assert re.fullmatch(r"https://api\.weather\.gov/gridpoints/[A-Z]{3}/\d+,\d+/forecast",u)
 p=get(u,age=3600)["properties"];issue=stamp(p["updateTime"])
 assert -300<=(now()-issue).total_seconds()<=43200
 rows=[]
 for x in p["periods"]:
  if stamp(x["endTime"])<=max(now(),air):continue
  assert type(x["temperature"]) is int and x["temperatureUnit"]=="F" and -120<x["temperature"]<150
  rows.append(dict(period=safe(x["name"]),temp=x["temperature"],conditions=safe(x["shortForecast"]),start=x["startTime"],end=x["endTime"],day=x["isDaytime"],wind=safe(x["windDirection"]+" "+x["windSpeed"])))
 assert len(rows)>=6 and stamp(rows[0]["start"])<=air<stamp(rows[0]["end"])
 return dict(city=city,issue=issue.isoformat(),source=u,periods=rows)
def alerts():
 j=get("https://api.weather.gov/alerts/active?status=actual",12000000,60)
 assert j["type"]=="FeatureCollection" and not (j.get("pagination") or {}).get("next")
 rows=[]
 for f in j["features"]:
  p=f["properties"];e=p["event"]
  if p.get("status")!="Actual" or p.get("messageType") not in ("Alert","Update"):continue
  if not re.search(r"Warning|Watch|Advisory|Emergency",e,re.I):continue
  if not re.search(r"weather|storm|snow|wind|flood|tornado|hurricane|freeze|frost|fog|ice|heat|cold|blizzard|avalanche|surf|tsunami|dust|marine|coastal|rip current|fire",e,re.I):continue
  end=min(stamp(p["expires"]),stamp(p.get("ends") or p["expires"]))
  if not stamp(p["effective"])<=now()<end:continue
  priority=(int(bool(re.search(r"^(Tornado Warning|Flash Flood (Warning|Emergency)|Extreme Wind Warning|Tsunami Warning|Hurricane Warning)",e))),{"Extreme":4,"Severe":3,"Moderate":2,"Minor":1}.get(p.get("severity"),0),int("Warning" in e))
  area="; ".join(p["areaDesc"].split(";")[:2])
  rows.append(dict(event=safe(e),area=safe(area,500),end=end.isoformat(),id=p["id"],priority=priority))
 return sorted(rows,key=lambda a:a["priority"],reverse=True)
def world(air):
 rows=[]
 for name,lat,lon in [("London",51.5074,-.1278),("Tokyo",35.6762,139.6503),("Sydney",-33.8688,151.2093)]:
  u=f"https://stevensweathercenter.com/api/weather?kind=tracker-forecast&latitude={lat}&longitude={lon}"
  try:
   j=get(u);assert not j.get("swcCacheStale")
   p=j["properties"];issue=stamp(p["meta"]["updated_at"]);assert -300<=(now()-issue).total_seconds()<=43200
   x=min(p["timeseries"],key=lambda a:abs((stamp(a["time"])-air).total_seconds()))
   assert abs((stamp(x["time"])-air).total_seconds())<=7200
   t=x["data"]["instant"]["details"]["air_temperature"];assert -100<t<70
   rows.append(dict(city=name,temp=round(t*9/5+32),valid=x["time"],issue=issue.isoformat(),source="MET Norway via SWC (CC BY 4.0)"))
  except Exception as e:print("World point held",name,type(e).__name__)
 assert len(rows)>=2
 return rows
def tropical():
 j=get("https://www.nhc.noaa.gov/CurrentStorms.json");rows=j["activeStorms"];assert isinstance(rows,list)
 for x in rows:assert -300<=(now()-stamp(x["lastUpdate"])).total_seconds()<=43200
 return rows
def words(p):
 return f"{p['period']}, expect {p['conditions'].lower()}, with a {'high' if p['day'] else 'low'} around {p['temp']} degrees."
def world_words(x):
 zone=ZoneInfo({'London':'Europe/London','Tokyo':'Asia/Tokyo','Sydney':'Australia/Sydney'}[x['city']])
 return f"In {x['city']}, we're expecting about {x['temp']} degrees Fahrenheit around {spoken_time(stamp(x['valid']),zone)} local time."
def alert_words(rows):
 if not rows:return "The National Weather Service had no matching weather warnings, watches or advisories in this report. Keep checking your local forecast."
 return "Here are some of the weather alerts we're watching across the country. "+" ".join(f"A {x['event'].lower()} is in effect for areas including {spoken_geo(x['area'].split(';')[0].strip())}. It is scheduled to expire at {spoken_time(stamp(x['end']))}, Central Time." for x in rows[:3])+" If you're in an affected area, check the latest instructions from your local weather office at weather dot gov. Other warnings, watches and advisories may also be in effect."
DIRECTIONS={"N":"north","NE":"northeast","E":"east","SE":"southeast","S":"south","SW":"southwest","W":"west","NW":"northwest","NNE":"north northeast","ENE":"east northeast","ESE":"east southeast","SSE":"south southeast","SSW":"south southwest","WSW":"west southwest","WNW":"west northwest","NNW":"north northwest"}
def detailed_words(p):
 text=words(p)
 if p.get("wind"):
  direction,_,speed=p["wind"].partition(" ")
  text+=" Wind from the "+DIRECTIONS.get(direction,direction.lower())+", "+re.sub(r"\bmph\b","miles per hour",speed,flags=re.I)+"."
 return text
def short_line(p):
 return f"{p['period']}: {p['temp']} F | {p['conditions']}"
def spoken_geo(s):
 states={"AL":"Alabama","AK":"Alaska","AZ":"Arizona","AR":"Arkansas","CA":"California","CO":"Colorado","CT":"Connecticut","DE":"Delaware","FL":"Florida","GA":"Georgia","HI":"Hawaii","ID":"Idaho","IL":"Illinois","IN":"Indiana","IA":"Iowa","KS":"Kansas","KY":"Kentucky","LA":"Louisiana","ME":"Maine","MD":"Maryland","MA":"Massachusetts","MI":"Michigan","MN":"Minnesota","MS":"Mississippi","MO":"Missouri","MT":"Montana","NE":"Nebraska","NV":"Nevada","NH":"New Hampshire","NJ":"New Jersey","NM":"New Mexico","NY":"New York","NC":"North Carolina","ND":"North Dakota","OH":"Ohio","OK":"Oklahoma","OR":"Oregon","PA":"Pennsylvania","RI":"Rhode Island","SC":"South Carolina","SD":"South Dakota","TN":"Tennessee","TX":"Texas","UT":"Utah","VT":"Vermont","VA":"Virginia","WA":"Washington","WV":"West Virginia","WI":"Wisconsin","WY":"Wyoming","DC":"District of Columbia"}
 s=re.sub(r"(?i)\b(\d+(?:\.\d+)?)\s*NM\b",r"\1 nautical miles",s)
 return re.sub(r",\s*([A-Z]{2})(?=\s*(?:[;,]|$))",lambda m:", "+states.get(m[1],m[1]),s)
def capture(root,air,key):
 t=now().replace(microsecond=0)
 p=requested_plan(root.parent,air,t)
 late=p["late"]
 window(air,True,late=late)
 assert p["eligible"] and p["slot"]==key
 root.mkdir(exist_ok=False)
 with cf.ThreadPoolExecutor(max_workers=10) as ex:
  aa=ex.submit(alerts);ww=ex.submit(world,air);nn=ex.submit(tropical)
  fs={ex.submit(point,x,air):x[0] for x in CITIES.items()};p={}
  for f in cf.as_completed(fs):
   try:p[fs[f]]=f.result()
   except Exception as e:print("Point held",fs[f],type(e).__name__)
  a=aa.result();w=ww.result();n=nn.result()
 assert len(p)>=5 and "Chicago" in p and "Boston" in p
 data=[]
 def report(i,lines,script,src):
  d=DESKS[i];intro=f"I'm {d[1]} with Stevens Weather Center.";data.append(dict(id=d[0],name=d[1],voice=d[2],lang=d[3],title=d[4],portrait=d[5],lines=lines,intro=intro,script=script,source=src,serious=i==5))
 c=p["Chicago"];v=c["periods"][:3]
 report(0,["Chicago"]+[short_line(q) for q in v]+["NWS issued "+fmt(stamp(c["issue"]))],f"Let's start in Chicago with your {spoken_time(air)} Central weather update. "+ " ".join(detailed_words(q) for q in v)+" Keep an eye on the forecast if you have plans later today.","National Weather Service")
 for i,city,ind,count in [(1,"New York",1,4),(2,"Denver",3,4)]:
  c=p.get(city) or next(x for x in p.values() if x["city"]!="Chicago");v=c["periods"][ind:ind+count]
  assert len(v)>=3
  closing="Keep that in mind when making your plans over the next few days." if i==1 else "There is still time for that outlook to change, so check back as we get closer."
  report(i,[c["city"]]+[short_line(q) for q in v]+["NWS issued "+fmt(stamp(c["issue"]))],"Let's head to "+c["city"]+". "+ " ".join(detailed_words(q) for q in v)+" "+closing,"National Weather Service")
 chosen=[p[x] for x in ("Dallas","Seattle","Miami","Denver","New York","Boston") if x in p]
 assert len(chosen)>=3
 cold=min(chosen,key=lambda c:c["periods"][0]["temp"]);warm=max(chosen,key=lambda c:c["periods"][0]["temp"])
 comparison=f"Quite a contrast between {warm['city']}, where we're looking at {warm['periods'][0]['temp']} degrees, and {cold['city']}, with {cold['periods'][0]['temp']} degrees in the forecast."
 report(3,[f"{c['city']}: {c['periods'][0]['temp']} F | {c['periods'][0]['conditions']}" for c in chosen], "Across the country, "+ " ".join(c["city"]+": "+words(c["periods"][0]) for c in chosen)+" "+comparison+" These are selected cities, and local conditions will vary.","National Weather Service; selected forecast points")
 report(4,[f"{x['city']}: {x['temp']} F | {fmt(stamp(x['valid']))}" for x in w],"Let's see what the forecast looks like around the world. "+ " ".join(world_words(x) for x in w)+" For the latest local conditions and warnings, check your local weather service.","MET Norway via SWC (CC BY 4.0)")
 top=a[:3]
 def area_first(x):return spoken_geo(x["area"].split(";")[0].strip())
 report(5,[x["event"]+" | "+x["area"].split(";")[0].strip() for x in top]+["Selected active alerts; full instructions at weather.gov"],alert_words(a),"National Weather Service active alerts")
 b=p["Boston"];v=b["periods"][:3]
 if n:
  ts="The National Hurricane Center reports active systems: "+", ".join(safe(x["name"]) for x in n[:4])+". See the latest official advisories."
 else:ts="The National Hurricane Center is not reporting any active tropical storms in its latest update."
 report(6,[(("Active NHC systems: "+", ".join(x["name"] for x in n[:4])) if n else "NHC feed: no active storms reported"),"Boston coastal land forecast"]+[short_line(q) for q in v],ts+" Boston coastal land forecast. "+" ".join(detailed_words(q) for q in v)+" This is a land forecast, not a marine advisory. Check the appropriate official marine forecast before heading out on the water. Visit Stevens Weather Center for your local forecast.","National Hurricane Center / National Weather Service")
 j=dict(capturedAt=t.isoformat(),id=t.strftime("swc-%Y%m%dT%H%M%SZ"),slot=key,airAt=air.isoformat(),label=p_label(air),late=late,reports=data,forecasts=p,world=w,alerts=a,tropical=n)
 (root/"edition.json").write_text(json.dumps(j,indent=2));print(j["id"],len(data),"verified desks")
def call(a,timeout=300):sp.run([str(x) for x in a],check=True,timeout=timeout)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def render(root,index,out,models):
 import numpy as np, soundfile as sf, torch, cv2
 from PIL import Image,ImageDraw,ImageFont
 from kokoro_onnx import Kokoro
 from ampixa_talkinghead import Avatar,renderers
 j=json.loads((root/"edition.json").read_text());d=j["reports"][index];out.mkdir(exist_ok=False)
 assert d["id"]==DESKS[index][0] and d["portrait"]==DESKS[index][5]
 # Only the identical publicly displayed, owner-approved portrait is accepted.
 raw=get("https://stevensweathercenter.com/weather-team/"+d["id"]+".jpg",200000,86400,True)
 assert hashlib.sha1(("blob "+str(len(raw))+"\0").encode()+raw).hexdigest()==d["portrait"],"Approved portrait hash mismatch"
 portrait=out/"portrait.jpg";portrait.write_bytes(raw)
 tts=Kokoro(str(models/"kokoro-v1.0.onnx"),str(models/"voices-v1.0.bin"))
 intro,rate=tts.create(d["intro"],voice=d["voice"],lang=d["lang"],speed=1.0)
 body,body_rate=tts.create(d["script"],voice=d["voice"],lang=d["lang"],speed=1.0)
 assert rate==body_rate==24000
 intro=np.asarray(intro,dtype=np.float32);body=np.asarray(body,dtype=np.float32)
 assert len(intro)>2*rate and np.max(np.abs(intro))>.02 and np.max(np.abs(body))>.02
 audio=np.concatenate((intro,np.zeros(rate//5,dtype=np.float32),body))
 assert rate==24000 and audio.ndim==1 and np.isfinite(audio).all() and np.max(np.abs(audio))>.02
 duration=len(audio)/rate;assert 8<duration<150
 speech=out/"speech.wav";sf.write(speech,intro,rate)
 assert torch.version.cuda is None and renderers.torch_device()=="cpu"
 torch.set_num_threads(2);torch.set_num_interop_threads(1)
 rawvid=out/"avatar.mp4";Avatar(str(portrait),renderer="realtime",network_backend="onnx").speak(str(speech),str(rawvid),emotion="neutral",head_motion=.8,gestures="auto",seed=12)
 cap=cv2.VideoCapture(str(rawvid));n=changes=0;prev=None
 while True:
  ok,frame=cap.read()
  if not ok:break
  g=cv2.resize(cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY),(128,128)).astype(np.float32)
  if prev is not None and np.mean(np.abs(g-prev))>.05:changes+=1
  prev=g;n+=1
 cap.release();assert n>=30 and changes>=max(12,n//8),"Actual presenter animation failed"
 # Quiet instrumental bed using a new restrained arrangement of the existing house chord palette.
 # Serious warning desk is voice-only, so music never obscures hazard instructions.
 t=np.arange(len(audio))/rate;bed=np.zeros_like(audio)
 chords=[[38,54,57,61,64],[37,52,56,59,64],[35,50,54,57,61],[40,52,57,59,66]]
 if not d["serious"]:
  for i in range(int(duration/3)+1):
   ix=(t>=i*3)&(t<(i+1)*3);x=t[ix]-i*3
   env=np.minimum(1,x/.15)*np.minimum(1,(3-x)/.3)
   for note in chords[i%4]:bed[ix]+=(.011*np.sin(2*np.pi*440*2**((note-69)/12)*x)*env).astype(np.float32)
  bed*=np.minimum(1,t/.35)*np.minimum(1,(duration-t)/.35)
 assert d["serious"] or np.sqrt(np.mean(bed**2))>.005
 mix=np.clip(audio*.88+bed,-.98,.98)
 sf.write(out/"mix.wav",mix,rate)
 im=Image.new("RGB",(1280,720),"#102b46");dr=ImageDraw.Draw(im)
 def font(s,b=False):return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans"+("-Bold" if b else "")+".ttf",s)
 def wrapped(s,width,size):
  lines=[];line=""
  for w in s.split():
   test=(line+" "+w).strip()
   if line and dr.textlength(test,font=font(size))>width:lines.append(line);line=w
   else:line=test
  if line:lines.append(line)
  return lines
 dr.rectangle((0,0,1280,105),fill="#081a2c");dr.text((30,22),"STEVENS WEATHER CENTER",font=font(34,True),fill="white");dr.text((31,65),j["label"]+"  |  "+d["title"].upper(),font=font(21),fill="#87d9ff")
 dr.rectangle((20,118,526,625),fill="#1c405f",outline="#58bceb",width=3)
 from PIL import ImageOps
 with Image.open(portrait) as original:
  still=ImageOps.contain(original.convert("RGB"),(500,450),Image.Resampling.LANCZOS)
  im.paste(still,(23+(500-still.width)//2,121+(450-still.height)//2))
 y=145
 for line in d["lines"]:
  for s in wrapped(line,690,22):
   assert y<605,"Forecast text overflow"
   dr.text((550,y),s,font=font(22),fill="white");y+=29
  y+=10
 dr.rectangle((20,575,526,625),fill="#081a2c");dr.text((35,585),d["name"],font=font(29,True),fill="white")
 dr.rectangle((0,640,1280,720),fill="#081a2c")
 dr.text((30,650),"RECORDED "+fmt(stamp(j["capturedAt"]))+" | OFFICIAL WEATHER SOURCES",font=font(22,True),fill="#ffd397")
 dr.text((30,686),d["source"]+" | AI presenter | weather.gov",font=font(18),fill="#d5ecff")
 plate=out/"plate.png";im.save(plate)
 # Standard newsroom CPU format: animated introduction, then voiced forecast card; no falsely lip-synced loop.
 final=out/"segment.mp4"
 call(["ffmpeg","-nostdin","-v","error","-y","-loop","1","-framerate","25","-i",plate,"-i",rawvid,"-i",out/"mix.wav","-filter_complex_threads","1","-filter_complex","[1:v]fps=25,scale=500:450:force_original_aspect_ratio=decrease,pad=500:450:(ow-iw)/2:(oh-ih)/2:color=0x1c405f,setsar=1[host];[0:v][host]overlay=23:121:repeatlast=0:eof_action=pass,format=yuv420p[v]","-map","[v]","-map","2:a:0","-t",f"{duration:.3f}","-c:v","libx264","-threads","2","-preset","veryfast","-crf","21","-c:a","aac","-ar","48000","-ac","2","-b:a","128k","-movflags","+faststart",final])
 call(["ffmpeg","-v","error","-xerror","-i",final,"-f","null","-"])
 receipt=dict(desk=d["id"],edition=j["id"],duration=duration,voice=d["voice"],animatedFrames=n,changedFrames=changes,music=not d["serious"],presentation="animated-intro-and-narrated-forecast",bytes=final.stat().st_size,sha256=sha(final))
 (out/"receipt.json").write_text(json.dumps(receipt,indent=2));print(receipt)
def assemble(root,segments,out):
 j=json.loads((root/"edition.json").read_text());air=stamp(j["airAt"]);window(air,late=j.get("late",False));assert out.name==j["slot"];out.mkdir(exist_ok=False);rs=[]
 for d in j["reports"]:
  p=segments/d["id"];r=json.loads((p/"receipt.json").read_text());v=p/"segment.mp4"
  assert r["edition"]==j["id"] and r["desk"]==d["id"] and r["voice"]==d["voice"] and r["changedFrames"]>=12 and r["music"]== (not d["serious"])
  assert r["sha256"]==sha(v) and r["bytes"]==v.stat().st_size
  rs.append(r)
 # Recheck urgent warning identities and NHC status before publishing candidate.
 current=alerts()
 def urgent(rows):return {x["id"] for x in rows if x["priority"][0] or x["priority"][1]==4}
 assert urgent(current)==urgent(j["alerts"]),"Urgent alert change; fresh weather required"
 assert {x["name"] for x in tropical()}=={x["name"] for x in j["tropical"]},"Tropical change"
 assert all(stamp(c["periods"][0]["end"])>max(now(),air) for c in j["forecasts"].values()),"Forecast period expired"
 listing=out/"concat.txt";listing.write_text("".join("file '"+str((segments/d["id"]/"segment.mp4").resolve())+"'\n" for d in j["reports"]))
 v=out/(j["id"]+".mp4");call(["ffmpeg","-v","error","-f","concat","-safe","0","-i",listing,"-c","copy","-movflags","+faststart",v]);listing.unlink()
 call(["ffmpeg","-v","error","-xerror","-i",v,"-f","null","-"])
 probe=json.loads(sp.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(v)]))
 assert any(s["codec_name"]=="h264" for s in probe["streams"]) and any(s["codec_name"]=="aac" for s in probe["streams"])
 assert abs(float(probe["format"]["duration"])-sum(r["duration"] for r in rs))<2
 assert v.stat().st_size<100*1024*1024
 window(air,late=j.get("late",False));rec=dict(id=j["id"],filename=v.name,recordedAt=stamp(j["capturedAt"]).strftime("%Y-%m-%dT%H:%M:%SZ"),slot=j["slot"],airAt=j["airAt"],sha256=sha(v),bytes=v.stat().st_size,desks=rs,checkedAt=now().isoformat(),duration=probe["format"]["duration"],status="rendered-not-published")
 (out/"receipt.json").write_text(json.dumps(rec,indent=2));print(rec)
if __name__=="__main__":
 a=sys.argv;mode=a[1]
 if mode=="plan":print(json.dumps(plan(pl.Path(a[2]))))
 elif mode=="request":print(json.dumps(requested_plan(pl.Path(a[2]),stamp(a[3]))))
 elif mode=="test":check_plan()
 elif mode=="capture":capture(pl.Path(a[2]),stamp(a[3]),a[4])
 elif mode=="render":render(pl.Path(a[2]),int(a[3]),pl.Path(a[4]),pl.Path(a[5]))
 elif mode=="assemble":assemble(pl.Path(a[2]),pl.Path(a[3]),pl.Path(a[4]))
 else:raise ValueError(mode)
