"""Recurring seven-presenter pre-air production; public official weather inputs only."""
import datetime as dt, hashlib, json, os, pathlib as pl, re, sys, subprocess as sp, concurrent.futures as cf
from urllib.request import Request,urlopen
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
U=dt.timezone.utc; CT=ZoneInfo("America/Chicago")
DESKS=[
("ava-hart","Ava Hart","af_heart","en-us","Current forecast","876ab9ff9e37092bc18f7c0ddf0e6c30c3756928"),
("grant-mercer","Grant Mercer","am_michael","en-us","Upcoming forecast","0b58a6fa69b3dae718dd565dd7fd8a4003ad4fda"),
("elena-frost","Elena Frost","af_bella","en-us","Extended outlook","2d950417260750df95ef6b69d4b20b9202b367c4"),
("noah-skye","Noah Skye","bm_george","en-gb","National weather","c05bb358c58c04758286c40a64487ff7692dc527"),
("lila-stone","Lila Stone","bf_emma","en-gb","World weather","d79d052af0fb32f4d06bf24c7f0d631ec25fd9a4"),
("tyler-gale","Tyler Gale","am_fenrir","en-us","Official weather alerts","124b8fe4e5b8eabb876c30e89cc804d289f6ba6c"),
("marina-cross","Marina Cross","af_kore","en-us","Tropical and coastal weather","e7a47fc422563729bf8bd9f5c03bafa5d0cc1f75")]
VOICE_SPEEDS={"ava-hart":1.05,"grant-mercer":1.06,"elena-frost":1.05,"noah-skye":1.04,"lila-stone":1.05,"tyler-gale":1.02,"marina-cross":1.05}
LEGACY_VOICES=("af_heart","am_puck","af_bella","bm_george","bf_emma","am_onyx","af_kore")
def delivery_speed(desk):return VOICE_SPEEDS[desk]
def pronunciation(text):return re.sub(r"\brecount(?=s?\b|ed\b|ing\b)", "ree-count", text, flags=re.I)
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
def recovery_mode():return os.getenv("SWC_FRESH_RECOVERY")=="1"
def window(air,capture=False,late=False):
 delta=(air-now()).total_seconds()
 valid=(-2100<delta<=0) if late and not capture else (-480<=delta<=0) if late else (-600<delta<=900) if not capture else (300<=delta<=900)
 if recovery_mode() and late:valid=(-1200<=delta<=0) if capture else (-2100<delta<=0)
 assert valid,"Outside authorized hourly production window"
 assert air.astimezone(CT).hour not in (6,12,18),"Reserved flagship slot"
def requested_plan(root,air,t=None):
 t=t or now()
 local=air.astimezone(CT)
 key=local.strftime("%Y-%m-%d-%H")+("-fold1" if local.fold else "")
 delta=(air-t).total_seconds()
 late=(-1200 if recovery_mode() else -480)<=delta<=0
 eligible=air.minute==air.second==air.microsecond==0 and local.hour not in (6,12,18) and (late or 300<=delta<=900) and not (root/("fresh-recovery" if recovery_mode() else "recovery")/key).exists()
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
 assert drama(dict(comedyClear=False),[dict(temp=25,conditions="Sunny")],dt.datetime(2026,12,12,tzinfo=U),0) is None
 assert drama(dict(comedyClear=True),[dict(temp=25,conditions="Sunny",day=True,wind="N 5 mph")],dt.datetime(2026,12,12,tzinfo=U),0)["asset"]=="snow"
 assert drama(dict(comedyClear=True),[dict(temp=25,conditions="Heavy Snow",day=True)],dt.datetime(2026,12,12,tzinfo=U),0) is None
 air=dt.datetime(2026,12,12,13,tzinfo=U)
 safe_period=dict(period="Sunday",temp=42,conditions="Partly Sunny",day=True,wind="W 5 mph")
 risky_period=dict(period="Today",temp=54,conditions="Sunny",day=True,wind="S 25 mph",detail="Gusts to 40 mph")
 clear_city=dict(city="Chicago",comedyClear=True,periods=[risky_period,safe_period])
 assert editorial_drama(0,air,clear_city,[risky_period,safe_period])["anchor"]==words(safe_period)
 assert editorial_drama(0,air,clear_city,[risky_period]) is None
 assert editorial_drama(0,air,clear_city,[dict(safe_period,conditions="Smoke")]) is None
 assert editorial_drama(0,air,dict(clear_city,comedyClear=False),[safe_period]) is None
 assert editorial_drama(5,air,clear_city,[safe_period]) is None
 assert editorial_drama(4,air)["anchor"]=="Let's see what the forecast looks like around the world."
 assert editorial_drama(3,air,national=[dict(clear_city,periods=[safe_period])])["anchor"]=="In Chicago, "+words(safe_period)
 assert editorial_drama(6,air) is None
 assert len(DRAMA)==8 and sum(len(v[2]) for v in DRAMA.values())==96 and len(WORLD_STUDIO_BITS)==12
 for name,asset,bits in DRAMA.values():
  assert len(set(bits))==len(bits)==12
  assert len({rotation_index(air+dt.timedelta(hours=h),0,len(bits)) for h in range(len(bits))})==len(bits)
  assert all(len(bit)<155 and not re.search(r"\b(?:warning|watch|advisory|national emergency|evacuate|take shelter)\b",bit,re.I) for bit in bits)
 assert drama(dict(comedyClear=True),[dict(safe_period,temp=25,conditions="Smoke")],air,0) is None
 assert drama(dict(comedyClear=True),[dict(safe_period,conditions="Snow Showers",temp=28)],air,0)["bitId"].startswith("snow-")
 assert drama(dict(comedyClear=True),[dict(safe_period,wind="W 15 mph")],air,0)["asset"]=="wind"
 assert all(drama(dict(comedyClear=True),[safe_period],air,i) is not None for i in (0,1,2,3,4,6))
 assert editorial_drama(5,air,clear_city,[safe_period]) is None
 assert condition_copy("Partly Sunny")=="we'll see some sunshine between the clouds"
 assert condition_copy("Chance Light Rain")=="there's a chance of light rain"
 assert condition_copy("Rain Showers Likely")=="rain showers are likely"
 assert condition_copy("Mostly Sunny then Chance Thunderstorms")=="we'll see plenty of sunshine, then there's a chance of thunderstorms"
 assert words(safe_period)=="On Sunday, we'll see some sunshine between the clouds, and temperatures should reach about 42 degrees."
 assert "The wind will be coming from the west at 5 miles per hour." in detailed_words(safe_period)
 assert "partly sunny" not in words(safe_period).lower()
 assert set(VOICE_SPEEDS)=={d[0] for d in DESKS} and all(1<speed<=1.06 for speed in VOICE_SPEEDS.values())
 assert DESKS[1][2]=="am_michael" and DESKS[5][2]=="am_fenrir"
 assert pronunciation("Demand a recount. Recounting the votes.")=="Demand a ree-count. ree-counting the votes."
 for level in (.06,.12,.25,.5):
  bed_level=narration_bed_target(level)
  assert .005<bed_level<=level*.18 and bed_level<=.045
 assert narration_bed_target(.25)>=.025
 assert approved_logo_bytes().startswith(b"RIFF"),"Missing original SWC branding"
 assert "products" not in alert_words([dict(event="High Wind Warning",area="Los Angeles, CA",end="2026-12-12T23:00:00Z")])
 with tempfile.TemporaryDirectory() as d:
  p=pl.Path(d);air=dt.datetime(2026,12,12,10,tzinfo=U)
  assert requested_plan(p,air,air+dt.timedelta(minutes=2))["eligible"]
  assert not requested_plan(p,air,air+dt.timedelta(minutes=9))["eligible"]
  assert requested_plan(p,air,air-dt.timedelta(minutes=12))["eligible"]
  assert not requested_plan(p,air,air-dt.timedelta(minutes=30))["eligible"]
  (p/"recovery"/"2026-12-12-04").mkdir(parents=True)
  assert not requested_plan(p,air,air+dt.timedelta(minutes=2))["eligible"]
 with tempfile.TemporaryDirectory() as d:
  import wave
  theme=pl.Path(d)/"theme.wav";hourly_theme(theme)
  with wave.open(str(theme),"rb") as w:assert w.getnframes()==3*48000 and w.getframerate()==48000
 warnings_fixture=[dict(id=k,event="Storm Warning",area=k,end="2026-12-12T18:00:00Z",priority=(0,3,1)) for k in ("d","b","a","c")]
 assert [x["id"] for x in ranked_warnings(warnings_fixture)]==["a","b","c","d"]
 assert warning_signature(warnings_fixture)==warning_signature(list(reversed(warnings_fixture)))
 changed=[dict(x,priority=(1,4,1)) if x["id"]=="d" else x for x in warnings_fixture]
 assert warning_signature(changed)!=warning_signature(warnings_fixture)
 assert warning_signature([dict(x,area="changed") if x["id"]=="a" else x for x in warnings_fixture])!=warning_signature(warnings_fixture)
 selected=ranked_warnings(warnings_fixture)
 tied=dict(selected[0],id="0",area="new unrelated area")
 assert narrated_warnings_current(selected,selected+[tied])
 assert not narrated_warnings_current(selected,selected[1:]+[tied])
 assert not narrated_warnings_current(selected,[dict(x,area="changed") if x["id"]=="a" else x for x in selected])
 assert not narrated_warnings_current(selected,selected+[dict(tied,priority=(0,3,2))])
 assert not narrated_warnings_current(selected,selected+[dict(tied,priority=(1,4,1))])
 assert not narrated_warnings_current(selected[:1],selected[:2])
 assert narrated_warnings_current([],[])
 air=stamp("2026-12-12T16:00:00Z")
 short=dict(tied,id="a",end=air.isoformat())
 lasting=[dict(short,id=i,end=(air+dt.timedelta(hours=1)).isoformat()) for i in "bcd"]
 ordered=select_for_air([short]+lasting,air)
 assert ordered==lasting+[short] and narrated_warnings_current(ordered,lasting)
 critical=dict(short,id="z",priority=(1,4,1))
 assert select_for_air(ordered+[critical],air)[0]==critical
 assert not narrated_warnings_current(ordered,lasting+[critical])
 print("All hourly scheduling, spoken time, geography, exact narrated warning safety, original theme and nonduplication tests passed.")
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
  rows.append(dict(period=safe(x["name"]),temp=x["temperature"],conditions=safe(x["shortForecast"]),start=x["startTime"],end=x["endTime"],day=x["isDaytime"],detail=safe(x["detailedForecast"],3000),wind=safe(x["windDirection"]+" "+x["windSpeed"])))
 assert len(rows)>=6 and stamp(rows[0]["start"])<=air<stamp(rows[0]["end"])
 try:
  local=get("https://api.weather.gov/alerts/active?status=actual&point="+coord,2000000,60)
  clear=local["type"]=="FeatureCollection" and not (local.get("pagination") or {}).get("next") and local["features"]==[]
 except Exception:clear=False
 return dict(city=city,issue=issue.isoformat(),source=u,periods=rows,comedyClear=clear)
def ranked_warnings(rows):
 # Stable tie-break prevents a provider's array order from selecting different
 # equally ranked warnings. Never alter the actual severity/urgency priority.
 return sorted(rows,key=lambda a:(tuple(-n for n in a["priority"]),a["id"]))
def select_for_air(rows,air):
 # Keep the full inventory and priority order. Break ties in favor of
 # alerts valid through the ten-minute admission window plus playback.
 cutoff=air+dt.timedelta(minutes=20)
 return sorted(ranked_warnings(rows),key=lambda a:(tuple(-n for n in a["priority"]),stamp(a["end"])<=cutoff))
def warning_signature(rows):
 return {(a["id"],a["event"],a["area"],stamp(a["end"]),tuple(a["priority"])) for a in ranked_warnings(rows)[:3]}
def narrated_warnings_current(recorded, active):
    # A different alphabetical tie-break is not a material weather change.
    # Every actually narrated warning must still match its full identity,
    # wording, area, expiry and priority. Never omit a newly higher priority
    # warning, nor accept a change in the urgent warning inventory.
    def sig(a):return (a["id"],a["event"],a["area"],stamp(a["end"]),tuple(a["priority"]))
    def urgent(rows):return {sig(a) for a in rows if a["priority"][0] or a["priority"][1]==4}
    selected=recorded[:3]
    if urgent(recorded)!=urgent(active):return False
    if len(selected)!=min(3,len(active)):return False
    chosen={sig(a) for a in selected}
    if len(chosen)!=len(selected) or not chosen.issubset({sig(a) for a in active}):return False
    if not selected:return True
    floor=min(tuple(a["priority"]) for a in selected)
    return all(tuple(a["priority"])<=floor or sig(a) in chosen for a in active)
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
 return ranked_warnings(rows)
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
   rows.append(dict(city=name,lat=lat,lon=lon,temp=round(t*9/5+32),valid=x["time"],issue=issue.isoformat(),source="MET Norway via SWC (CC BY 4.0)"))
  except Exception as e:print("World point held",name,type(e).__name__)
 assert len(rows)>=2
 return rows
def tropical():
 j=get("https://www.nhc.noaa.gov/CurrentStorms.json");rows=j["activeStorms"];assert isinstance(rows,list)
 for x in rows:assert -300<=(now()-stamp(x["lastUpdate"])).total_seconds()<=43200
 return rows
def condition_copy(raw):
 # Spoken weather is prose, not a recitation of the abbreviated map legend.
 c=" ".join(raw.lower().split()).rstrip(".")
 parts=re.split(r"\s+(?:then|followed by)\s+",c,maxsplit=1)
 if len(parts)==2:return condition_copy(parts[0])+", then "+condition_copy(parts[1])
 m=re.match(r"^(slight chance|chance|possibility of)\s+(?:of\s+)?(.+)$",c)
 if m:return "there's a "+("slight chance" if m[1]=="slight chance" else "chance")+" of "+m[2]
 m=re.match(r"^(.+?)\s+likely(?:\s+(.*))?$",c)
 if m:return m[1]+(" are likely" if m[1].endswith(("showers","storms","flurries")) else " is likely")+(" "+m[2] if m[2] else "")
 skies={"sunny":"the sun will be out","mostly sunny":"we'll see plenty of sunshine","partly sunny":"we'll see some sunshine between the clouds","partly cloudy":"we'll have a mix of clouds and clear skies","mostly cloudy":"clouds will cover most of the sky","cloudy":"clouds will fill the sky","clear":"the skies should stay clear","mostly clear":"the skies should be mostly clear","overcast":"we'll have an overcast sky"}
 for key,value in skies.items():
  if c==key:return value
  if c.startswith(key+" "):
   tail=c[len(key):].strip()
   if tail.startswith("and ") or tail.startswith("with "):return value+", and "+condition_copy(tail.split(" ",1)[1])
   if tail.startswith("becoming "):return value+", becoming "+tail[9:]
 if c=="windy":return "the wind will pick up"
 if c.startswith(("isolated ","scattered ","numerous ","widespread ")):
  return c+(" are possible" if c.endswith(("showers","storms","flurries")) else " is possible")
 return "we're looking at "+c

def words(p):
 label=p["period"].strip();lower=label.lower()
 when=label.capitalize() if lower in ("today","tonight","this morning","this afternoon","this evening","overnight") else ("On "+label)
 temp=p["temp"]
 number=("minus "+str(abs(temp))) if temp<0 else str(temp)
 phrase=condition_copy(p["conditions"])
 # One complete natural sentence, so character cue anchors remain exact.
 end=("temperatures should reach about "+number+" degrees") if p["day"] else ("temperatures should drop to around "+number+" degrees")
 return when+", "+phrase+", and "+end+"."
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
  if direction.lower()=="calm":text+=" The wind should stay calm."
  else:text+=" The wind will be coming from the "+DIRECTIONS.get(direction,direction.lower())+" at "+re.sub(r"\bmph\b","miles per hour",speed,flags=re.I)+"."
 return text
def short_line(p):
 return f"{p['period']}: {p['temp']} F | {p['conditions']}"
def spoken_geo(s):
 states={"AL":"Alabama","AK":"Alaska","AZ":"Arizona","AR":"Arkansas","CA":"California","CO":"Colorado","CT":"Connecticut","DE":"Delaware","FL":"Florida","GA":"Georgia","HI":"Hawaii","ID":"Idaho","IL":"Illinois","IN":"Indiana","IA":"Iowa","KS":"Kansas","KY":"Kentucky","LA":"Louisiana","ME":"Maine","MD":"Maryland","MA":"Massachusetts","MI":"Michigan","MN":"Minnesota","MS":"Mississippi","MO":"Missouri","MT":"Montana","NE":"Nebraska","NV":"Nevada","NH":"New Hampshire","NJ":"New Jersey","NM":"New Mexico","NY":"New York","NC":"North Carolina","ND":"North Dakota","OH":"Ohio","OK":"Oklahoma","OR":"Oregon","PA":"Pennsylvania","RI":"Rhode Island","SC":"South Carolina","SD":"South Dakota","TN":"Tennessee","TX":"Texas","UT":"Utah","VT":"Vermont","VA":"Virginia","WA":"Washington","WV":"West Virginia","WI":"Wisconsin","WY":"Wyoming","DC":"District of Columbia"}
 s=re.sub(r"(?i)\b(\d+(?:\.\d+)?)\s*NM\b",r"\1 nautical miles",s)
 return re.sub(r",\s*([A-Z]{2})(?=\s*(?:[;,]|$))",lambda m:", "+states.get(m[1],m[1]),s)
# Reusable theatrical commentary; the official forecast is always separate.
DRAMA={
 "snow":("Snow Devil","snow",(
  "The Snow Devil has declared the end of the world as we know it, starting with the driveway's color scheme.",
  "The Snow Devil wants the entire landscape in white. Apparently the scenery department has lost its other crayons.",
  "The Snow Devil is giving the lawn a farewell tour. The grass would like to thank its fans.",
  "The Snow Devil has commissioned a blanket for the planet. She has not asked the planet for its measurements.",
  "The Snow Devil's latest production is called The Return of the Shovel. The sequel was not requested.",
  "The Snow Devil is treating every snowflake like a tiny press release. Her publicity budget must be astronomical.",
  "The Snow Devil thinks the driveway is a blank canvas. The driveway strongly disagrees.",
  "The Snow Devil has turned winter into a franchise. Every year she insists on another sequel.",
  "The Snow Devil has put white on the dress code. The lawn is filing an appeal.",
  "The Snow Devil has written an epic about the downfall of bare pavement. It is apparently several volumes long.",
  "The Snow Devil has declared herself chairwoman of the winter decorating committee. Nobody else remembers an election.",
  "The Snow Devil has requested an extravagant entrance. Lady Sunshine is refusing to provide the spotlight.")),
 "cold":("Snow Devil","snow",(
  "The Snow Devil is threatening the entire civilization of comfortable ankles. My socks have called a summit.",
  "The Snow Devil has appointed the thermostat as her chief adversary. I am firmly on the thermostat's side.",
  "The Snow Devil is negotiating exclusive rights to the winter wardrobe. The sweaters are demanding royalties.",
  "The Snow Devil thinks the entire world should be refrigerated. The hot cocoa committee rejects her proposal.",
  "The Snow Devil has turned the coat closet into the most exclusive club in town.",
  "The Snow Devil has announced the apocalypse of bare elbows. The cardigan industry is celebrating.",
  "The Snow Devil is pursuing a hostile takeover of the warm side of the pillow.",
  "The Snow Devil has launched a campaign against comfortable toes. The slipper caucus is mobilizing.",
  "The Snow Devil would like to purchase every blanket on Earth. The couch is defending its inventory.",
  "The Snow Devil is making the thermometer audition for a role in a freezer commercial.",
  "The Snow Devil has challenged the heating bill to a duel of accounting. Nobody wants to read the script.",
  "The Snow Devil has given the scarf its own publicist. The mittens are furious.")),
 "rain":("Rain Duchess","rain",(
  "The Rain Duchess has decided every puddle deserves a royal title. The pavement is not impressed.",
  "The Rain Duchess has invited the umbrella industry to her coronation.",
  "The Rain Duchess is threatening the downfall of immaculate hairstyles. The comb is requesting diplomatic immunity.",
  "The Rain Duchess has commissioned a percussion concerto for the rooftops. The gutters insist on a solo.",
  "The Rain Duchess thinks the sidewalk should have a glossy finish. The sidewalk had no say.",
  "The Rain Duchess has promoted the windshield wipers to executive producers.",
  "The Rain Duchess is launching an extravagant water-themed fashion week. The raincoats have already booked front-row seats.",
  "The Rain Duchess has put the garden on her royal guest list. The petunias are delighted.",
  "The Rain Duchess is attempting to negotiate a permanent sponsorship with umbrellas.",
  "The Rain Duchess has assigned the clouds an extremely damp group project.",
  "The Rain Duchess would like every puddle to audition for a starring role in a musical.",
  "The Rain Duchess has announced another installment of her wet-weather soap opera. The shoes are reviewing their contracts.")),
 "sun":("Lady Sunshine","sun",(
  "Lady Sunshine has arrived to rescue us from the empire of gloomy windows. The curtains are delighted.",
  "Lady Sunshine has given the daylight department a standing ovation.",
  "Lady Sunshine is hosting a victory parade for the color yellow. The sunglasses are first in line.",
  "Lady Sunshine has booked the sky for a spectacular matinee. We appreciate her generosity.",
  "Lady Sunshine is handing out an award for excellent lighting. The clouds are protesting the judging.",
  "Lady Sunshine has decided the world deserves a golden hour, preferably with extra gold.",
  "Lady Sunshine has sent the gloomy window committee a very polite notice of her arrival.",
  "Lady Sunshine is running the celestial lighting department with extraordinary enthusiasm.",
  "Lady Sunshine has put the color blue back on the program. The sky is quite pleased.",
  "Lady Sunshine has offered the shadows an honorary seat at the daylight banquet.",
  "Lady Sunshine is staging a comeback against unnecessary gloom. I support this production.",
  "Lady Sunshine has requested a round of applause from the entire planet. Consider mine delivered.")),
 "gray":("Lady Sunshine","sun",(
  "The cloud parliament is trying to make gray the official color of civilization. Lady Sunshine is drafting an appeal.",
  "The clouds have installed a ceiling without consulting the decorating committee.",
  "The sky is auditioning for a monochrome movie. Lady Sunshine is requesting a scene in color.",
  "The cloud committee has claimed the entire lighting budget. Lady Sunshine would like the receipts.",
  "The sky is experimenting with an enormous lampshade. The sun is not enthusiastic.",
  "The clouds are debating fifty shades of gray. Lady Sunshine is asking for a brighter agenda.",
  "The sky has entered its minimalist phase. The color department is concerned.",
  "The clouds have scheduled a meeting about shade. Lady Sunshine has declined the invitation.",
  "The cloud parliament has requested a very large curtain. Lady Sunshine wants it opened.",
  "The clouds are holding auditions for a giant gray blanket. The horizon is skeptical.",
  "The sky has put its scenery in neutral colors. Lady Sunshine is waiting in the wings.",
  "The clouds have appointed a shade consultant. Lady Sunshine has asked for a second opinion.")),
 "night":("Lady Sunshine","sun",(
  "Lady Sunshine has handed the moon the night shift. The stars are demanding a bigger lighting budget.",
  "The moon has booked a solo performance. The stars insist on being credited.",
  "Lady Sunshine is off the clock. The celestial night crew has officially taken over the show.",
  "The moon has opened the evening curtain. The stars are rehearsing their grand entrance.",
  "The night sky is hosting a very exclusive black-tie affair. The stars have misunderstood the dress code.",
  "The moon has been appointed temporary lighting director. Lady Sunshine left detailed instructions.",
  "The stars are requesting their own Hollywood premiere. The moon has taken the front row.",
  "Lady Sunshine has put the daylight department to bed. The night crew has brought its own stationery.",
  "The moon is taking its nightly duties with enormous theatrical seriousness.",
  "The stars are negotiating for a longer credit sequence. The moon has a scheduling objection.",
  "The celestial night shift has begun. Lady Sunshine is reserving her seat for the morning show.",
  "The moon's publicist has asked for a larger spotlight. The stars are reviewing their options.")),
 "heat":("Heat Tyrant","heat",(
  "The Heat Tyrant has declared the apocalypse of intact ice cubes. My glass is filing a formal protest.",
  "The Heat Tyrant is negotiating for exclusive rights to the popsicle industry.",
  "The Heat Tyrant has challenged the freezer to a very dramatic staring contest.",
  "The Heat Tyrant is auditioning for the role of an overenthusiastic oven.",
  "The Heat Tyrant has given the ice tray an unnecessarily complicated contract.",
  "The Heat Tyrant wants every fan to join his fan club. The fans are considering their options.",
  "The Heat Tyrant is waging a theatrical campaign against chilled beverages. I am not impressed.",
  "The Heat Tyrant has requested a starring role in the summer merchandise catalog.",
  "The Heat Tyrant is lobbying for a national popsicle appreciation day. The freezer agrees, for different reasons.",
  "The Heat Tyrant is trying to turn the shade into a luxury resort.",
  "The Heat Tyrant has decided the refrigerator needs a personal assistant.",
  "The Heat Tyrant has commissioned an epic about the ice cube. The ending is not looking good.")),
 "wind":("Wind Lord","wind",(
  "The Wind Lord has applied to become the neighborhood's hair stylist. The combs are protesting.",
  "The Wind Lord is conducting a very small orchestra of leaves.",
  "The Wind Lord has launched a complimentary hairstyle service. Nobody remembers asking for it.",
  "The Wind Lord has put the tree branches through their rehearsal.",
  "The Wind Lord is negotiating a starring role in the flag's autobiography.",
  "The Wind Lord is directing an extremely theatrical leaf ballet.",
  "The Wind Lord has appointed the wind chimes his official musical ambassadors.",
  "The Wind Lord has given the curtains an audition for a dance show.",
  "The Wind Lord thinks every hairstyle needs a dramatic entrance.",
  "The Wind Lord has launched an invisible parade. The flags are providing the commentary.",
  "The Wind Lord has requested an enormous fan club. The wordplay was entirely intentional.",
  "The Wind Lord is trying to win a choreography award from the tree leaves.")),
}
WORLD_STUDIO_BITS=(
 "Lady Sunshine has requested a globe with her name in gold letters. The geography department is considering an appeal.",
 "The Snow Devil wants her own seat at the globe's board meeting. The globe has no board meeting.",
 "Lady Sunshine is trying to fit the entire planet into this studio. The furniture has declined.",
 "The map department has requested a bigger planet budget. I have forwarded the request to the universe.",
 "The globe would like to remind the weather cast that it has not signed any exclusive contracts.",
 "Lady Sunshine has nominated the map for a lighting award. The map is enjoying the attention.",
 "The Snow Devil has proposed a redesign of the globe's color scheme. The cartographers have refused.",
 "The world map has booked a very ambitious tour. Technically, it is already everywhere.",
 "The weather cast is arguing over the globe's credit sequence. I am giving the globe top billing.",
 "The map department is insisting on proper introductions. Let us give the continents their moment.",
 "Lady Sunshine has sent the globe a very bright thank-you note. The geography department approves.",
 "The globe has declined an invitation to join the Snow Devil's fan club."
)

def rotation_index(air,desk,count):
 return (int(air.timestamp())//3600 + desk*5)%count

def drama(city,periods,air,desk):
 if desk==5 or not city.get("comedyClear") or not periods:return None
 for q in periods:
  if not 15<=q["temp"]<=90:return None
  if re.search(r"heavy|thunder|severe|freez|ice|blizzard|fog|flood|sleet|hurricane|tornado|windy|danger|gust|accumulat|squall|hail|frost|blowing|advisory|warning|watch",q["conditions"]+" "+q.get("detail",""),re.I):return None
  if max([int(x) for x in re.findall(r"\d+",q.get("wind",""))] or [0])>=20:return None
 q=periods[-1];c=q["conditions"].lower()
 # Only recognizable ordinary conditions; unknown/hazard conditions fail closed.
 if not re.search(r"sunny|clear|cloudy|overcast|rain|shower|snow|flurr",c) or re.search(r"smoke|dust|haze|mist|drizzle|thunder|sleet|freez|ice|fog|hail",c):return None
 speed=max([int(x) for x in re.findall(r"\d+",q.get("wind",""))] or [0])
 kind="snow" if "snow" in c or "flurr" in c else "rain" if "rain" in c or "shower" in c else "cold" if q["temp"]<=32 else "heat" if q["temp"]>=80 else "wind" if 12<=speed<20 else "gray" if "cloudy" in c or "overcast" in c else "sun" if "sunny" in c or "clear" in c and q["day"] else "night" if "clear" in c and not q["day"] else None
 if kind is None:return None
 name,asset,bits=DRAMA[kind]
 ix=rotation_index(air,desk,len(bits))
 return dict(name=name,asset=asset,text=bits[ix],bitId=kind+"-"+str(ix+1).zfill(2))
def editorial_drama(index,air,city=None,periods=None,national=None):
 # Humor belongs beside the verified benign period, not beside a hazard.
 # A local alert or unknown local alert state still excludes weather jokes.
 if index==5:return None
 if index==4:
  # Only studio-cast humor here: international model temperatures do not
  # establish the absence of local warnings or dangerous conditions.
  k=rotation_index(air,index,len(WORLD_STUDIO_BITS))
  line=WORLD_STUDIO_BITS[k]
  snow="Snow Devil" in line
  return dict(name="Snow Devil" if snow else "Lady Sunshine",asset="snow" if snow else "sun",text=line,bitId="studio-"+str(k+1).zfill(2),anchor="Let's see what the forecast looks like around the world.")
 choices=[(s,s["periods"][:1]) for s in national] if national is not None else [(city,periods or [])] if city else []
 for s,ps in choices:
  for q in ps:
   bit=drama(s,[q],air,index)
   if bit:
    return dict(bit,anchor=("In "+s["city"]+", " if national is not None else "")+words(q))
 return None

def approved_logo_bytes():
 import base64
 raw=base64.b64decode((pl.Path(__file__).resolve().parent/"assets"/"swc-neon-sign.webp.b64").read_text(),validate=False)
 assert hashlib.sha1(("blob "+str(len(raw))+"\0").encode()+raw).hexdigest()=="173bfd58a65747f783873f0df45e2bace7ebb6bb","Approved SWC logo missing or changed"
 return raw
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
  a=select_for_air(aa.result(),max(t,air));w=ww.result();n=nn.result()
 assert len(p)>=5 and "Chicago" in p and "Boston" in p
 data=[]
 def report(i,lines,script,src,city=None,periods=None,national=None):
  d=DESKS[i];intro=f"I'm {d[1]} with Stevens Weather Center.";data.append(dict(id=d[0],name=d[1],voice=d[2],lang=d[3],title=d[4],portrait=d[5],lines=lines,intro=intro,script=script,source=src,serious=i==5,drama=editorial_drama(i,air,city,periods,national)))
 c=p["Chicago"];v=c["periods"][:3]
 report(0,["Chicago"]+[short_line(q) for q in v]+["NWS issued "+fmt(stamp(c["issue"]))],("Here's your updated "+spoken_time(air)+" Central forecast, starting in Chicago. " if late else f"Let's start in Chicago with your {spoken_time(air)} Central weather update. ")+ " ".join(detailed_words(q) for q in v)+" Keep an eye on the forecast if you have plans later today.","National Weather Service",c,v)
 for i,city,ind,count in [(1,"New York",1,4),(2,"Denver",3,4)]:
  c=p.get(city) or next(x for x in p.values() if x["city"]!="Chicago");v=c["periods"][ind:ind+count]
  assert len(v)>=3
  closing="Keep that in mind when making your plans over the next few days." if i==1 else "There is still time for that outlook to change, so check back as we get closer."
  report(i,[c["city"]]+[short_line(q) for q in v]+["NWS issued "+fmt(stamp(c["issue"]))],"Let's head to "+c["city"]+". "+ " ".join(detailed_words(q) for q in v)+" "+closing,"National Weather Service",c,v)
 chosen=[p[x] for x in ("Dallas","Seattle","Miami","Denver","New York","Boston") if x in p]
 assert len(chosen)>=3
 cold=min(chosen,key=lambda c:c["periods"][0]["temp"]);warm=max(chosen,key=lambda c:c["periods"][0]["temp"])
 comparison=f"Quite a contrast between {warm['city']}, where we're looking at {warm['periods'][0]['temp']} degrees, and {cold['city']}, with {cold['periods'][0]['temp']} degrees in the forecast."
 report(3,[f"{c['city']}: {c['periods'][0]['temp']} F | {c['periods'][0]['conditions']}" for c in chosen], "Across the country, "+ " ".join("In "+c["city"]+", "+words(c["periods"][0]) for c in chosen)+" "+comparison+" These are selected cities, and local conditions will vary.","National Weather Service; selected forecast points",national=chosen)
 report(4,[f"{x['city']}: {x['temp']} F | {fmt(stamp(x['valid']))}" for x in w],"Let's see what the forecast looks like around the world. "+ " ".join(world_words(x) for x in w)+" For the latest local conditions and warnings, check your local weather service.","MET Norway via SWC (CC BY 4.0)")
 top=a[:3]
 def area_first(x):return spoken_geo(x["area"].split(";")[0].strip())
 report(5,[x["event"]+" | "+x["area"].split(";")[0].strip() for x in top]+["Selected active alerts; full instructions at weather.gov"],alert_words(a),"National Weather Service active alerts")
 b=p["Boston"];v=b["periods"][:3]
 if n:
  ts="The National Hurricane Center reports active systems: "+", ".join(safe(x["name"]) for x in n[:4])+". See the latest official advisories."
 else:ts="The National Hurricane Center is not reporting any active tropical storms in its latest update."
 report(6,[(("Active NHC systems: "+", ".join(x["name"] for x in n[:4])) if n else "NHC feed: no active storms reported"),"Boston coastal land forecast"]+[short_line(q) for q in v],ts+" Boston coastal land forecast. "+" ".join(detailed_words(q) for q in v)+" This is a land forecast, not a marine advisory. Check the appropriate official marine forecast before heading out on the water. Visit Stevens Weather Center for your local forecast.","National Hurricane Center / National Weather Service",b if not n else None,v)
 j=dict(capturedAt=t.isoformat(),id=t.strftime("swc-%Y%m%dT%H%M%SZ"),slot=key,airAt=air.isoformat(),label=p_label(air),late=late,reports=data,forecasts=p,world=w,alerts=a,tropical=n)
 (root/"edition.json").write_text(json.dumps(j,indent=2));print(j["id"],len(data),"verified desks")
def call(a,timeout=300):sp.run([str(x) for x in a],check=True,timeout=timeout)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def narration_bed_target(voice_rms):
 # Keep the established chord arrangement audible, well below active speech.
 # Target roughly 18 dB below speech; at most 15 dB below quiet narration.
 return min(.045,max(.025,voice_rms*10**(-18/20)),voice_rms*10**(-15/20))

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
 speed=delivery_speed(d["id"])
 intro,rate=tts.create(pronunciation(d["intro"]),voice=d["voice"],lang=d["lang"],speed=speed)
 assert rate==24000
 intro=np.asarray(intro,dtype=np.float32)
 assert len(intro)>2*rate and np.max(np.abs(intro))>.02
 # Separate complete sentences into actual speech cues, never arbitrary visual timers.
 sentences=re.split(r"(?<=[.!?])\s+(?=[A-Z])",d["script"])
 chunks=[intro]; cues=[("intro",0,len(intro)/rate)]
 bit=d.get("drama");drama_after=None
 if bit:
  assert not d["serious"],"No comedy in serious coverage"
  anchor=bit.get("anchor")
  drama_after=next((i for i,s in enumerate(sentences) if anchor and anchor in s),len(sentences)-1 if not anchor else None)
  if drama_after is None:bit=None
  elif index in (0,1,2,6) and drama_after+1<len(sentences) and sentences[drama_after+1].startswith("The wind "):drama_after+=1
 for i,phrase in enumerate(sentences):
  body,body_rate=tts.create(pronunciation(phrase),voice=d["voice"],lang=d["lang"],speed=speed)
  body=np.asarray(body,dtype=np.float32);assert body_rate==rate and np.max(np.abs(body))>.02
  start=sum(len(x) for x in chunks)/rate
  chunks.append(np.zeros(rate//5,dtype=np.float32));chunks.append(body)
  cues.append(("forecast",i,sum(len(x) for x in chunks)/rate-start))
  if bit and i==drama_after:
   body,body_rate=tts.create(pronunciation(bit["text"]),voice=d["voice"],lang=d["lang"],speed=speed)
   body=np.asarray(body,dtype=np.float32);assert body_rate==rate and np.max(np.abs(body))>.02
   chunks.extend([np.zeros(rate//5,dtype=np.float32),body]);cues.append(("drama",0,(len(body)+rate//5)/rate))
 audio=np.concatenate(chunks)
 assert rate==24000 and audio.ndim==1 and np.isfinite(audio).all() and np.max(np.abs(audio))>.02
 # Finish the entire spoken report, then reserve at least 0.8 seconds for
 # the handoff. Align to a complete video frame instead of truncating speech.
 speech_samples=len(audio)
 tail_samples=((-speech_samples)%960)+20*960
 audio=np.pad(audio,(0,tail_samples))
 kind,idx,seconds=cues[-1]
 cues[-1]=(kind,idx,seconds+tail_samples/rate)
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
 voice=audio*.88
 active=voice[np.abs(voice)>.015]
 assert active.size>0
 voice_rms=float(np.sqrt(np.mean(active**2)))
 if not d["serious"]:
  original_rms=float(np.sqrt(np.mean(bed**2)))
  assert original_rms>.005
  bed*=narration_bed_target(voice_rms)/original_rms
 # Preserve the existing arrangement and music-free serious-warning desk.
 bed_rms=float(np.sqrt(np.mean(bed**2)))
 mix=np.clip(voice+bed,-.98,.98)
 if d["serious"]:
  assert bed_rms==0
  bed_db=None
 else:
  assert bed_rms>.005 and bed_rms<=voice_rms*.18
  bed_db=round(20*np.log10(bed_rms/voice_rms),2)
 sf.write(out/"mix.wav",mix,rate)
 audio_mix=dict(musicRms=round(bed_rms,6),activeVoiceRms=round(voice_rms,6),musicRelativeDb=bed_db,arrangement="existing-house-chord-bed",seriousVoiceOnly=bool(d["serious"]))
 from PIL import ImageOps
 import io,math,cairosvg
 def font(size,b=False):return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans"+("-Bold" if b else "")+".ttf",size)
 def project(lon,lat,world):
  r=math.pi/180
  if world:
   m=math.sqrt(3)/2;theta=math.asin(m*math.sin(lat*r));t2=theta*theta;t6=t2*t2*t2
   x=1000*lon*r*math.cos(theta)/(m*(1.340264-3*.081106*t2+t6*(7*.000893+9*.003796*t2)))
   y=1000*(-theta*(1.340264-.081106*t2+t6*(.000893+.003796*t2)))
   return (x+2780)/5560,(y+1390)/2780
  p1,p2=29.5*r,45.5*r;n=(math.sin(p1)+math.sin(p2))/2;c=math.cos(p1)**2+2*n*math.sin(p1);rho0=math.sqrt(c-2*n*math.sin(37.5*r))/n
  rho=math.sqrt(c-2*n*math.sin(lat*r))/n;theta=n*(lon+96)*r
  return (1000*rho*math.sin(theta)+399)/784,(1000*(rho*math.cos(theta)-rho0)+277)/514
 def fit(dr,xy,text,width,size,color="white",bold=False):
  while size>14 and dr.textlength(text,font=font(size,bold))>width:size-=1
  dr.text(xy,text,font=font(size,bold),fill=color)
 points=[]
 if index<3 or index==6:
  city=d["lines"][0] if index<3 else "Boston"
  if city in CITIES:
   lat,lon=map(float,CITIES[city].split(","));points=[(city,lat,lon)]
 elif index==3:
  for row in d["lines"]:
   city=row.split(":")[0]
   if city in CITIES:
    lat,lon=map(float,CITIES[city].split(","));points.append((city,lat,lon))
 elif index==4:points=[(x["city"],x["lat"],x["lon"]) for x in j["world"]]
 isworld=index==4
 mapfile=pl.Path(__file__).parent/"maps"/("villain-world.svg" if isworld else "villain-us.svg")
 mw,mh=(470,235) if isworld else (470,308)
 mapimg=Image.open(io.BytesIO(cairosvg.svg2png(url=str(mapfile),output_width=mw,output_height=mh))).convert("RGB") if points else None
 with Image.open(io.BytesIO(approved_logo_bytes())) as original:
  logo=original.convert("RGBA").crop((300,145,1370,745))
 logo.thumbnail((174,96),Image.Resampling.LANCZOS)
 assert logo.width>100 and logo.height>50
 def plate(kind,idx,path):
  im=Image.new("RGB",(1280,720),"#102b46");dr=ImageDraw.Draw(im)
  dr.rectangle((0,0,1280,105),fill="#081a2c")
  im.paste(logo,(22,(105-logo.height)//2),logo)
  fit(dr,(220,22),"STEVENS WEATHER CENTER",1030,34,bold=True)
  fit(dr,(221,65),j["label"]+"  |  "+d["title"].upper(),1029,21,"#87d9ff")
  dr.rectangle((20,118,526,625),fill="#1c405f",outline="#58bceb",width=3)
  if kind=="drama":
   art=d["drama"]
   try:
    raw=get("https://stevensweathercenter.com/characters/"+art["asset"]+".webp",3000000,86400,True)
    with Image.open(io.BytesIO(raw)) as original:
     picture=ImageOps.contain(original.convert("RGBA"),(490,410))
     im.paste(picture,(23+(500-picture.width)//2,125+(410-picture.height)//2),picture)
   except Exception as exc:
    print("Optional character artwork unavailable:",type(exc).__name__)
    fit(dr,(40,260),art["name"],465,30,"#ffcf98",True)
   fit(dr,(40,540),art["name"].upper()+"  |  WEATHER DRAMA",465,22,"#ffcf98",True)
  elif mapimg:
   mx,my=38,190;im.paste(mapimg,(mx,my))
   for city,lat,lon in points:
    u,v=project(lon,lat,isworld)
    if 0<=u<=1 and 0<=v<=1:
     px,py=mx+u*mw,my+v*mh
     dr.ellipse((px-7,py-7,px+7,py+7),fill="#ffcf6c",outline="#071827",width=2)
     fit(dr,(max(mx,min(px+10,mx+mw-100)),max(my,py-20)),city,100,15,"white",True)
   fit(dr,(40,545),"FORECAST LOCATIONS  |  NOT RADAR",465,18,"#87d9ff")
  else:
   fit(dr,(40,210),"OFFICIAL WEATHER ALERTS" if index==5 else "WEATHER OUTLOOK",465,25,"#ffcf98",True)
   fit(dr,(40,265),"National Weather Service" if index==5 else d["title"],465,22)
  dr.rectangle((20,575,526,625),fill="#081a2c");fit(dr,(35,585),d["name"],470,29,bold=True)
  lines=d["lines"];y=135
  active=None
  # Highlight the row corresponding to the spoken forecast when its text is present.
  if kind=="forecast":
   phrase=sentences[idx].lower()
   for k,line in enumerate(lines):
    label=line.split(":")[0].split(" | ")[0].lower()
    if len(label)>2 and re.search(r"(?<!\w)"+re.escape(label)+r"(?!\w)",phrase):active=k;break
  for k,line in enumerate(lines):
   dr.rounded_rectangle((540,y,1255,y+61),radius=8,fill="#235c80" if kind=="forecast" and k==active else "#122b43")
   fit(dr,(555,y+17),line,680,23,"white",k==active);y+=68
   assert y<=620
  dr.rectangle((0,640,1280,720),fill="#081a2c")
  fit(dr,(30,650),"RECORDED "+fmt(stamp(j["capturedAt"]))+" | OFFICIAL WEATHER SOURCES",1200,22,"#ffd397",True)
  fit(dr,(30,686),d["source"],1200,18,"#d5ecff")
  im.save(path)
  return path
 listing=out/"plates.txt";entries=[]
 for i,(kind,idx,seconds) in enumerate(cues):
  frame=plate(kind,idx,out/f"plate-{i:03}.png")
  entries.extend([f"file '{frame.resolve()}'",f"duration {seconds:.6f}"])
 entries.append(f"file '{frame.resolve()}'");listing.write_text("\n".join(entries)+"\n")
 bg=out/"plates.mp4"
 call(["ffmpeg","-nostdin","-v","error","-y","-f","concat","-safe","0","-i",listing,"-vf","fps=25,format=yuv420p","-t",f"{duration:.3f}","-c:v","libx264","-threads","2","-preset","veryfast",bg])
 final=out/"segment.mp4"
 call(["ffmpeg","-nostdin","-v","error","-y","-i",bg,"-i",rawvid,"-i",out/"mix.wav","-filter_complex_threads","1","-filter_complex",f"[1:v]fps=25,scale=500:450:force_original_aspect_ratio=decrease,pad=500:450:(ow-iw)/2:(oh-ih)/2:color=0x1c405f,setsar=1[host];[0:v][host]overlay=23:121:repeatlast=0:eof_action=pass:enable='lt(t,{len(intro)/rate:.6f})',format=yuv420p[v]","-map","[v]","-map","2:a:0","-t",f"{duration:.3f}","-c:v","libx264","-threads","2","-preset","veryfast","-crf","21","-c:a","aac","-ar","48000","-ac","2","-b:a","128k","-movflags","+faststart",final])
 call(["ffmpeg","-v","error","-xerror","-i",final,"-f","null","-"])
 # Decode the finished audio and require a real tail beyond the original speech.
 probe=json.loads(sp.check_output(["ffprobe","-v","error","-show_streams","-of","json",str(final)]))
 audio_stream=next(x for x in probe["streams"] if x["codec_type"]=="audio")
 video_stream=next(x for x in probe["streams"] if x["codec_type"]=="video")
 assert float(audio_stream["duration"])>=speech_samples/rate+.65,"Presenter speech tail truncated"
 assert float(video_stream["duration"])>=speech_samples/rate+.65,"Presenter picture cut before handoff"
 receipt=dict(desk=d["id"],edition=j["id"],duration=duration,speechSeconds=speech_samples/rate,handoffSeconds=tail_samples/rate,voice=d["voice"],speechSpeed=speed,animatedFrames=n,changedFrames=changes,music=not d["serious"],audioMix=audio_mix,presentation="animated-intro-dynamic-weather-graphics",visualCues=len(cues),logoSha="173bfd58a65747f783873f0df45e2bace7ebb6bb",comedy=any(k=="drama" for k,_,_ in cues),bytes=final.stat().st_size,sha256=sha(final))
 (out/"receipt.json").write_text(json.dumps(receipt,indent=2));print(receipt)
def hourly_theme(path):
 # Original three-second station-news motif from the existing house palette.
 # This is separate from the unchanged ordinary narration bed.
 import math,wave,array
 rate=48000
 palette=((38,54,57,61,64),(40,52,57,59,66),(38,54,57,61,64))
 data=array.array("h")
 for i in range(3*rate):
  t=i/rate;k=min(2,int(t));x=t-k
  env=min(1,x/.035,(1-x)/.12)*min(1,(3-t)/.18)
  v=sum(.032*math.sin(2*math.pi*440*2**((note-69)/12)*x) for note in palette[k])
  data.append(round(32767*env*v))
 assert len(data)==3*rate and max(abs(v) for v in data)>1200
 if sys.byteorder!="little":data.byteswap()
 with wave.open(str(path),"wb") as w:
  w.setnchannels(1);w.setsampwidth(2);w.setframerate(rate);w.writeframes(data.tobytes())
def frames(path):
 output=sp.check_output(["ffmpeg","-nostdin","-v","error","-i",str(path),"-map","0:v:0","-frames:v","75","-f","framemd5","-"],timeout=30,text=True)
 return [l.rsplit(",",1)[-1].strip() for l in output.splitlines() if l and not l.startswith("#")]
def hourly_opening(out):
 logo=out/"opening-logo.webp";logo.write_bytes(approved_logo_bytes())
 sound=out/"opening-theme.wav";hourly_theme(sound)
 v=out/"opening.mp4"
 # Existing approved branding and a distinct readable title for exactly 75 frames.
 filt="[0:v]crop=1070:600:300:145,scale=650:-2,format=yuv420p,pad=1280:720:(ow-iw)/2:65:color=0x081a2c,setsar=1,drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text='Hourly Forecast':fontcolor=white:fontsize=74:x=(w-tw)/2:y=510,drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:text='STEVENS WEATHER CENTER':fontcolor=0x87d9ff:fontsize=28:x=(w-tw)/2:y=608,format=yuv420p[v]"
 call(["ffmpeg","-nostdin","-v","error","-y","-loop","1","-framerate","25","-i",logo,"-i",sound,"-filter_complex_threads","1","-filter_complex",filt,"-map","[v]","-map","1:a:0","-t","3","-c:v","libx264","-threads","2","-preset","veryfast","-crf","21","-c:a","aac","-ar","48000","-ac","2","-b:a","128k","-movflags","+faststart",v])
 probe=json.loads(sp.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(v)]))
 assert abs(float(probe["format"]["duration"])-3)<.1 and len(frames(v))==75
 info=sp.run(["ffmpeg","-hide_banner","-nostdin","-i",str(v),"-vn","-af","volumedetect","-f","null","-"],capture_output=True,text=True,check=True).stderr
 mean=re.search(r"mean_volume: (-?[0-9.]+) dB",info)
 assert mean and -35<float(mean[1])<-8,"Opening theme inaudible or too loud"
 receipt=dict(duration=3,videoFrames=75,title="Hourly Forecast",theme="original-house-palette-hourly-v1",logoSha="173bfd58a65747f783873f0df45e2bace7ebb6bb",sha256=sha(v),meanVolume=float(mean[1]))
 logo.unlink();sound.unlink()
 return v,receipt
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
 assert narrated_warnings_current(j["alerts"],current),"Narrated warning change; fresh weather required"
 assert {x["name"] for x in tropical()}=={x["name"] for x in j["tropical"]},"Tropical change"
 assert all(stamp(c["periods"][0]["end"])>max(now(),air) for c in j["forecasts"].values()),"Forecast period expired"
 opening,opening_receipt=hourly_opening(out)
 listing=out/"concat.txt";listing.write_text("file '"+str(opening.resolve())+"'\n"+"".join("file '"+str((segments/d["id"]/"segment.mp4").resolve())+"'\n" for d in j["reports"]))
 v=out/(j["id"]+".mp4");call(["ffmpeg","-v","error","-f","concat","-safe","0","-i",listing,"-c","copy","-movflags","+faststart",v]);listing.unlink()
 call(["ffmpeg","-v","error","-xerror","-i",v,"-f","null","-"])
 probe=json.loads(sp.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(v)]))
 assert any(s["codec_name"]=="h264" for s in probe["streams"]) and any(s["codec_name"]=="aac" for s in probe["streams"])
 assert abs(float(probe["format"]["duration"])-3-sum(r["duration"] for r in rs))<2
 assert frames(v)==frames(opening),"Immutable opening frames do not match assembled recording"
 opening.unlink()
 assert v.stat().st_size<100*1024*1024
 window(air,late=j.get("late",False));rec=dict(id=j["id"],filename=v.name,recordedAt=stamp(j["capturedAt"]).strftime("%Y-%m-%dT%H:%M:%SZ"),slot=j["slot"],airAt=j["airAt"],sha256=sha(v),bytes=v.stat().st_size,desks=rs,checkedAt=now().isoformat(),duration=probe["format"]["duration"],status="rendered-not-published")
 # Retain exact public official inputs for independent release-time verification.
 snapshot=(root/"edition.json").read_bytes()
 (out/"edition.json").write_bytes(snapshot)
 rec["captureSha256"]=hashlib.sha256(snapshot).hexdigest()
 rec["opening"]=opening_receipt
 (out/"receipt.json").write_text(json.dumps(rec,indent=2));print(rec)
if __name__=="__main__":
 a=sys.argv;mode=a[1]
 if mode=="plan":print(json.dumps(plan(pl.Path(a[2]))))
 elif mode=="request":print(json.dumps(requested_plan(pl.Path(a[2]),stamp(a[3]))))
 elif mode=="test":check_plan()
 elif mode=="test-opening":
  import tempfile
  with tempfile.TemporaryDirectory() as d:
   v,r=hourly_opening(pl.Path(d));print("VERIFIED 3 SECOND OPENING",json.dumps(r))
 elif mode=="capture":capture(pl.Path(a[2]),stamp(a[3]),a[4])
 elif mode=="render":render(pl.Path(a[2]),int(a[3]),pl.Path(a[4]),pl.Path(a[5]))
 elif mode=="assemble":assemble(pl.Path(a[2]),pl.Path(a[3]),pl.Path(a[4]))
 else:raise ValueError(mode)
