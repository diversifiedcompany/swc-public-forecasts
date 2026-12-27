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
# Owner decision 2026-12-27: three crews of seven, America/Chicago every day.
# Morning 4 AM-12 PM is the original seven (DESKS, unchanged). The Evening and
# Overnight crews use Chatterbox voices from approved references in voices/.
# Their portrait hashes are the git blob SHA-1 of the published site portraits.
DESK_TITLES=tuple(d[4] for d in DESKS)
def _crew(rows):
 assert len(rows)==7
 return [(i,n,"chatterbox:"+i,"en-us",DESK_TITLES[k],h) for k,(i,n,h) in enumerate(rows)]
EVENING=_crew([
("maya-brooks","Maya Brooks","f0323aa8a7949d67965d11f1ebd64554a1318cf1"),("derek-hollis","Derek Hollis","5755271b5b6efdac38abd7f9ee98dfe59ad06634"),("nadia-hale","Nadia Hale","308de39b29f62506a32de99f4a737d08c59d4374"),
("ethan-cole","Ethan Cole","1f163e2904b881cd288e63b1afeae330ecd567b9"),("daniel-okafor","Daniel Okafor","d072991dc3b62c1abb2f434ab353cbb0a3695151"),("rachel-thorne","Rachel Thorne","1ad30c8991ead4501431762b9c6b159709240979"),
("isla-monroe","Isla Monroe","2bd47b9202eb6b3d9b1ceda8366d52ef3b0695ed")])
OVERNIGHT=_crew([
("caleb-rowan","Caleb Rowan","e69c9973e145f73ba8c07a68564bd7b3e9b12c6a"),("sofia-vale","Sofia Vale","741160847e593820fd8d662b52e9d52db622eb37"),("marcus-fairley","Marcus Fairley","1014dc2b426c316183935455e05bfe5bb3f72fdd"),
("priya-marsh","Priya Marsh","cb0bde94c25cda946bb896ccb33b0a7bfedb512c"),("yuki-lane","Yuki Lane","e2f11965947e4c38134c458e7eea3c08968ab8d8"),("victor-banks","Victor Banks","3373e677b603adb5c2140b628cf3bfcc359a10e5"),
("owen-bayliss","Owen Bayliss","b1963bdfe23962768c6b32926319a9328da22ecf")])
CREWS={"morning":DESKS,"evening":EVENING,"overnight":OVERNIGHT}
CREW_HOURS=(("morning",4,12),("evening",12,20),("overnight",20,4))
# First air time (UTC) at which the Evening and Overnight crews may be used.
# Until then, and for any crew whose portraits are not yet pinned, the
# Morning crew keeps every hour exactly as before.
NEW_CREWS_FROM=dt.datetime(2026,12,27,18,0,tzinfo=U)  # 12:00 PM CST, Dec 27 2026
def crew_name(air):
 h=air.astimezone(CT).hour
 for name,a,b in CREW_HOURS:
  if (a<=h<b) if a<b else (h>=a or h<b):return name
def crew_ready(name):
 m=pl.Path(__file__).with_name("crew")/"manifest.json"
 studio=json.loads(m.read_text()) if m.is_file() else {}
 voices=pl.Path(__file__).with_name("voices")
 return all(d[5] and studio.get(d[0]) and (voices/(d[0]+".wav")).is_file() for d in CREWS[name])
def crew_for(air):
 name=crew_name(air)
 if name!="morning" and (air<NEW_CREWS_FROM or not crew_ready(name)):return "morning"
 return name
def crew_desks(air):return CREWS[crew_for(air)]
def blob_sha(raw):return hashlib.sha1(("blob "+str(len(raw))+"\0").encode()+raw).hexdigest()
def approved_portrait(desk,blob):
 # Owner decision 2026-12-27: approved crew portraits are kept in this repo, so a
 # crew can air even when the website publish is delayed. The bytes must match the
 # pinned, owner-approved hash; otherwise fall back to the live website copy.
 local=pl.Path(__file__).with_name("portraits")/(desk+".jpg")
 if local.is_file():
  raw=local.read_bytes()
  if 0<len(raw)<=200000 and blob_sha(raw)==blob:return raw
 return get("https://stevensweathercenter.com/weather-team/"+desk+".jpg",200000,86400,True)
def crew_live(name):
 # A new crew goes on air only when every portrait is the pinned, approved one.
 for d in CREWS[name]:
  try:
   if blob_sha(approved_portrait(d[0],d[5]))!=d[5]:raise ValueError("portrait differs")
  except Exception as e:
   print("::warning::"+name+" crew held, Morning Crew keeps this hour:",d[0],type(e).__name__,flush=True);return False
 return True
ALL_DESKS=DESKS+EVENING+OVERNIGHT
def desk_index(desk):return next(k for crew in CREWS.values() for k,d in enumerate(crew) if d[0]==desk)
# Owner request 2026-12-27: read at the voice model's natural speed. A desk
# that runs over its time budget is sped up by the voice model itself, not
# by an audio time-stretch, and never past ROUTINE_MAX_TEMPO overall.
VOICE_SPEEDS={"ava-hart":1.0,"grant-mercer":1.0,"elena-frost":1.0,"noah-skye":1.0,"lila-stone":1.0,"tyler-gale":1.0,"marina-cross":1.0}
ROUTINE_MAX_TEMPO=1.14
# Breath between sentences, in seconds (was a flat 0.2).
SENTENCE_PAUSE=0.3
LEGACY_VOICES=("af_heart","am_puck","af_bella","bm_george","bf_emma","am_onyx","af_kore")
def delivery_speed(desk):return VOICE_SPEEDS.get(desk,1.0)
# Retain every narrated sentence; only modestly tighten routine body speech
# when the actual synthesized duration would consume the hourly wheel.
ROUTINE_DESK_BUDGET={"ava-hart":54,"grant-mercer":55,"elena-frost":54,"noah-skye":60,"lila-stone":32}
def routine_pace_factor(desk,serious,total,intro):
 budget=ROUTINE_DESK_BUDGET.get(desk) or ROUTINE_DESK_BUDGET.get(DESKS[desk_index(desk)][0]) if desk in {d[0] for d in ALL_DESKS} else ROUTINE_DESK_BUDGET.get(desk)
 if serious or budget is None:return 1.0
 if total<=budget or not 0<intro<budget:return 1.0
 return min(ROUTINE_MAX_TEMPO,max(1.0,(total-intro)/(budget-intro)))
def paced_body_bytes(raw,rate,factor):
 # Pitch-preserving tempo adjustment, never trim a sentence or the presenter intro.
 return sp.check_output(["ffmpeg","-nostdin","-v","error","-xerror","-f","f32le","-ar",str(rate),"-ac","1","-i","pipe:0","-af",f"atempo={factor:.8f}","-f","f32le","pipe:1"],input=raw,timeout=20)

def pronunciation(text):
 # Apply at synthesis only: preserve correct display text and weather facts.
 text=re.sub(r"\brecount(?=s?\b|ed\b|ing\b)", "ree-count", text, flags=re.I)
 text=re.sub(r"\b(?:Tucson|Tuscon)\b", "Too-sahn", text, flags=re.I)
 text=re.sub(r"\bSanta\s+Fe\b", "Santa Fay", text, flags=re.I)
 text=re.sub(r"\bweather(?:\s*\.\s*|\s+dot\s+)gov\b", "weather dot guv", text, flags=re.I)
 text=re.sub(r"\b24\s*/\s*7\b", "twenty-four seven", text)
 text=re.sub(r"\bm\s*/\s*s\b", "meters per second", text, flags=re.I)
 text=re.sub(r"\band\s*/\s*or\b", "or", text, flags=re.I)
 # Forecast-label separators are pauses, not the spoken word 'slash'.
 return re.sub(r"\s*/\s*", ", ", text)
CITIES={"Chicago":"41.8781,-87.6298","New York":"40.7128,-74.0060","Dallas":"32.7767,-96.7970","Seattle":"47.6062,-122.3321","Miami":"25.7617,-80.1918","Denver":"39.7392,-104.9903","Boston":"42.3601,-71.0589"}
# Hourly rotation uses named NWS forecast points, not resort snow-depth reports.
SKI_POINTS={"Vail Pass, Colorado":"39.5175,-106.2095","Alta, Utah":"40.5996,-111.6222","Mount Bachelor, Oregon":"43.9907,-121.6868","Teton Mountains near Wilson, Wyoming":"43.4973,-110.9549","Tahoe City, California":"39.1387,-120.1575","Killington area, Vermont":"43.67415,-72.81007"}
def ski_selection(air):
 return list(SKI_POINTS.items())[int(air.timestamp()//3600)%len(SKI_POINTS)]
def ski_words(c):
 p=c["periods"][0]
 text=words(p)
 # Include an exact NWS new-snow estimate only when supplied for this period.
 snow=re.search(r"(?:^|(?<=[.!?])\s+)(New snow accumulation(?:[^.!?]|\.(?=\d))+[.!?])",p.get("detail",""),re.I)
 if snow:text+=" "+snow.group(1)
 return "For ski and mountain weather near "+c["city"]+", "+text[0].lower()+text[1:]
def ski_line(c):
 p=c["periods"][0]
 return f"{c['city']} | {p['period']}: {p['temp']} F | {p['conditions']}"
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

# Keep the existing Central slot keys for admission and deduplication.
# Station edition labels use Central. Source observations use the location clock.
ET=ZoneInfo("America/New_York")
CITY_ZONE={"Chicago":CT,"Dallas":CT,"Denver":ZoneInfo("America/Denver"),
           "New York":ET,"Boston":ET,"Miami":ET,"Seattle":ZoneInfo("America/Los_Angeles"),
           "Tokyo":ZoneInfo("Asia/Tokyo"),"London":ZoneInfo("Europe/London"),"Sydney":ZoneInfo("Australia/Sydney")}
def local_stamp(t,city):return t.astimezone(CITY_ZONE[city]).strftime("%b %d %I:%M %p %Z")
ALERT_REGIONS={
    'America/New_York':'CT DE DC GA ME MD MA NH NJ NY NC OH PA RI SC VT VA WV',
    'America/Chicago':'AL AR IL IA LA MN MS MO OK WI','America/Denver':'CO MT NM UT WY',
    'America/Los_Angeles':'CA WA','Pacific/Honolulu':'HI','Pacific/Guam':'GU MP',
    'America/Puerto_Rico':'PR VI','Pacific/Pago_Pago':'AS'}
ALERT_TAGS={'EST':'America/New_York','EDT':'America/New_York','CST':'America/Chicago','CDT':'America/Chicago',
    'MST':'America/Phoenix','MDT':'America/Denver','PST':'America/Los_Angeles','PDT':'America/Los_Angeles',
    'AKST':'America/Anchorage','AKDT':'America/Anchorage','HST':'Pacific/Honolulu','AST':'America/Puerto_Rico',
    'CHST':'Pacific/Guam','SST':'Pacific/Pago_Pago'}

def alert_zones(p):
 geo=p.get("geocode") or {}
 codes=(geo.get("UGC") or []) if isinstance(geo,dict) else []
 states={code[:2] for code in codes if isinstance(code,str) and re.fullmatch(r"[A-Z]{2}[CZ][0-9]{3}",code)}
 zones=[zone for zone,region in ALERT_REGIONS.items() if states.intersection(region.split())]
 words=(str(p.get("headline",""))+" "+str(p.get("description",""))).upper()
 for tag in re.findall(r"\b(?:[ECMP][SD]T|AK[SD]T|HST|AST|CHST|SST)\b",words):
  if tag=="MST" and states and "AZ" not in states:
   if "America/Denver" not in zones:zones.append("America/Denver")
   continue
  if tag in ALERT_TAGS and ALERT_TAGS[tag] not in zones:zones.append(ALERT_TAGS[tag])
 return zones
def warning_times(row):
 end=stamp(row["end"])
 # If the bulletin provides no zone, retain its explicit source offset.
 values=[end.astimezone(ZoneInfo(zone)) for zone in row.get("zones",[])] or [end]
 return list({t.strftime("%Y%m%d%H%M %Z"):t for t in values}.values())
def warning_label(row):
 return " / ".join(t.strftime("%b %-d %-I:%M %p %Z") for t in warning_times(row))
def warning_expiry(row):
 names={"EST":"Eastern Standard","EDT":"Eastern Daylight","CST":"Central Standard","CDT":"Central Daylight",
        "MST":"Mountain Standard","MDT":"Mountain Daylight","PST":"Pacific Standard","PDT":"Pacific Daylight",
        "AKST":"Alaska Standard","AKDT":"Alaska Daylight","HST":"Hawaii Standard","AST":"Atlantic Standard",
        "ChST":"Chamorro Standard","SST":"Samoa Standard"}
 parts=[]
 for t in warning_times(row):
  tag=t.tzname()
  name=names[tag]+" Time" if tag in names else tag.replace("UTC","U T C").replace("-"," minus ").replace("+"," plus ")
  parts.append(t.strftime("%A")+" at "+spoken_time(t,t.tzinfo)+", "+name)
 return ", or ".join(parts)
def p_label(air):return air.astimezone(CT).strftime("%I %p %Z").lstrip("0")
def station_daypart(air):return ("overnight","morning","afternoon","evening")[air.astimezone(CT).hour//6]
def target(t):
 # UTC arithmetic distinguishes repeated hours at the fall daylight-saving transition.
 air=t.astimezone(U).replace(minute=0,second=0,microsecond=0)+dt.timedelta(hours=1)
 local=air.astimezone(CT)
 key=local.strftime("%Y-%m-%d-%H")+("-fold1" if local.fold else "")
 label=p_label(air)
 return air,key,label
def explicit_request_change(event):
 # Source-only maintenance pushes must not replay a stale still-open slot marker.
 head=event.get("head_commit") or {}
 return any(isinstance(head.get(k),list) and "recovery-tools/hourly-request.json" in head[k] for k in ("added","modified"))
def exact_request_commit(root,head):
 # GitHub App push payloads may omit changed-path arrays. Prove the actual
 # checked-out commit changed the marker against its first parent instead.
 if not isinstance(head,str) or not re.fullmatch(r"[0-9a-f]{40}",head):return False
 try:
  actual=sp.check_output(["git","rev-parse","HEAD"],cwd=root,text=True,timeout=10).strip()
  if actual!=head:return False
  paths=sp.check_output(["git","diff","--name-only","--diff-filter=AM","HEAD^1","HEAD","--","recovery-tools/hourly-request.json"],cwd=root,text=True,timeout=10).splitlines()
  return paths==["recovery-tools/hourly-request.json"]
 except (OSError,sp.SubprocessError):return False
def recovery_mode():return os.getenv("SWC_FRESH_RECOVERY")=="1"
def window(air,capture=False,late=False):
 delta=(air-now()).total_seconds()
 valid=(-2100<delta<=0) if late and not capture else (-480<=delta<=0) if late else (-600<delta<=1200) if not capture else (300<=delta<=1200)
 if recovery_mode() and late:valid=(-1200<=delta<=0) if capture else (-2100<delta<=0)
 assert valid,"Outside authorized hourly production window"
def requested_plan(root,air,t=None):
 t=t or now()
 local=air.astimezone(CT)
 key=local.strftime("%Y-%m-%d-%H")+("-fold1" if local.fold else "")
 delta=(air-t).total_seconds()
 late=(-1200 if recovery_mode() else -480)<=delta<=0
 eligible=air.minute==air.second==air.microsecond==0 and (late or 300<=delta<=1200) and not (root/("fresh-recovery" if recovery_mode() else "recovery")/key).exists()
 return dict(eligible=eligible,slot=key,airAt=air.isoformat(),label=p_label(air),late=late)
def plan(root,t=None):
 t=t or now()
 air,key,label=target(t)
 eligible=40<=t.minute<=54 and not (root/"recovery"/key).exists()
 return dict(eligible=eligible,slot=key,airAt=air.isoformat(),label=label)
def check_plan():
 assert explicit_request_change({"head_commit":{"modified":["recovery-tools/hourly-request.json"]}})
 assert explicit_request_change({"head_commit":{"added":["recovery-tools/hourly-request.json"]}})
 assert not explicit_request_change({"head_commit":{"modified":["recovery-tools/crew-hourly.py"]}})
 assert not explicit_request_change({"head_commit":None})
 assert not explicit_request_change({"head_commit":{"removed":["recovery-tools/hourly-request.json"]}})
 # Independent time-window, weekday, midnight, DST and duplicate tests.
 import tempfile
 # Actual Git diff tests, including a maintenance-only commit and pinned SHA.
 with tempfile.TemporaryDirectory() as d:
  repo=pl.Path(d)
  def git(*args):
   return sp.check_output(["git",*args],cwd=repo,text=True,stderr=sp.DEVNULL).strip()
  git("init","-q")
  git("config","user.email","fixture@example.invalid");git("config","user.name","Fixture")
  (repo/"recovery-tools").mkdir()
  marker=repo/"recovery-tools/hourly-request.json"
  marker.write_text('{"airAt":"2026-12-17T19:00:00Z"}')
  git("add",".");git("commit","-qm","base")
  initial=git("rev-parse","HEAD")
  marker.write_text('{"airAt":"2026-12-17T20:00:00Z"}')
  git("add",".");git("commit","-qm","exact marker")
  exact=git("rev-parse","HEAD")
  assert exact_request_commit(repo,exact)
  assert not exact_request_commit(repo,initial)
  (repo/"maintenance.txt").write_text("code only")
  git("add",".");git("commit","-qm","maintenance")
  assert not exact_request_commit(repo,git("rev-parse","HEAD"))
  assert not exact_request_commit(repo,exact)
 with tempfile.TemporaryDirectory() as d:
  p=pl.Path(d)
  for hour in range(24):
   t=dt.datetime(2026,12,12,hour,47,tzinfo=U)
   q=plan(p,t);a=stamp(q["airAt"])
   assert (a-t).total_seconds()==780
   assert q["eligible"]
   assert requested_plan(p,a,t)["eligible"]
  assert not plan(p,dt.datetime(2026,12,12,9,10,tzinfo=U))["eligible"]
  assert not plan(p,dt.datetime(2026,12,12,9,55,tzinfo=U))["eligible"]
  t=dt.datetime(2026,12,12,9,47,tzinfo=U);q=plan(p,t)
  assert q["slot"]=="2026-12-12-04" and q["eligible"]
  (p/"recovery"/q["slot"]).mkdir(parents=True)
  assert not plan(p,t)["eligible"]
  assert target(dt.datetime(2026,11,1,5,20,tzinfo=U))[1]=="2026-11-01-01"
  assert target(dt.datetime(2026,11,1,6,20,tzinfo=U))[1]=="2026-11-01-01-fold1"
  assert target(dt.datetime(2026,3,8,7,20,tzinfo=U))[1]=="2026-03-08-03"
 assert p_label(stamp("2026-12-18T13:00:00Z"))=="7 AM CST"
 assert p_label(stamp("2026-07-01T12:00:00Z"))=="7 AM CDT"
 assert station_daypart(stamp("2026-12-18T11:00:00Z"))=="overnight"
 assert station_daypart(stamp("2026-12-18T12:00:00Z"))=="morning"
 assert station_daypart(stamp("2026-07-01T22:00:00Z"))=="afternoon"
 assert station_daypart(stamp("2026-07-01T23:00:00Z"))=="evening"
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
 assert drama(dict(comedyClear=True),[dict(temp=25,conditions="Sunny",day=True,wind="N 5 mph")],dt.datetime(2026,12,12,tzinfo=U),0)["asset"] is None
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
 assert editorial_drama(4,air) is None
 assert editorial_drama(3,air,national=[dict(clear_city,periods=[safe_period])])["anchor"]=="In Chicago, "+words(safe_period)
 assert editorial_drama(6,air) is None
 assert len(editorial_dramas(0,air,clear_city,[safe_period,dict(safe_period,period="Tonight")]))==2
 snow=dict(safe_period,conditions="Chance Light Snow",temp=32)
 snowbit=editorial_dramas(0,air,clear_city,[snow])[0]
 assert snowbit["eotw"]
 reports=[dict(dramas=editorial_dramas(i,air,clear_city,[snow,dict(snow,period="Tonight")])) for i in (0,1,2,6)]
 finalize_eotw_narration(reports,air)
 snowbits=[b for d in reports for b in d["dramas"]]
 assert len(snowbits)==8 and all(b["eotw"] for b in snowbits)
 test_snow_identity()
 test_drama_deck(air)
 test_hype(air)
 assert sum("End of the World" in b["text"] for b in snowbits)==1
 assert sum("E O T W" in b["text"] for b in snowbits)==1
 assert "official alert" in snowbits[0]["text"]
 assert all(a["text"]!=b["text"] for a,b in zip(snowbits,snowbits[1:]))
 assert all(d["drama"] is d["dramas"][0] for d in reports)
 assert all(drama_caption(b)[2] for b in snowbits)
 finalize_eotw_narration(reports,air)
 assert sum("End of the World" in b["text"] for b in snowbits)==1
 snowbit=snowbits[0]
 assert drama_caption(snowbit)==("HUNKER DOWN | SNOW DEVIL: POSSIBLE FLAKES","EOTW = END OF THE WORLD | SWC HUMOR",True)
 assert drama_caption(dict(name="Lady Sunshine",headline="LADY SUNSHINE TRIUMPHS"))==("LADY SUNSHINE TRIUMPHS","",False)
 assert drama_caption(dict(name="Lady Sunshine"))==("LADY SUNSHINE","",False)
 # Exact observed Dec 16 benign Chicago snow suppression regression.
 low_snow=dict(snow,conditions="Mostly Cloudy then Chance Snow",temp=29,wind="S 10 to 15 mph",detail="A chance of snow after 3am. Mostly cloudy. Low around 29, with temperatures rising to around 32 overnight. South wind 10 to 15 mph. Chance of precipitation is 40%. New snow accumulation of less than half an inch possible.")
 assert editorial_dramas(0,air,clear_city,[low_snow])[0]["eotw"]
 assert not editorial_dramas(0,air,dict(clear_city,comedyClear=False),[low_snow])
 for hazardous in ("Winter Storm Warning.", "Heavy snow.", "New snow accumulation of 8 inches possible.", "Gusts to 40 mph."):
  assert not editorial_dramas(0,air,clear_city,[dict(low_snow,detail=low_snow["detail"]+" "+hazardous)])
 assert not editorial_dramas(5,air,clear_city,[low_snow])
 rain=dict(safe_period,conditions="Chance Light Rain",chance=50)
 assert "50% CHANCE" in editorial_dramas(0,air,clear_city,[rain])[0]["headline"]
 for cond,temp,day,kind in [("Sunny",55,True,"mild"),("Cloudy",53,True,"mild"),("Light Snow",55,True,None),("Chance Light Snow",52,True,None),("Sunny",25,True,"cold"),("Light Snow",28,True,"snow"),("Rain and Snow",32,True,None),("Clear",65,False,"night"),("Thunderstorms",55,True,None)]:
  q=dict(safe_period,conditions=cond,temp=temp,day=day)
  bit=editorial_drama(0,air,clear_city,[q])
  assert (bit["kind"] if bit else None)==kind,(cond,temp,bit)
  if bit and kind not in ("snow","snow_chance"):
   assert bit["asset"]!="snow" and "Snow Devil" not in bit["text"]
 assert len(editorial_dramas(0,air,clear_city,[safe_period]*5))==2
 assert not editorial_dramas(5,air,clear_city,[snow,rain])
 assert condition_copy("Partly Sunny")=="we'll see some sunshine between the clouds"
 assert condition_copy("Chance Light Rain")=="there's a chance of light rain"
 assert condition_copy("Rain Showers Likely")=="rain showers are likely"
 assert condition_copy("Mostly Sunny then Chance Thunderstorms")=="we'll see plenty of sunshine, then there's a chance of thunderstorms"
 assert words(safe_period)=="On Sunday, we'll see some sunshine between the clouds, and temperatures should reach about 42 degrees."
 assert "The wind will be coming from the west at 5 miles per hour." in detailed_words(safe_period)
 assert routine_detailed_words(safe_period)==words(safe_period)+" Expect west winds at 5 miles per hour."
 assert routine_detailed_words(dict(safe_period,wind="NW 5 to 10 mph"))==words(safe_period)+" Expect northwest winds at 5 to 10 miles per hour."
 assert routine_detailed_words(dict(safe_period,wind="Calm"))==words(safe_period)+" Winds should stay calm."
 assert routine_detailed_words(dict(safe_period,wind=""))==words(safe_period)
 assert len(routine_detailed_words(safe_period).split())<len(detailed_words(safe_period).split())
 assert "partly sunny" not in words(safe_period).lower()
 assert set(VOICE_SPEEDS)=={d[0] for d in DESKS} and all(speed==1.0 for speed in VOICE_SPEEDS.values())
 assert routine_pace_factor("ava-hart",False,54,3)==1
 assert 1<routine_pace_factor("ava-hart",False,66,3)<=1.14
 assert routine_pace_factor("noah-skye",False,120,3)==1.14
 assert routine_pace_factor("tyler-gale",True,90,3)==1
 assert routine_pace_factor("marina-cross",False,90,3)==1
 # Dec 17 05 CT: all seven rendered, but their measured combined duration
 # plus opening was 421.84 seconds. Model the already measured routine bodies
 # at their previous tempo; use a conservative four-second intro assumption.
 # This is a planning regression, not a substitute for actual full decode.
 measured=(42.111333,77.620458,67.524042,81.977958,34.99,47.816583,66.796667)
 old_tempo=(1.0,1.1,1.1,1.1,1.004007,1.0,1.0)
 assert 3+sum(measured)>420
 for intro in (2.0,3.0,4.0):
  raw=[intro+(seconds-intro)*factor for seconds,factor in zip(measured,old_tempo)]
  adjusted=[intro+(seconds-intro)/routine_pace_factor(desk[0],index==5,seconds,intro) for index,(desk,seconds) in enumerate(zip(DESKS,raw))]
  assert 300<=3+sum(adjusted)<=417, "Leave measured runtime headroom for concat rounding"
  assert adjusted[5]==raw[5] and adjusted[6]==raw[6], "Do not pace severe or coastal narration"
 # Actual December 17 13 CT render: all desks valid, combined over 420.
 # Reconstruct the unpaced routine bodies conservatively from exact receipts.
 measured_13=(59.996875,71.28304166666666,59.992875,72.94466666666666,34.52258333333333,48.103875,71.12391666666667)
 tempo_13=(1.017481,1.14,1.107455,1.14,1.0,1.0,1.0)
 assert 3+sum(measured_13)>420
 for intro in (2.0,3.0,4.0):
  raw=[intro+(seconds-intro)*factor for seconds,factor in zip(measured_13,tempo_13)]
  adjusted=[intro+(seconds-intro)/routine_pace_factor(desk[0],index==5,seconds,intro) for index,(desk,seconds) in enumerate(zip(DESKS,raw))]
  assert 300<=3+sum(adjusted)<=413
  assert adjusted[5:]==raw[5:]
 from unittest.mock import patch
 from urllib.error import HTTPError
 module=sys.modules[__name__]
 with patch.object(module,"get",side_effect=[TimeoutError("transient"),{"features":[]}]) as fetch,patch("time.sleep"):
  assert active_alert_feed()=={"features":[]} and fetch.call_count==2
 with patch.object(module,"get",side_effect=HTTPError("https://api.weather.gov",403,"denied",{},None)) as fetch,patch("time.sleep"):
  try:active_alert_feed()
  except HTTPError:pass
  else:raise AssertionError("Forbidden request must fail closed")
  assert fetch.call_count==1
 assert DESKS[1][2]=="am_michael" and DESKS[5][2]=="am_fenrir"
 # Three crews: names by Central hour across both offsets and the repeated hour.
 for iso,name in [("2026-12-27T09:59:59Z","overnight"),("2026-12-27T10:00:00Z","morning"),("2026-12-27T17:59:59Z","morning"),
                  ("2026-12-27T18:00:00Z","evening"),("2026-12-28T01:59:59Z","evening"),("2026-12-28T02:00:00Z","overnight"),
                  ("2027-07-01T09:00:00Z","morning"),("2027-07-01T17:00:00Z","evening"),("2027-07-02T01:00:00Z","overnight"),
                  ("2027-11-07T06:30:00Z","overnight"),("2027-11-07T07:30:00Z","overnight"),("2027-11-07T10:00:00Z","morning")]:
  assert crew_name(stamp(iso))==name,(iso,name)
 assert len({d[0] for d in ALL_DESKS})==21 and all(len(c)==7 for c in CREWS.values())
 assert all(tuple(d[4] for d in c)==DESK_TITLES for c in CREWS.values())
 # Until a crew is pinned and enabled, every hour keeps the original seven.
 with patch.object(module,"NEW_CREWS_FROM",stamp("2099-01-01T00:00:00Z")):
  assert crew_desks(stamp("2026-12-27T19:00:00Z")) is DESKS
 with patch.object(module,"crew_ready",lambda name:False):
  assert crew_desks(stamp("2026-12-28T19:00:00Z")) is DESKS
 with patch.object(module,"NEW_CREWS_FROM",stamp("2026-01-01T00:00:00Z")),patch.object(module,"crew_ready",lambda name:True):
  assert crew_desks(stamp("2026-12-27T19:00:00Z")) is EVENING and crew_desks(stamp("2026-12-28T03:00:00Z")) is OVERNIGHT
  assert crew_desks(stamp("2026-12-27T16:00:00Z")) is DESKS
 # Real pins: 1 PM CT today is the Afternoon Crew and 8 PM CT the Overnight Crew,
 # with every approved portrait read from this repo (no website request).
 def no_site(*a,**k):raise AssertionError("website must not be needed for approved crew portraits")
 with patch.object(module,"get",no_site):
  assert crew_for(stamp("2026-12-27T19:00:00Z"))=="evening" and crew_live("evening")
  assert crew_for(stamp("2026-12-28T02:00:00Z"))=="overnight" and crew_live("overnight")
 # A portrait that does not match its pinned hash falls back to the website, and a
 # failed website check holds the crew so the Morning Crew keeps the hour.
 with patch.object(module,"get",no_site),patch.object(module,"OVERNIGHT",[d[:5]+("0"*40,) for d in OVERNIGHT]),patch.dict(module.CREWS,{"overnight":[d[:5]+("0"*40,) for d in OVERNIGHT]}):
  assert not crew_live("overnight")
 assert routine_pace_factor("maya-brooks",False,66,3)==routine_pace_factor("ava-hart",False,66,3)
 assert routine_pace_factor("rachel-thorne",True,90,3)==1 and routine_pace_factor("owen-bayliss",False,90,3)==1
 assert delivery_speed("victor-banks")==1.0
 assert pronunciation("Demand a recount. Recounting the votes.")=="Demand a ree-count. ree-counting the votes."
 assert pronunciation("Tucson, Arizona; Tuscon; Santa Fe, New Mexico.")=="Too-sahn, Arizona; Too-sahn; Santa Fay, New Mexico."
 assert pronunciation("Visit weather.gov or weather dot gov.")=="Visit weather dot guv or weather dot guv."
 assert pronunciation("Rain / snow; rain and/or snow.")=="Rain, snow; rain or snow."
 assert pronunciation("24/7. Wind at 10 m/s.")=="twenty-four seven. Wind at 10 meters per second."
 assert pronunciation("Elena Frost")=="Elena Frost"
 for level in (.06,.12,.25,.5):
  bed_level=narration_bed_target(level)
  assert .005<bed_level<=level*.18 and bed_level<=.045
 assert narration_bed_target(.25)>=.025
 assert approved_logo_bytes().startswith(b"RIFF"),"Missing original SWC branding"
 instant=stamp("2026-12-16T18:00:00Z")
 assert p_label(instant)=="12 PM CST" and p_label(stamp("2026-07-01T18:00:00Z"))=="1 PM CDT"
 assert set(CITIES)<=CITY_ZONE.keys()
 for city,tag in [("Chicago","CST"),("Denver","MST"),("New York","EST"),("Seattle","PST"),("Tokyo","JST"),("London","GMT"),("Sydney","AEDT")]:
  assert local_stamp(instant,city).endswith(tag)
 row=dict(event="High Wind Warning",area="Los Angeles, CA",end=instant.isoformat(),zones=alert_zones(dict(geocode={"UGC":["CAZ001"]})))
 assert "Pacific Standard Time" in alert_words([row]) and "Central" not in alert_words([row])
 assert warning_label(row)=="Dec 16 10:00 AM PST"
 row["zones"]=alert_zones(dict(headline="Until 1 PM EST / noon CST"))
 assert warning_label(row)=="Dec 16 1:00 PM EST / Dec 16 12:00 PM CST"
 assert "Central Standard Time" in warning_expiry(row) and "Eastern Standard Time" in warning_expiry(row)
 assert warning_label(dict(end="2026-12-16T11:00:00-07:00")).endswith("11:00 AM UTC-07:00")
 assert "products" not in alert_words([dict(event="High Wind Warning",area="Los Angeles, CA",end="2026-12-12T23:00:00Z")])
 with tempfile.TemporaryDirectory() as d:
  p=pl.Path(d);air=dt.datetime(2026,12,12,10,tzinfo=U)
  assert requested_plan(p,air,air+dt.timedelta(minutes=2))["eligible"]
  assert not requested_plan(p,air,air+dt.timedelta(minutes=9))["eligible"]
  assert requested_plan(p,air,air-dt.timedelta(minutes=12))["eligible"]
  assert requested_plan(p,air,air-dt.timedelta(minutes=20))["eligible"]
  assert not requested_plan(p,air,air-dt.timedelta(minutes=20,seconds=1))["eligible"]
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
  pop=x.get("probabilityOfPrecipitation")
  chance=pop.get("value") if isinstance(pop,dict) else None
  chance=chance if type(chance) in (int,float) and 0<=chance<=100 else None
  rows.append(dict(chance=chance,period=safe(x["name"]),temp=x["temperature"],conditions=safe(x["shortForecast"]),start=x["startTime"],end=x["endTime"],day=x["isDaytime"],detail=safe(x["detailedForecast"],3000),wind=safe(x["windDirection"]+" "+x["windSpeed"])))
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
def active_alert_feed():
 from urllib.error import HTTPError,URLError
 import time
 for attempt in range(3):
  try:return get("https://api.weather.gov/alerts/active?status=actual",12000000,60)
  except HTTPError as exc:
   if exc.code not in (429,500,502,503,504) or attempt==2:raise
  except (URLError,TimeoutError):
   if attempt==2:raise
  time.sleep(2*(attempt+1))
def alerts():
 j=active_alert_feed()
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
  rows.append(dict(event=safe(e),area=safe(area,500),end=end.isoformat(),zones=alert_zones(p),id=p["id"],priority=priority))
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
 return "Here are some of the weather alerts we're watching across the country. "+" ".join(f"A {x['event'].lower()} is in effect for areas including {spoken_geo(x['area'].split(';')[0].strip())}. It is scheduled to expire {warning_expiry(x)}." for x in rows[:3])+" If you're in an affected area, check the latest instructions from your local weather office at weather dot gov. Other warnings, watches and advisories may also be in effect."
DIRECTIONS={"N":"north","NE":"northeast","E":"east","SE":"southeast","S":"south","SW":"southwest","W":"west","NW":"northwest","NNE":"north northeast","ENE":"east northeast","ESE":"east southeast","SSE":"south southeast","SSW":"south southwest","WSW":"west southwest","WNW":"west northwest","NNW":"north northwest"}
def detailed_words(p):
 text=words(p)
 if p.get("wind"):
  direction,_,speed=p["wind"].partition(" ")
  if direction.lower()=="calm":text+=" The wind should stay calm."
  else:text+=" The wind will be coming from the "+DIRECTIONS.get(direction,direction.lower())+" at "+re.sub(r"\bmph\b","miles per hour",speed,flags=re.I)+"."
 return text
def routine_detailed_words(p):
 # Retain the forecast sentence (also the drama cue anchor), each
 # wind direction, speed and unit; eliminate connective prose only.
 text=words(p)
 if p.get("wind"):
  direction,_,speed=p["wind"].partition(" ")
  if direction.lower()=="calm":text+=" Winds should stay calm."
  else:text+=" Expect "+DIRECTIONS.get(direction,direction.lower())+" winds at "+re.sub(r"\bmph\b","miles per hour",speed,flags=re.I)+"."
 return text
def short_line(p):
 return f"{p['period']}: {p['temp']} F | {p['conditions']}"
def spoken_geo(s):
 states={"AL":"Alabama","AK":"Alaska","AZ":"Arizona","AR":"Arkansas","CA":"California","CO":"Colorado","CT":"Connecticut","DE":"Delaware","FL":"Florida","GA":"Georgia","HI":"Hawaii","ID":"Idaho","IL":"Illinois","IN":"Indiana","IA":"Iowa","KS":"Kansas","KY":"Kentucky","LA":"Louisiana","ME":"Maine","MD":"Maryland","MA":"Massachusetts","MI":"Michigan","MN":"Minnesota","MS":"Mississippi","MO":"Missouri","MT":"Montana","NE":"Nebraska","NV":"Nevada","NH":"New Hampshire","NJ":"New Jersey","NM":"New Mexico","NY":"New York","NC":"North Carolina","ND":"North Dakota","OH":"Ohio","OK":"Oklahoma","OR":"Oregon","PA":"Pennsylvania","RI":"Rhode Island","SC":"South Carolina","SD":"South Dakota","TN":"Tennessee","TX":"Texas","UT":"Utah","VT":"Vermont","VA":"Virginia","WA":"Washington","WV":"West Virginia","WI":"Wisconsin","WY":"Wyoming","DC":"District of Columbia"}
 s=re.sub(r"(?i)\b(\d+(?:\.\d+)?)\s*NM\b",r"\1 nautical miles",s)
 return re.sub(r",\s*([A-Z]{2})(?=\s*(?:[;,]|$))",lambda m:", "+states.get(m[1],m[1]),s)
# Weather-specific physical props for factual-weather comedy.
DRAMA = {
  "snow": [
    "The Snow Devil has put the sky through a paper shredder, and your windshield is apparently the filing cabinet.",
    "The Snow Devil is redecorating again; naturally, her entire color palette is white.",
    "The Snow Devil has opened a confetti factory, but apparently nobody told her the party was indoors.",
    "The Snow Devil is sprinkling her signature topping over town as if the neighborhood ordered a gigantic powdered doughnut.",
    "The Snow Devil has turned the clouds into a snow globe and refuses to return the globe to the shelf.",
    "The Snow Devil has sent the sky a memo marked white only, and this time the clouds actually read the memo.",
    "The Snow Devil has declared herself chairwoman of the flurry committee, and she is taking the word flurry very literally.",
    "The Snow Devil has hired the clouds as a feather pillow factory, and one of the pillows has sprung a leak.",
    "The Snow Devil apparently believes every rooftop needs a winter filter; the rest of us did not approve her decorating budget.",
    "The Snow Devil's idea of a light dusting would make a baker question her measuring spoons.",
    "The Snow Devil has turned the atmosphere into her personal snow-making machine, and the off switch is not accepting complaints.",
    "The Snow Devil has brought her own special effects to today's forecast, with absolutely no need for a Hollywood snow machine.",
    "The Snow Devil has issued a very elaborate invitation to her flurry festival, and the clouds have RSVP'd.",
    "The Snow Devil put the clouds in charge of the snow machine; apparently her production company has an unlimited special-effects budget.",
    "The Snow Devil has hired an army of tiny flakes, and not one tiny recruit knows how to form a straight line.",
    "The Snow Devil has put the sky in festive mode, despite the neighborhood's failure to request decorations.",
    "The Snow Devil seems to believe the entire sky is a snow globe that she can shake whenever she likes.",
    "The Snow Devil is hosting a cloud-based craft fair, and every craft is a rather tiny snowflake."
  ],
  "rain": [
    "The Rain Duchess has mistaken the atmosphere for a shower stall, and the ceiling is doing all the work.",
    "The Rain Duchess is apparently paying the clouds by the drop, because nobody seems interested in closing the faucet.",
    "The umbrellas have finally found employment in the Rain Duchess's outdoor office.",
    "The Rain Duchess has booked a drum solo on the rooftops, with windshield wipers on percussion.",
    "The Rain Duchess has turned the sky into a sprinkler system with a remarkably ambitious service area.",
    "The Rain Duchess has given the clouds one job: see how many umbrellas they can open.",
    "The ducks are reviewing the Rain Duchess's performance, and their assessment is considerably more positive than ours.",
    "The Rain Duchess apparently thought the entire neighborhood needed a complimentary rinse.",
    "The Rain Duchess has opened a much larger water park than anybody requested, and admission is regrettably automatic.",
    "The Rain Duchess has given windshield wipers a comeback tour; at least someone benefits from this weather.",
    "The clouds have apparently forgotten that a watering can is supposed to have a handle and an off switch.",
    "The Rain Duchess is in charge of today's sky soundtrack, and every drop is auditioning for the percussion section.",
    "The Rain Duchess is apparently conducting an orchestra composed exclusively of raindrops.",
    "The Rain Duchess has promoted the umbrella from closet resident to field correspondent.",
    "The Rain Duchess has put the sky on rinse mode, bypassing the dry cycle entirely.",
    "The Rain Duchess apparently ordered a water feature and forgot to specify that it should be confined to a fountain.",
    "The Rain Duchess is hosting a very wet garden party that has no indoor venue.",
    "The raincoat has never felt more professionally relevant, thanks to the Rain Duchess."
  ],
  "sun": [
    "Lady Sunshine has acquired the entire lighting budget, and the clouds have been left with the receipt.",
    "Lady Sunshine is running the outdoor lighting department today, and she certainly did not spring for a dimmer switch.",
    "Lady Sunshine has confiscated the clouds' backstage passes and the sky looks rather pleased with the decision.",
    "Lady Sunshine's publicity department calls this a bright idea; for once, the name actually fits.",
    "Lady Sunshine has given every shadow in town a very demanding assignment.",
    "The solar panels are beside themselves with excitement; Lady Sunshine is their favorite colleague.",
    "Lady Sunshine has turned the sky into a giant spotlight, and the rest of us have become the set.",
    "Lady Sunshine is apparently auditioning for the job of world's largest desk lamp.",
    "Lady Sunshine has taken the sky off its gray setting and given the windows their favorite view.",
    "Lady Sunshine has made the clouds submit a very short resignation letter.",
    "The sky has gone from weather studio to photography studio, courtesy of Lady Sunshine.",
    "Lady Sunshine has commandeered the biggest lightbulb in the solar system, and no one is offering to change it.",
    "Lady Sunshine has run the clouds out of the lighting booth and is managing the show personally.",
    "Lady Sunshine has opened the curtains on the biggest theater imaginable.",
    "The sun is making the studio lighting budget look extraordinarily modest.",
    "Lady Sunshine's lighting demonstration has a viewing area measured in miles.",
    "Lady Sunshine has announced a remarkably successful audition for the role of sky illuminator.",
    "Lady Sunshine has put the blue sky on display like a very expensive backdrop."
  ],
  "cloud": [
    "The sky's interior decorator has selected gray, gray, and what appears to be a slightly more expensive gray.",
    "The clouds have pulled the world's largest window shade down over town.",
    "The sky is dressed like an office printer that ran out of colored ink.",
    "The cloud cover looks as if someone wrapped the entire sky in a gigantic gray blanket.",
    "The clouds have scheduled a staff meeting, and apparently the sunlight was not invited.",
    "The sky has adopted the aesthetic of an unfinished pencil sketch.",
    "Lady Sunshine was supposed to handle lighting today, but the clouds have commandeered the switchboard.",
    "The clouds are doing their best impression of a ceiling, an impressively unnecessary ceiling.",
    "The sky has gone with the minimalist gray collection; apparently the designer was afraid of color.",
    "Lady Sunshine's lighting crew is working behind a very large curtain today.",
    "The clouds have installed the world's least exciting skylight.",
    "The sky looks like it ordered a monochrome paint job and accidentally selected every shade of gray.",
    "The clouds have covered the sky with a ceiling apparently designed by a committee of gray paint enthusiasts.",
    "The sky has a serious case of office-ceiling chic.",
    "The clouds are presenting their enormously ambitious interpretation of a window blind.",
    "The cloud cover is the meteorological equivalent of switching a television to grayscale.",
    "The sky's color department is apparently out of every paint but gray.",
    "The clouds have hired a designer who thinks a gray duvet is a universal decorating solution."
  ],
  "mixed": [
    "Lady Sunshine and the clouds are sharing custody of the sky, and neither side seems ready to sign the final paperwork.",
    "Lady Sunshine is taking the stage between cloud appearances like a weather variety show.",
    "The sky has settled on a patchwork design; apparently neither the blue nor the gray department could win the argument.",
    "Lady Sunshine is getting intermittent screen time while the clouds negotiate their contract.",
    "The sky is having an identity crisis: half lighting studio, half blanket fort.",
    "Lady Sunshine and the clouds are taking turns at the switch, without consulting the rest of us.",
    "The sky keeps auditioning for two different movie genres, sunny comedy and cloudy drama.",
    "The clouds keep strolling across Lady Sunshine's spotlight like extras who missed the rehearsal.",
    "Lady Sunshine has been assigned a shared office today, and the clouds keep occupying her window.",
    "The sky's lighting department is operating on a timeshare.",
    "Lady Sunshine has acquired some airtime, but the clouds are insisting on commercial breaks.",
    "Somebody set the sky to shuffle mode, and the clouds and sunshine are both on the playlist.",
    "The clouds are playing peekaboo with Lady Sunshine, at a scale that makes ordinary peekaboo look very low budget.",
    "The clouds and the sunshine have formed a coalition government, and the sky is their occasionally shared office.",
    "Lady Sunshine has a starring role with an unreasonable number of scene interruptions.",
    "The sky is running an alternating program of sunshine and cloud cameos.",
    "The clouds and Lady Sunshine have agreed to share the spotlight, though the agreement looks somewhat informal.",
    "The sky is presenting a joint exhibition from the blue-paint and cloud departments."
  ],
  "night": [
    "The sky has switched to the night shift, and the sun has finally stopped clocking overtime.",
    "The stars get the stage tonight, and the sun has been politely told to wait outside.",
    "The night sky has opened its own outdoor theater without spending a dollar on electric lights.",
    "The sky is wearing its nighttime outfit, which is considerably less blinding than its daytime one.",
    "The moon and stars have the night shift while the sun goes to work on the other side of the planet.",
    "The atmosphere has switched off the daytime spotlight, and the stars are prepared to take the credit.",
    "The stars have been given a much larger stage than the weather studio could ever afford.",
    "The sky has changed from a daylight broadcast to its late-night edition.",
    "The night sky has no need for an extravagant lighting budget, which is wonderful news for imaginary accountants.",
    "The sun has clocked out locally; the stars are taking over the night desk.",
    "The sky has traded the daytime spotlight for its own collection of tiny lights.",
    "The daytime sky has surrendered the studio keys to the night crew.",
    "The night sky has switched to a lighting budget consisting largely of distant stars.",
    "The stars are opening the night shift with a very subtle light show.",
    "The night crew has taken its positions in a studio with a rather impressive ceiling.",
    "The clear night sky is showing off its astronomy credentials.",
    "The sun's workday is taking place elsewhere, leaving the local sky to the stars.",
    "The night's clear sky gives the stars an unusually large stage to themselves."
  ],
  "cold": [
    "The coat has been promoted from closet decoration to a full-time employee.",
    "The thermostat and the heating bill are about to have a very uncomfortable performance review.",
    "The outside air is trying its best to convince everybody that an extra layer is a fabulous investment.",
    "The temperature is making the wardrobe's sweater department look like the most successful division of the company.",
    "The couch has launched an aggressive marketing campaign on behalf of blankets.",
    "The jacket has gone from optional accessory to the most persuasive item in the house.",
    "The air has the personality of a refrigerator, and it is not even offering free snacks.",
    "The warm socks would like to remind management that they are currently doing important work.",
    "The heating system is being asked to justify its existence, and it has a pretty convincing case.",
    "The extra blanket is suddenly looking less like clutter and more like a brilliant business acquisition.",
    "The thermostat is giving the sweater industry a very convincing sales pitch.",
    "The outdoor air has submitted an application to join the refrigeration department.",
    "The temperature has called in the winter clothing department, and they are thrilled to finally be consulted.",
    "The thermostat is suddenly the most popular appliance in the building.",
    "The cold air is staging a promotional campaign for thick sweaters without paying the sweater companies a cent.",
    "The jacket has renewed its contract, with a very favorable performance bonus.",
    "The sock drawer is making a compelling case for organizational funding.",
    "The blanket would like to be recognized for exceptional service during this temperature forecast."
  ],
  "mild": [
    "The thermometer has wandered into the fifties and is acting as if it just received a promotion from the winter department.",
    "The thermometer is negotiating a compromise between the winter coat and the short-sleeve shirt, and neither is declaring victory yet.",
    "The jacket is lobbying for part-time status while the shorts department waits for a better offer.",
    "The weather has turned the closet into a debate stage where the sweaters are still leading the polls.",
    "The thermometer has reached the stage where deciding what to wear is more complicated than the forecast.",
    "The heating bill and the jacket are both hoping this little break becomes a permanent arrangement.",
    "The thermometer has scheduled a meeting between the sweater and the spring jacket, and nobody brought a firm wardrobe decision.",
    "The temperature has given the heavy-coat department a chance to catch its breath without promising summer.",
    "The wardrobe committee's recommendation today appears to be a jacket with an exit strategy.",
    "The thermometer is doing its best Goldilocks impression, without quite handing the victory to summer.",
    "The heavier coat is checking whether the lighter jacket can handle the assignment.",
    "The thermostat is enjoying a little less drama, though the closet is still demanding a meeting.",
    "The thermometer is holding a moderate press conference, which will undoubtedly disappoint the weather villains.",
    "The jacket is cautiously optimistic about its shift, but the coat refuses to leave the premises.",
    "The thermostat would like to thank the thermometer for making its job slightly less dramatic.",
    "The forecast has the wardrobe department negotiating a sensible compromise for once.",
    "The thermometer is neither auditioning for a freezer nor applying to become an oven; the closet is delighted.",
    "The temperature is treating the heavier winter wardrobe to an unofficial coffee break."
  ],
  "heat": [
    "The Heat Tyrant has the thermometer auditioning for the role of an oven dial.",
    "The ice cubes are requesting a shorter commute from the freezer to the glass.",
    "The Heat Tyrant has made the shade the most valuable piece of real estate in the neighborhood.",
    "The fan has been promoted to executive management, and nobody is questioning its qualifications.",
    "The lemonade stand is forecasting a remarkably promising business day.",
    "The Heat Tyrant has given the popsicles a very strict time limit on their outdoor appearances.",
    "The air conditioner is receiving a level of appreciation usually reserved for national heroes.",
    "The thermometer is making the shade look like a luxury resort with absolutely no admission fee.",
    "The Heat Tyrant has declared the cool side of the pillow an exceptionally desirable vacation destination.",
    "The ice cream has submitted a very urgent request to stay indoors.",
    "The shade trees are apparently the neighborhood's most exclusive real-estate agents.",
    "The electric fan would like its own dressing room after today's performance.",
    "The Heat Tyrant is making every ice cube's career prospects look alarmingly short.",
    "The shade is becoming the neighborhood's favorite subscription service, with the welcome benefit that trees do not send invoices.",
    "The air conditioner is being nominated for employee of the day.",
    "The forecast has the fan doing its very best impression of an indispensable corporate executive.",
    "The lemonade industry is taking the thermometer's announcement as excellent news.",
    "The Heat Tyrant has made the ice cube tray request hazard pay from the freezer."
  ],
  "wind": [
    "The Wind Lord has put the trees through a choreography rehearsal with no music budget.",
    "The Wind Lord has introduced a free outdoor hairstyle, and unfortunately it comes in only one configuration.",
    "The flags are giving the Wind Lord a standing ovation; they have been waving for the entire performance.",
    "The Wind Lord has turned walking into an argument with the atmosphere.",
    "The trees are trying to conduct an orchestra, but the Wind Lord refuses to let anybody set the tempo.",
    "The Wind Lord has given every loose strand of hair its own direction and apparently no manager.",
    "The outdoor flags are acting like they just received a standing assignment from the Wind Lord.",
    "The Wind Lord has scheduled an audition for every jacket zipper in the neighborhood.",
    "The trees are practicing a rather enthusiastic dance routine, compliments of the Wind Lord.",
    "The Wind Lord is apparently testing whether everybody remembered to secure their hats.",
    "The breeze is running the neighborhood's hair salon, and the Wind Lord takes absolutely no appointments.",
    "The Wind Lord has turned the flags into an extraordinarily enthusiastic cheering section.",
    "The Wind Lord has designed an outdoor hair dryer with an exceptionally large power source.",
    "The flags have become the Wind Lord's unofficial weather-reporting team.",
    "The Wind Lord has given the leaves a far more elaborate dance lesson than they signed up for.",
    "The Wind Lord is running an open-air orchestra and the trees are supplying all of the instruments.",
    "The trees have scheduled an impromptu performance in the breeze, though the choreography remains a little questionable.",
    "The Wind Lord has apparently confused the outdoor air with an enthusiastically operated fan."
  ],
  "snow_chance": [
    "The Snow Devil has applied for a flurry permit, but the clouds have not issued final approval.",
    "The Snow Devil is threatening a cameo, though the sky has not confirmed her booking.",
    "The Snow Devil has reserved a tentative seat on the weather schedule; the forecast is still deciding whether she gets to use the seat.",
    "The Snow Devil's flurry factory is on standby, not in guaranteed production.",
    "The Snow Devil is lobbying for a sprinkle of flakes, but her proposal is still awaiting a decision from the atmosphere.",
    "The Snow Devil's invitation to the clouds comes with a rather important word: maybe.",
    "The Snow Devil has put a possible flurry on her agenda; the sky has not signed off on the plan.",
    "The Snow Devil may be trying out her snow machine, but nobody has promised a full performance.",
    "The Snow Devil is advertising a potential guest appearance, subject to the clouds actually cooperating.",
    "The Snow Devil has requested a small winter cameo, and her request is marked pending.",
    "The Snow Devil's snowflake delivery has a tentative tracking number rather than a guaranteed arrival.",
    "The Snow Devil has entered a possible snow scene in her production schedule, but the director is still waiting on the weather."
  ],
  "rain_chance": [
    "The Rain Duchess has placed a rain shower on her tentative calendar; the umbrella may or may not get an assignment.",
    "The Rain Duchess is negotiating with the clouds, but no one has signed a contract guaranteeing rain.",
    "The umbrella is standing by for a possible call from the Rain Duchess.",
    "The Rain Duchess has penciled in a possible performance on the rooftops; the pencil is an important detail.",
    "The windshield wipers are on call rather than officially working a shift.",
    "The Rain Duchess is trying to book a guest appearance, but the forecast has not confirmed the reservation.",
    "The raincoat is rehearsing for a possible supporting role, pending an actual shower.",
    "The ducks are hoping the rain chance pans out, though their lobbying does not influence the atmosphere.",
    "The Rain Duchess has proposed a possible rooftop drum solo, with no guarantee of a curtain call.",
    "The Rain Duchess is threatening to interrupt the dry weather, but the show has not been confirmed.",
    "The sky has made a tentative sprinkler reservation, with the outcome still up to the clouds.",
    "The Rain Duchess has a possible shower in her plans, and the umbrellas are awaiting the official forecast."
  ]
}
def weather_kind(p):
    """Return only a category substantiated by this exact period.
    Mixed precipitation, conditional forecasts and ambiguous text get no joke.
    Temperatures are Fahrenheit. A cold period is not a snow forecast.
    """
    condition = " ".join(str(p.get("conditions", "")).lower().split())
    temp = p.get("temp", p.get("temperature"))
    day = p.get("day")
    raw_wind = str(p.get("wind", ""))
    if not isinstance(temp, (int, float)) or not 15 <= temp <= 90 or not isinstance(day, bool):
        return None
    if not re.fullmatch(r"(?:calm|(?:(?:[NSEW]{1,3}|variable) )?\d+(?: to \d+)? mph)", raw_wind, re.I):
        return None
    speed = max([int(n) for n in re.findall(r"\d+", raw_wind)] or [0])
    if speed >= 20 or re.search(r"heavy|thunder|storm|freez|ice|fog|sleet|blizzard|flood|hail|smoke|dust|haze|frost|squall|danger|severe|gust|blowing|windy|chance|likely|possible|then|mixed|wintry", condition):
        return None
    if re.search(r"accumulat|warning|advisory|watch|gust|hazard|heavy|thunder|ice|freez|frost|flood|danger|wind chill|blizzard", str(p.get("detail", "")), re.I):
        return None
    if condition in ("snow", "light snow", "flurries", "snow showers", "light snow showers"):
        return "snow" if temp <= 36 and speed < 20 else None
    if condition in ("rain", "light rain", "rain showers", "light rain showers", "showers", "drizzle", "light drizzle"):
        return "rain" if temp > 36 and speed < 20 else None
    clear = condition in ("sunny", "mostly sunny", "clear", "mostly clear")
    mixed = condition in ("partly sunny", "partly cloudy")
    cloudy = condition in ("cloudy", "mostly cloudy", "overcast")
    if not (clear or mixed or cloudy):
        return None
    if speed >= 15:
        return "wind"
    if temp <= 34:
        return "cold"
    if day and temp >= 85:
        return "heat"
    if 50 <= temp <= 59:
        return "mild"
    if cloudy:
        return "cloud"
    if mixed:
        return "mixed" if day else None
    if day and clear:
        return "sun"
    if not day and condition == "clear":
        return "night"
    return None

# Canonical character identity: the Snow Devil is female (she/her/hers).
# In Snow Devil copy, avoid ambiguous masculine or non-person pronouns:
# rewrite with an explicit noun if referring to someone/something else.
_SNOW_NAME=re.compile(r"\bsnow[\s-]+devil\b",re.I)
_SNOW_WRONG=re.compile(r"\b(?:he|him|his|himself|it|its|itself|they|them|their|theirs|themselves|male|man|boy)\b",re.I)
def validate_snow_text(text,context=False):
 if (context or _SNOW_NAME.search(text)) and _SNOW_WRONG.search(text):
  raise ValueError("Snow Devil editorial identity violation: "+text)
def validate_snow_edition(edition):
 validate_weather_edition(edition)
 for report in edition["reports"]:
  for field in ("intro","script","title"):
   if report.get(field):validate_snow_text(report[field])
  for line in report.get("lines",[]):validate_snow_text(line)
  for bit in [*report.get("dramas",[]),report.get("drama")]:
   if bit:
    context=bit.get("name")=="Snow Devil" or bit.get("asset")=="snow"
    for field in ("text","headline","anchor"):
     if bit.get(field):validate_snow_text(bit[field],context and field=="text")
def test_snow_identity():
 validate_snow_text("The Snow Devil thinks she owns winter; her crown is hers.")
 for sample in ("The Snow Devil thinks he owns winter.","The Snow Devil has a claim on his empire.","The Snow Devil calls himself king.","The Snow Devil is a man.","The Snow Devil says it owns winter.","He owns winter."):
  try:validate_snow_text(sample,True)
  except ValueError:pass
  else:raise AssertionError("Accepted misgendering: "+sample)
 validate_snow_text("Grant Mercer said he expects sunshine.")

def period_kind(q):
    """Only explicit conditions for the attached forecast period can select a character."""
    condition = " ".join(str(q.get("conditions", "")).lower().split())
    detail = str(q.get("detail", ""))
    temp = q.get("temp")
    wind = str(q.get("wind", ""))
    # Preserve the narrowly audited ordinary low-snow case, not warnings or dangerous accumulation.
    if re.search(r"\bsnow\b|\bflurries\b", condition):
        detail = re.sub(r"\b(?:new )?snow accumulation of less than (?:half an|a half) inch possible\b\.?|\blittle or no snow accumulation expected\b\.?", "", detail, flags=re.I)
    if not isinstance(temp, (int,float)) or not 15 <= temp <= 90 or not isinstance(q.get("day"),bool):
        return None
    if not re.fullmatch(r"(?:calm|(?:(?:[NSEW]{1,3}|variable) )?\d+(?: to \d+)? mph)", wind, re.I):
        return None
    if max([int(x) for x in re.findall(r"\d+", wind)] or [0]) >= 20:
        return None
    if re.search(r"heavy|thunder|storm|freez|ice|fog|sleet|blizzard|flood|hail|smoke|dust|haze|frost|squall|danger|severe|gust|blowing|windy|accumulat|advisory|warning|watch|wind chill", condition+" "+detail, re.I):
        return None
    # A chance of snow can only use explicitly conditional jokes, at a plausible temperature.
    snow_chance = re.fullmatch(r"(?:(?:mostly cloudy|partly cloudy|cloudy|mostly sunny|partly sunny|sunny|clear) then )?(?:(?:slight chance|chance) (?:of )?(?:light )?(?:snow(?: showers)?|flurries)|(?:light )?(?:snow(?: showers)?|flurries) likely)", condition)
    if snow_chance:
        return "snow_chance" if temp <= 36 else None
    rain_chance = re.fullmatch(r"(?:(?:slight chance|chance) (?:of )?(?:light )?(?:rain(?: showers)?|showers|drizzle)|(?:light )?(?:rain(?: showers)?|showers|drizzle) likely)", condition)
    if rain_chance:
        return "rain_chance" if temp > 36 else None
    return weather_kind(dict(q,detail=detail))

NAMES = {"snow":"Snow Devil", "snow_chance":"Snow Devil", "rain":"Rain Duchess", "rain_chance":"Rain Duchess", "sun":"Lady Sunshine", "cloud":"Cloud cover", "mixed":"Sun and clouds", "night":"Clear night", "cold":"Cold air", "mild":"Mild temperatures", "heat":"Heat Tyrant", "wind":"Wind Lord"}
ART = {"snow":"snow", "snow_chance":"snow", "rain":"rain", "rain_chance":"rain", "sun":"sun", "heat":"heat", "wind":"wind"}
HEADLINES = {"snow":"SNOW DEVIL ATTACK PLANNED", "snow_chance":"SNOW DEVIL: POSSIBLE FLAKES", "rain":"RAIN DUCHESS MAKES HER MOVE", "rain_chance":"RAIN DUCHESS: POSSIBLE SHOWERS", "sun":"LADY SUNSHINE TRIUMPHS", "cloud":"CLOUDS TAKE OVER THE SKY", "mixed":"SUN AND CLOUDS SHARE THE SKY", "night":"CLEAR SKIES TONIGHT", "cold":"COLD AIR TAKES THE STAGE", "mild":"TEMPERATURES IN THE FIFTIES", "heat":"THE HEAT TYRANT TAKES THE STAGE", "wind":"THE WIND LORD MAKES HIS MOVE"}
DRAMA_SLOTS_PER_HOUR=32

def drama_line(kind,air,cue):
    bank=DRAMA[kind]
    hour=int(air.timestamp()//3600)
    index=(hour*5+hour//24+cue)%len(bank)
    text=bank[index]
    validate_snow_text(text,kind in ("snow","snow_chance"))
    return text,f"v3:{kind}:{index}"

def drama(city,periods,air,desk,turn=0):
    if desk==5 or not city.get("comedyClear") or not periods:
        return None
    q=periods[-1]
    kind=period_kind(q)
    if not kind:
        return None
    text,_=drama_line(kind,air,turn)
    chance=q.get("chance")
    chance=round(chance) if kind in ("snow_chance","rain_chance") and type(chance) in (int,float) and 0<=chance<=100 else None
    headline=HEADLINES[kind]
    if chance is not None:
        headline=("SNOW DEVIL" if kind=="snow_chance" else "RAIN DUCHESS")+f": {chance}% CHANCE"
    return dict(name=NAMES[kind],asset=ART.get(kind),text=text,headline=headline,eotw=kind in ("snow","snow_chance"),kind=kind,chance=chance)

def drama_caption(art):
    if art.get("eotw") is True:
        return "HUNKER DOWN | "+art["headline"],"EOTW = END OF THE WORLD | SWC HUMOR",True
    return art.get("headline",art["name"].upper()),"",False

# More hyperbole (owner, Dec 27 2026), behind a switch: SWC_HYPE=1 or
# recovery-tools/hype.json {"enabled": true}. One extra over-the-top line per
# eligible desk, on top of the condition-matched drama deck. Same safety gates
# as the drama deck, never weaker: no line on the alerts desk (5), the world
# desk (4), the tropical desk while NHC reports storms, any city with an active
# NWS alert at its point (comedyClear False), or any period whose text has
# hazard words (warning, advisory, watch, gusts, ice, heavy, blizzard...).
# Owner rule: severe weather alerts are always taken seriously, no joking.
HYPE = {
  "snow": [
    "Stevens Weather Center can confirm the Snow Devil is in full redecorating mode, and the decorating budget is apparently infinite.",
    "Snow shovels across the region are being called up to active duty, so please thank yours for the service.",
    "The bread and milk aisles are bracing for impact, which is the most dramatic thing a grocery store can do.",
    "Scientists are calling this the most flakes ever assembled in one sky, and by scientists we mean the whole SWC newsroom.",
    "The Snow Devil has filed a permit to turn every driveway into a skating rink, and the city never even saw the paperwork.",
    "If you hear a scream, that is just a windshield seeing the forecast.",
    "This is the kind of snow that makes a snowman call a real estate agent.",
    "Mittens, scarves and hats are now officially the hottest accessories in town, ironically.",
  ],
  "snow_chance": [
    "A few flakes might show up, and the Snow Devil wants everyone to act very surprised.",
    "There is a chance of snow, which means every school kid in the area is already wearing pajamas inside out.",
    "Maybe snow, maybe not, but your windshield scraper is stretching in the corner just in case.",
    "The Snow Devil has sent a save the date, so keep the boots by the door and the cocoa on standby.",
  ],
  "rain": [
    "The Rain Duchess has the whole sky on tap today, and the bar is open.",
    "Umbrellas everywhere are filing for overtime, and frankly, they have earned the raise.",
    "Puddles are holding auditions to become lakes, and some of them are very talented.",
    "Ducks have declared a regional holiday, so please give them the right of way.",
    "Your gutters are about to earn their entire paycheck in one afternoon.",
    "This is officially soggy sock weather, the least glamorous weather of all.",
  ],
  "rain_chance": [
    "There is a chance of showers, so bring the umbrella and let it feel needed.",
    "The Rain Duchess is checking her schedule, and you might be on it.",
    "Rain is possible, which is weather speak for keep your hair plans flexible.",
    "A shower could pop up, so this is not the day to debut the suede shoes.",
  ],
  "sun": [
    "Lady Sunshine is putting on an absolute show, and we are giving her a standing ovation from the studio.",
    "The sky is so blue it is practically showing off.",
    "Sunglasses are now mandatory equipment, along with an attitude of pure gratitude.",
    "Somewhere a weather villain is sulking, because this sky is spotless.",
    "This sunshine is so bright the shadows are asking for sunscreen.",
  ],
  "cloud": [
    "The clouds have moved in like they pay rent, and they brought all their furniture.",
    "The sky has gone full gray blanket today, cozy if you like that sort of thing.",
    "The sun is technically still up there, just behind about a mile of fluffy paperwork.",
    "It is a moody sky today, the kind that would write poetry if it could.",
  ],
  "mixed": [
    "Sun and clouds are sharing the sky today, and neither one is happy about the custody arrangement.",
    "The sun keeps playing peekaboo, and honestly it is winning.",
    "Half sunny, half cloudy, and one hundred percent dramatic.",
    "The clouds are photobombing the sunshine all day long.",
  ],
  "night": [
    "Clear skies tonight, so the stars are out and they are absolutely showing off.",
    "It is a crystal clear night, perfect for pointing at the sky and pretending you know the constellations.",
    "The moon has the whole stage tonight, with not a single cloud to heckle it.",
  ],
  "cold": [
    "It is cold enough out there to freeze a thought halfway through the sentence.",
    "Even the thermometer has asked for a blanket.",
    "This is the kind of cold that makes your car think twice about starting, and then think a third time.",
    "Penguins have reportedly started asking for directions to the area.",
    "Double the socks, triple the patience, and maybe quadruple the hot chocolate.",
    "The air outside has teeth today, so please dress like you mean it.",
    "It is so chilly that the ice cubes are moving here to retire.",
  ],
  "mild": [
    "Temperatures in the fifties, which is basically a heat wave if you ask a snowman.",
    "It is so pleasant out there that the weather villains have taken the day off to sulk.",
    "This is jacket optional weather, which is the weather version of a bonus day off.",
    "Mild air has arrived, and your heavy coat is feeling deeply underappreciated.",
  ],
  "heat": [
    "The Heat Tyrant has cranked the thermostat all the way up and hidden the remote.",
    "It is so warm the sidewalks are taking reservations for frying eggs.",
    "Ice cream trucks are revving their engines, and this is not a drill.",
    "Shade is now the most valuable real estate in town.",
  ],
  "wind": [
    "The wind has opinions today, and it is sharing every single one of them.",
    "Hold onto your hat, and maybe your neighbor's hat too.",
    "Trash cans may be relocating without notice, so keep an eye on yours.",
    "Hair styling is not recommended today, the breeze has other plans for it.",
  ],
}
HYPE_HAZARD=re.compile(r"warning|advisory|watch|emergency|hazard|danger|severe|gust|heavy|thunder|ice|icy|freez|blizzard|flood|hail|tornado|hurricane|tropical|wind chill|squall|smoke|accumulat",re.I)
HYPE_CLOSINGS=(" Check again before heading out."," Check again before making plans."," Check back as the outlook changes."," These are selected cities"," This is a land forecast")

def hype_enabled():
    if os.getenv("SWC_HYPE")=="1":return True
    try:return json.loads((pl.Path(__file__).resolve().parent/"hype.json").read_text()).get("enabled") is True
    except (OSError,ValueError):return False

def hype_for(index,air,city=None,periods=None,national=None,cue=0):
    """One extra hyperbole line for an eligible desk, or None. Safety first."""
    if index in (4,5):return None
    if national is not None:
        if not national or not all(s.get("comedyClear") is True for s in national):return None
        candidates=[s["periods"][0] for s in national if s.get("periods")]
    else:
        if not city or city.get("comedyClear") is not True or not periods:return None
        candidates=[periods[0]]
    for q in candidates:
        if HYPE_HAZARD.search(str(q.get("conditions",""))+" "+str(q.get("detail",""))):return None
    kind=next((k for k in (period_kind(q) for q in candidates) if k),None)
    if not kind:return None
    bank=HYPE[kind]
    hour=int(air.timestamp()//3600)
    i=(hour*7+index*3+cue)%len(bank)
    text=bank[i]
    validate_snow_text(text,kind in ("snow","snow_chance"))
    return dict(kind=kind,id=f"h1:{kind}:{i}",text=text)

def with_hype(script,bit):
    if not bit:return script
    for marker in HYPE_CLOSINGS:
        k=script.find(marker)
        if k>=0:return script[:k]+" "+bit["text"]+script[k:]
    return script+" "+bit["text"]

def edition_hype(reports_args,air):
    """Assign hype lines across an edition without repeating a line."""
    used=set();out=[]
    for index,city,periods,national in reports_args:
        bit=None
        for cue in range(4):
            b=hype_for(index,air,city,periods,national,cue)
            if b is None:break
            if b["id"] not in used:
                bit=b;used.add(b["id"]);break
        out.append(bit)
    return out

def editorial_dramas(index,air,city=None,periods=None,national=None):
    # International model points do not establish local warning status.
    if index in (4,5):
        return []
    choices=[(s,s["periods"][:1]) for s in national] if national is not None else [(city,periods or [])] if city else []
    bits=[]
    for s,ps in choices:
        for q in ps:
            bit=drama(s,[q],air,index,len(bits))
            if bit:
                bits.append(dict(bit,anchor=("In "+s["city"]+", " if national is not None else "")+words(q)))
            if len(bits)>=2:
                return bits
    return bits

def editorial_drama(index,air,city=None,periods=None,national=None):
    bits=editorial_dramas(index,air,city,periods,national)
    return bits[0] if bits else None

def finalize_eotw_narration(reports,air):
    # Category-local counters prevent repetition within a single edition.
    counters={}
    snow_count=0
    used=set()
    for report in reports:
        for bit in report.get("dramas",[]):
            kind=bit["kind"]
            cue=counters.get(kind,0)
            counters[kind]=cue+1
            text,key=drama_line(kind,air,cue)
            assert key not in used,(kind,key)
            used.add(key)
            bit["dramaId"]=key
            if bit.get("eotw") is True:
                if snow_count==0:
                    text+=" E O T W means End of the World. That's SWC weather humor, not an official alert."
                snow_count+=1
            if bit.get("chance") is not None:
                text+=f" The official precipitation chance is {bit['chance']} percent."
            bit["text"]=text
        if report.get("dramas"):
            report["drama"]=report["dramas"][0]

def validate_weather_edition(edition):
    """Re-derive every joke and its exact forecast anchor before render/admission."""
    if not edition.get("airAt"):
        return
    air=stamp(edition["airAt"])
    if air < dt.datetime(2026,12,18,22,tzinfo=U):
        return  # Immutable historical captures retain their original evidence.
    if edition.get("editorialVersion")!="condition-matched-v3":
        raise ValueError("Obsolete forecast comedy deck: fresh capture required")
    p=edition["forecasts"]
    chosen=[p[x] for x in ("Dallas","Seattle","Miami","Denver","New York","Boston") if x in p]
    expected=[]
    city=p["Chicago"]
    expected.append(dict(dramas=editorial_dramas(0,air,city,city["periods"][:3])))
    for i,name,offset,count in [(1,"New York",1,4),(2,"Denver",3,4)]:
        city=p.get(name) or next(x for x in p.values() if x["city"]!="Chicago")
        expected.append(dict(dramas=editorial_dramas(i,air,city,city["periods"][offset:offset+count])))
    expected.append(dict(dramas=editorial_dramas(3,air,national=chosen)))
    expected.extend([dict(dramas=[]),dict(dramas=[])])
    city=p["Boston"]
    expected.append(dict(dramas=editorial_dramas(6,air,city if not edition["tropical"] else None,city["periods"][:3])))
    finalize_eotw_narration(expected,air)
    if edition.get("hype") is True:
        boston=p["Boston"]
        hype=edition_hype([(0,p["Chicago"],p["Chicago"]["periods"][:3],None)]+
            [(i,(p.get(name) or next(x for x in p.values() if x["city"]!="Chicago")),(p.get(name) or next(x for x in p.values() if x["city"]!="Chicago"))["periods"][offset:offset+count],None) for i,name,offset,count in [(1,"New York",1,4),(2,"Denver",3,4)]]+
            [(3,None,None,chosen),(4,None,None,None),(5,None,None,None),(6,boston if not edition["tropical"] else None,boston["periods"][:3],None)],air)
        for actual,bit in zip(edition["reports"],hype):
            if actual.get("hype")!=bit:
                raise ValueError("Hyperbole line does not match verified forecast period: "+actual["id"])
            if bit and (actual.get("serious") or bit["text"] not in actual["script"]):
                raise ValueError("Hyperbole line not allowed or not in narration: "+actual["id"])
    elif any(r.get("hype") for r in edition["reports"]):
        raise ValueError("Hyperbole line without the hyperbole switch")
    if len(edition["reports"])!=len(expected):
        raise ValueError("Incomplete forecast desks")
    for actual,wanted in zip(edition["reports"],expected):
        bits=wanted["dramas"]
        if actual.get("dramas",[])!=bits or actual.get("drama")!=(bits[0] if bits else None):
            raise ValueError("Editorial cue does not match verified forecast period: "+actual["id"])
        for bit in bits:
            if bit["anchor"] not in actual["script"]:
                raise ValueError("Commentary anchor absent from narration")

def test_hype(air):
    safe=dict(period="Sunday",temp=42,conditions="Partly Sunny",day=True,wind="W 5 mph",detail="Partly sunny, with a high near 42.")
    clear=dict(city="Chicago",comedyClear=True,periods=[safe])
    for kind,bank in HYPE.items():
        assert len(bank)>=3 and len(set(bank))==len(bank),kind
        for line in bank:
            validate_snow_text(line,kind in ("snow","snow_chance"))
            assert not re.search(r"\balert|warning|watch|advisory",line,re.I),line
            assert all(line not in d for d in DRAMA.values()),line
    assert hype_for(0,air,clear,[safe])["kind"]=="mixed"
    # Owner rule: severe weather alerts are always taken seriously.
    assert hype_for(5,air,clear,[safe]) is None
    assert hype_for(4,air,clear,[safe]) is None
    assert hype_for(6,air) is None
    assert hype_for(0,air,dict(clear,comedyClear=False),[safe]) is None
    for hazard in ("Winter Storm Warning in effect.","Gusts to 40 mph.","Wind chill values as low as -10.","Freezing rain.","Heavy snow.","Severe thunderstorms possible.","Flood watch."):
        assert hype_for(0,air,clear,[dict(safe,detail=safe["detail"]+" "+hazard)]) is None,hazard
    assert hype_for(0,air,clear,[dict(safe,conditions="Heavy Snow")]) is None
    assert hype_for(3,air,national=[clear,dict(clear,city="Miami",comedyClear=False)]) is None
    assert hype_for(3,air,national=[clear,dict(clear,city="Miami")])
    assert with_hype("A. Check again before heading out.",dict(text="Wow."))=="A. Wow. Check again before heading out."
    assert with_hype("A.",None)=="A."
    bits=edition_hype([(0,clear,[safe],None),(1,clear,[safe],None),(2,clear,[safe],None)],air)
    assert len({b["id"] for b in bits})==3

def test_drama_deck(air):
    lines=[line for bank in DRAMA.values() for line in bank]
    assert len(lines)>=204 and len(set(lines))==len(lines)
    for kind,bank in DRAMA.items():
        assert len({drama_line(kind,air,c)[0] for c in range(len(bank))})==len(bank)
        if kind not in ("snow","snow_chance"):
            assert all("Snow Devil" not in line for line in bank)
        else:
            for line in bank:
                validate_snow_text(line,True)
        reports=[dict(dramas=[dict(kind=kind,eotw=kind in ("snow","snow_chance")) for _ in range(2)]) for _ in range(6)]
        finalize_eotw_narration(reports,air)
        bits=[b for report in reports for b in report["dramas"]]
        assert len({b["dramaId"] for b in bits})==12
        assert sum("End of the World" in b["text"] for b in bits)==(1 if kind in ("snow","snow_chance") else 0)
    print("Verified 204 distinct authored weather-specific lines and edition-wide uniqueness")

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
  ski_future=ex.submit(point,ski_selection(air),air);ski=[]
  for f in cf.as_completed(fs):
   try:p[fs[f]]=f.result()
   except Exception as e:print("Point held",fs[f],type(e).__name__)
  a=select_for_air(aa.result(),max(t,air));w=ww.result();n=nn.result()
  try:ski=[ski_future.result()]
  except Exception as e:print("Mountain point held",type(e).__name__)
 assert len(p)>=5 and "Chicago" in p and "Boston" in p
 crew=crew_for(air)
 if crew!="morning" and not crew_live(crew):crew="morning"
 data=[];desks=CREWS[crew]
 hype_on=hype_enabled();hype_used=set()
 def report(i,lines,script,src,city=None,periods=None,national=None):
  d=desks[i];intro=f"I'm {d[1]} with Stevens Weather Center.";bits=editorial_dramas(i,air,city,periods,national)
  h=None
  if hype_on:
   for cue in range(4):
    hb=hype_for(i,air,city,periods,national,cue)
    if hb is None:break
    if hb["id"] not in hype_used:h=hb;hype_used.add(hb["id"]);break
   script=with_hype(script,h)
  data.append(dict(id=d[0],name=d[1],voice=d[2],lang=d[3],title=d[4],portrait=d[5],lines=lines,intro=intro,script=script,source=src,serious=i==5,drama=bits[0] if bits else None,dramas=bits,**({"hype":h} if hype_on else {})))
 c=p["Chicago"];v=c["periods"][:3]
 report(0,["Chicago"]+[short_line(q) for q in v]+["NWS issued "+local_stamp(stamp(c["issue"]),c["city"])],("Here's your updated "+spoken_time(air,CT)+" Central forecast, starting in Chicago. " if late else f"Let's start in Chicago with your {spoken_time(air,CT)} Central weather update. ")+ " ".join(routine_detailed_words(q) for q in v)+" Check again before heading out.","National Weather Service",c,v)
 for i,city,ind,count in [(1,"New York",1,4),(2,"Denver",3,4)]:
  c=p.get(city) or next(x for x in p.values() if x["city"]!="Chicago");v=c["periods"][ind:ind+count]
  assert len(v)>=3
  closing="Check again before making plans." if i==1 else "Check back as the outlook changes."
  report(i,[c["city"]]+[short_line(q) for q in v]+["NWS issued "+local_stamp(stamp(c["issue"]),c["city"])],"Let's head to "+c["city"]+". "+ " ".join(routine_detailed_words(q) for q in v)+" "+closing,"National Weather Service",c,v)
 chosen=[p[x] for x in ("Dallas","Seattle","Miami","Denver","New York","Boston") if x in p]
 assert len(chosen)>=3
 cold=min(chosen,key=lambda c:c["periods"][0]["temp"]);warm=max(chosen,key=lambda c:c["periods"][0]["temp"])
 comparison=f"Quite a contrast: {warm['city']} at {warm['periods'][0]['temp']} degrees, versus {cold['city']} at {cold['periods'][0]['temp']}."
 report(3,[f"{c['city']}: {c['periods'][0]['temp']} F | {c['periods'][0]['conditions']}" for c in chosen], "Across the country, "+ " ".join("In "+c["city"]+", "+words(c["periods"][0]) for c in chosen)+" "+comparison+" These are selected cities, and local conditions will vary.","National Weather Service; selected forecast points",national=chosen)
 # Leave the existing national line schema intact for historical validators.
 data[-1]["skiLines"]=[ski_line(c) for c in ski]
 if ski:data[-1]["script"]+=" "+ski_words(ski[0])+" Check local resort and avalanche reports."
 else:data[-1]["script"]+=" An official mountain weather forecast is temporarily unavailable."
 report(4,[f"{x['city']}: {x['temp']} F | {local_stamp(stamp(x['valid']),x['city'])}" for x in w],"Let's see what the forecast looks like around the world. "+ " ".join(world_words(x) for x in w)+" For the latest local conditions and warnings, check your local weather service.","MET Norway via SWC (CC BY 4.0)")
 top=a[:3]
 def area_first(x):return spoken_geo(x["area"].split(";")[0].strip())
 report(5,[line for x in top for line in (x["event"]+" | "+x["area"].split(";")[0].strip(),"Until "+warning_label(x))]+["Selected active alerts; full instructions at weather.gov"],alert_words(a),"National Weather Service active alerts")
 b=p["Boston"];v=b["periods"][:3]
 if n:
  ts="The National Hurricane Center reports active systems: "+", ".join(safe(x["name"]) for x in n[:4])+". See the latest official advisories."
 else:ts="The National Hurricane Center is not reporting any active tropical storms in its latest update."
 report(6,[(("Active NHC systems: "+", ".join(x["name"] for x in n[:4])) if n else "NHC feed: no active storms reported"),"Boston coastal land forecast"]+[short_line(q) for q in v],ts+" Boston coastal land forecast. "+" ".join(detailed_words(q) for q in v)+" This is a land forecast, not a marine advisory. Check the appropriate official marine forecast before heading out on the water. Visit Stevens Weather Center for your local forecast.","National Hurricane Center / National Weather Service",b if not n else None,v)
 finalize_eotw_narration(data,air)
 j=dict(editorialVersion="condition-matched-v3",**({"hype":True} if hype_on else {}),crew=crew,capturedAt=t.isoformat(),id=t.strftime("swc-%Y%m%dT%H%M%SZ"),slot=key,airAt=air.isoformat(),label=p_label(air),late=late,reports=data,forecasts=p,world=w,alerts=a,tropical=n,ski=ski)
 validate_snow_edition(j)
 (root/"edition.json").write_text(json.dumps(j,indent=2));print(j["id"],len(data),"verified desks")
def call(a,timeout=300):sp.run([str(x) for x in a],check=True,timeout=timeout)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def forecast_highlights(edition,index):
 """Map speech sentences to exact source rows, never guessed label matches."""
 d=edition["reports"][index];script=d["script"];lines=d["lines"]+d.get("skiLines",[])
 spans=[];cursor=0
 def add(row,text):
  nonlocal cursor
  if not 0<=row<len(lines):raise ValueError("Forecast highlight row out of range")
  start=script.find(text,cursor)
  if start<0:raise ValueError("Forecast highlight narration mismatch: "+d["id"]+" row "+str(row))
  cursor=start+len(text);spans.append((start,cursor,row))
 if index in (0,1,2,6):
  city=edition["forecasts"][lines[0] if index<3 else "Boston"]
  offset,count={0:(0,3),1:(1,4),2:(3,4),6:(0,3)}[index]
  first=1 if index<3 else 2
  if index==6:
   tropical=edition["tropical"]
   nhc=("The National Hurricane Center reports active systems: "+", ".join(safe(x["name"]) for x in tropical[:4])+". See the latest official advisories." if tropical else "The National Hurricane Center is not reporting any active tropical storms in its latest update.")
   add(0,nhc);add(1,"Boston coastal land forecast.")
  for row,p in enumerate(city["periods"][offset:offset+count],first):
   if lines[row]!=short_line(p):raise ValueError("Forecast period row mismatch")
   add(row,(detailed_words if index==6 else routine_detailed_words)(p))
 elif index==3:
  for row,line in enumerate(d["lines"]):
   city=edition["forecasts"][line.split(":")[0]]
   add(row,"In "+city["city"]+", "+words(city["periods"][0]))
  for row,c in enumerate(edition.get("ski",[]),len(d["lines"])):
   if lines[row]!=ski_line(c):raise ValueError("Mountain forecast row mismatch")
   add(row,ski_words(c))
 elif index==4:
  for row,x in enumerate(edition["world"]):add(row,world_words(x))
 elif index==5:
  for i,x in enumerate(edition["alerts"][:3]):
   add(2*i,f"A {x['event'].lower()} is in effect for areas including {spoken_geo(x['area'].split(';')[0].strip())}.")
   add(2*i+1,f"It is scheduled to expire {warning_expiry(x)}.")
 else:raise ValueError("Unknown desk")
 sentences=[];rows=[];start=0
 for m in list(re.finditer(r"(?<=[.!?])\s+(?=[A-Z])",script))+[None]:
  end=m.start() if m else len(script)
  sentences.append(script[start:end])
  matches={row for lo,hi,row in spans if start<hi and end>lo}
  if len(matches)>1:raise ValueError("Ambiguous spoken forecast row")
  rows.append(next(iter(matches),None))
  if m:start=m.end()
 if set(rows)-{None}!={row for _,_,row in spans}:raise ValueError("Missing spoken forecast row")
 return sentences,rows

def test_forecast_highlights():
 p1=dict(period="Saturday",temp=40,conditions="Partly Sunny",day=True,wind="W 5 mph")
 p2=dict(period="Saturday Night",temp=27,conditions="Partly Cloudy",day=False,wind="NW 6 mph")
 p3=dict(period="Sunday",temp=48,conditions="Sunny",day=True,wind="calm")
 periods=[p1,p2,p3];city=dict(city="Boston",periods=periods)
 d=dict(id="marina-cross",lines=["NHC feed: no active storms reported","Boston coastal land forecast"]+[short_line(p) for p in periods],script="The National Hurricane Center is not reporting any active tropical storms in its latest update. Boston coastal land forecast. "+" ".join(detailed_words(p) for p in periods)+" This is a land forecast, not a marine advisory.")
 j=dict(reports=[None]*6+[d],forecasts={"Boston":city},tropical=[])
 sentences,rows=forecast_highlights(j,6)
 assert rows==[0,1,2,2,3,3,4,4,None],(sentences,rows)
 d=dict(id="ava-hart",lines=["Boston"]+[short_line(p) for p in periods]+["NWS issued"],script="Let's start in Boston. "+" ".join(routine_detailed_words(p) for p in periods)+" Check again.")
 j["reports"][0]=d
 assert forecast_highlights(j,0)[1]==[None,1,1,2,2,3,3,None]
 x=dict(event="Storm Warning",area="Adak, AK",end="2026-12-19T11:30:00Z",zones=["America/Anchorage"])
 y=dict(x,area="Kiska, AK")
 j["alerts"]=[x,y]
 j["reports"][5]=dict(id="tyler-gale",lines=["Storm Warning | "+x["area"],"Until "+warning_label(x),"Storm Warning | "+y["area"],"Until "+warning_label(y),"Selected active alerts"],script=alert_words([x,y]))
 assert forecast_highlights(j,5)[1]==[None,0,1,2,3,None,None]
 j["forecasts"]["Chicago"]=dict(city="Chicago",periods=periods)
 j["reports"][3]=dict(id="noah-skye",lines=["Chicago: 40 F | Partly Sunny","Boston: 40 F | Partly Sunny"],script="Across the country, In Chicago, "+words(p1)+" In Boston, "+words(p1)+" Quite a contrast: Chicago versus Boston.")
 assert forecast_highlights(j,3)[1]==[0,1,None]
 mountain=dict(city="Vail Pass, Colorado",periods=[p1])
 j["ski"]=[mountain];j["reports"][3]["skiLines"]=[ski_line(mountain)]
 j["reports"][3]["script"]+=" "+ski_words(mountain)+" Check local resort and avalanche reports."
 assert forecast_highlights(j,3)[1]==[0,1,None,2,None]
 assert len({ski_selection(stamp("2026-12-19T00:00:00Z")+dt.timedelta(hours=h))[0] for h in range(6)})==6
 del j["ski"];del j["reports"][3]["skiLines"]
 j["world"]=[dict(city=c,temp=48,valid="2026-12-18T23:00:00Z") for c in ("London","Tokyo","Sydney")]
 j["reports"][4]=dict(id="lila-stone",lines=[c["city"]+": 48 F" for c in j["world"]],script="Let's look worldwide. "+" ".join(world_words(c) for c in j["world"])+" Check your local forecast.")
 assert forecast_highlights(j,4)[1]==[None,0,1,2,None]
 print("Verified highlight transitions, wind details, overlapping period labels, world and national cities, and repeated warning expiry.")

def narration_bed_target(voice_rms):
 # Keep the established chord arrangement audible, well below active speech.
 # Target roughly 18 dB below speech; at most 15 dB below quiet narration.
 return min(.045,max(.025,voice_rms*10**(-18/20)),voice_rms*10**(-15/20))

def chatterbox_speaker(host,out):
 """Voice texts with Chatterbox Turbo (MIT) in a separate pinned environment."""
 import numpy as np, soundfile as sf
 ref=pl.Path(__file__).with_name("voices")/(host+".wav")
 assert ref.is_file(),"Approved reference voice missing"
 python=os.environ.get("SWC_CHATTERBOX_PYTHON")
 assert python,"Chatterbox environment missing"
 def speak(texts,_speed):
  work=out/"chatterbox";work.mkdir(exist_ok=True)
  # Owner, Dec 27 2026: Chatterbox voices say "gov" correctly when it is spelled
  # "gov"; the Kokoro respelling "guv" made them say "goov". Kokoro keeps "guv".
  (work/"in.json").write_text(json.dumps([re.sub(r"\bguv\b","gov",pronunciation(t)) for t in texts]))
  for f in work.glob("line-*.wav"):f.unlink()
  sp.run([python,str(pl.Path(__file__).with_name("voice_chatterbox.py")),str(ref),str(work/"in.json"),str(work)],check=True,timeout=900)
  result=[]
  for n in range(len(texts)):
   pcm,r=sf.read(str(work/f"line-{n:03d}.wav"),dtype="float32")
   assert r==24000 and pcm.ndim==1 and np.isfinite(pcm).all()
   result.append(pcm)
  return result
 return speak

def render(root,index,out,models):
 import numpy as np, soundfile as sf, torch, cv2
 from PIL import Image,ImageDraw,ImageFont
 from kokoro_onnx import Kokoro
 from ampixa_talkinghead import Avatar,renderers
 j=json.loads((root/"edition.json").read_text());validate_snow_edition(j);d=j["reports"][index];out.mkdir(exist_ok=False)
 crew=j.get("crew","morning")
 assert crew in CREWS and (crew=="morning" or stamp(j["airAt"])>=NEW_CREWS_FROM)
 desks=CREWS[crew]
 assert d["id"]==desks[index][0] and d["portrait"]==desks[index][5] and d["voice"]==desks[index][2]
 # Only the identical publicly displayed, owner-approved portrait is accepted.
 raw=approved_portrait(d["id"],d["portrait"])
 assert blob_sha(raw)==d["portrait"],"Approved portrait hash mismatch"
 import studio_cast
 portrait=out/"portrait.png"
 production=stamp(j["airAt"])
 framing="full" if (production.astimezone(CT).hour+index)%2==0 else "half"
 rate=24000
 speed=delivery_speed(d["id"])
 chatter=d["voice"].startswith("chatterbox:")
 if chatter:
  speak=chatterbox_speaker(d["voice"].split(":",1)[1],out)
 else:
  tts=Kokoro(str(models/"kokoro-v1.0.onnx"),str(models/"voices-v1.0.bin"))
  def speak(texts,s):
   result=[]
   for text in texts:
    pcm,r=tts.create(pronunciation(text),voice=d["voice"],lang=d["lang"],speed=s);assert r==rate
    result.append(np.asarray(pcm,dtype=np.float32))
   return result
 intro=speak([d["intro"]],speed)[0]
 assert len(intro)>2*rate*(0.8 if chatter else 1) and np.max(np.abs(intro))>.02
 # Separate complete sentences into actual speech cues, never arbitrary visual timers.
 sentences,forecast_rows=forecast_highlights(j,index)
 bits=d.get("dramas",[]) or ([d["drama"]] if d.get("drama") else [])
 assert not (d["serious"] and bits),"No comedy in serious coverage"
 after={};drama_rows={}
 for k,bit in enumerate(bits):
  anchor=bit.get("anchor")
  pos=next((i for i,s in enumerate(sentences) if anchor and anchor in s),len(sentences)-1 if not anchor else None)
  if pos is None:continue
  if index in (0,1,2,6) and pos+1<len(sentences) and sentences[pos+1].startswith(("The wind ","Expect ","Winds should stay calm.")):pos+=1
  after.setdefault(pos,[]).append(k);drama_rows[k]=forecast_rows[pos]
 pause=np.zeros(round(rate*SENTENCE_PAUSE),dtype=np.float32)
 def narrate(body_speed):
  # Whole sentences, each its own speech cue; the intro keeps the base speed.
  order=[]
  for i,phrase in enumerate(sentences):
   order.append(("forecast",i,phrase))
   for k in after.get(i,[]):order.append(("drama",k,bits[k]["text"]))
  voiced=speak([text for _,_,text in order],body_speed)
  chunks=[intro]; cues=[("intro",0,len(intro)/rate)]
  for (kind,k,_),body in zip(order,voiced):
   assert np.max(np.abs(body))>.02
   chunks.extend([pause,body]);cues.append((kind,k,(len(body)+len(pause))/rate))
  return chunks,cues
 chunks,cues=narrate(speed)
 audio=np.concatenate(chunks)
 assert rate==24000 and audio.ndim==1 and np.isfinite(audio).all() and np.max(np.abs(audio))>.02
 duration=len(audio)/rate;assert 8<duration<150
 native=routine_pace_factor(d["id"],d["serious"],duration,len(intro)/rate)
 if chatter:native=1.0
 if native>1:
  # Over budget: re-read the body with the voice model's own speed control.
  chunks,cues=narrate(speed*native)
  audio=np.concatenate(chunks);duration=len(audio)/rate
 # Any small remainder uses the earlier pitch-preserving stretch, capped so
 # the combined speed-up never exceeds ROUTINE_MAX_TEMPO.
 pace=min(routine_pace_factor(d["id"],d["serious"],duration,len(intro)/rate),ROUTINE_MAX_TEMPO/native)
 if pace>1.005:
  # Pace each speech cue independently and use its measured sample count.
  paced_chunks=[intro];paced_cues=[cues[0]]
  for n,(kind,k,seconds) in enumerate(cues[1:]):
   body=np.concatenate(chunks[1+2*n:3+2*n])
   paced=np.frombuffer(paced_body_bytes(body.astype("<f4").tobytes(),rate,pace),dtype="<f4")
   assert len(paced)>0 and np.isfinite(paced).all() and np.max(np.abs(paced))>.02
   assert abs(len(paced)/rate-len(body)/rate/pace)<.25
   paced_chunks.append(paced);paced_cues.append((kind,k,len(paced)/rate))
  cues=paced_cues
  audio=np.concatenate(paced_chunks);duration=len(audio)/rate
 import studio_scene
 chosen=studio_scene.camera(d['id'],production)
 on_camera=len(intro)/rate
 if chosen and index in (0,2) and d["lines"][0] in CITIES:
  framing=chosen
  on_camera=studio_scene.take(cues,12.6)
 speech=out/"speech.wav";sf.write(speech,audio[:round(rate*on_camera)],rate)
 assert torch.version.cuda is None and renderers.torch_device()=="cpu"
 torch.set_num_threads(max(2,min(4,os.cpu_count() or 2)));torch.set_num_interop_threads(1)
 rawvid=out/"avatar.mp4"
 def animate_presenter(seasonal):
  return studio_cast.animate(d["id"],production,framing,portrait,rawvid,
    lambda:Avatar(str(portrait),renderer="realtime",network_backend="onnx").speak(str(speech),str(rawvid),emotion="neutral",head_motion=.8,gestures="auto",seed=12),seasonal=seasonal)
 seasonal=not d["serious"] and studio_cast.festive(production)
 try:
  look=animate_presenter(seasonal)
 except Exception:
  if not seasonal:raise
  # A wardrobe or neural render failure must not suppress the hourly forecast.
  look=animate_presenter(False)
  look["seasonalFallback"]=True
  print("SWC holiday wardrobe fallback to verified normal outfit",d["id"],flush=True)
 cap=cv2.VideoCapture(str(rawvid));n=changes=0;prev=None
 while True:
  ok,frame=cap.read()
  if not ok:break
  g=cv2.resize(cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY),(128,128)).astype(np.float32)
  if prev is not None and np.mean(np.abs(g-prev))>.05:changes+=1
  prev=g;n+=1
 cap.release();assert n>=30 and changes>=max(12,n//8),"Actual presenter animation failed"
 # Use the same four Eastern dayparts as the broadcast. Offset each desk.
 t=np.arange(len(audio))/rate;bed=np.zeros_like(audio)
 part=station_daypart(stamp(j["airAt"]))
 if not d["serious"]:
  theme=pl.Path(__file__).parent/"music"/(part+".opus")
  raw_bed=sp.check_output(["ffmpeg","-nostdin","-v","error","-xerror","-i",str(theme),"-ar",str(rate),"-ac","1","-f","f32le","-"],timeout=20)
  track=np.frombuffer(raw_bed,dtype="<f4")
  assert len(track)==96*rate and np.isfinite(track).all()
  bed[:]=track[(np.arange(len(audio))+index*17*rate)%len(track)]
  bed*=np.minimum(1,t/.35)*np.minimum(1,(duration-t)/.35)
 voice=audio*.88
 active=voice[np.abs(voice)>.015]
 assert active.size>0
 voice_rms=float(np.sqrt(np.mean(active**2)))
 if not d["serious"]:
  original_rms=float(np.sqrt(np.mean(bed**2)))
  assert original_rms>.005
  bed*=narration_bed_target(voice_rms)/original_rms
 # Keep warning instructions clear of all music.
 bed_rms=float(np.sqrt(np.mean(bed**2)))
 mix=np.clip(voice+bed,-.98,.98)
 if d["serious"]:
  assert bed_rms==0
  bed_db=None
 else:
  assert bed_rms>.005 and bed_rms<=voice_rms*.18
  bed_db=round(20*np.log10(bed_rms/voice_rms),2)
 sf.write(out/"mix.wav",mix,rate)
 audio_mix=dict(musicRms=round(bed_rms,6),activeVoiceRms=round(voice_rms,6),musicRelativeDb=bed_db,arrangement="voice-only" if d["serious"] else "daypart-"+part,seriousVoiceOnly=bool(d["serious"]))
 from PIL import ImageOps
 import io,math,cairosvg
 def device_px(n):return round(1.5*n)
 def box(coords):return tuple(device_px(n) for n in coords)
 def font(size,b=False):return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans"+("-Bold" if b else "")+".ttf",device_px(size))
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
  while size>14 and dr.textlength(text,font=font(size,bold))>device_px(width):size-=1
  dr.text(box(xy),text,font=font(size,bold),fill=color)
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
 mapimg=Image.open(io.BytesIO(cairosvg.svg2png(url=str(mapfile),output_width=device_px(mw),output_height=device_px(mh)))).convert("RGB") if points else None
 with Image.open(io.BytesIO(approved_logo_bytes())) as original:
  logo=original.convert("RGBA").crop((300,145,1370,745))
 logo.thumbnail(box((174,96)),Image.Resampling.LANCZOS)
 assert logo.width>100 and logo.height>50
 art_cache={}
 camera=look["framing"]
 show=min(on_camera,n/25)
 studio_rows=None
 if camera in ("desk","wall"):
  city,lat,lon=points[0]
  periods=j["forecasts"][city]["periods"]
  studio_rows=periods[3:7] if index==2 else periods[:3]
  assert all(short_line(p) in d["lines"] for p in studio_rows)
  wall=cairosvg.svg2png(url=str(mapfile),output_width=1000,output_height=656)
  look.update(cameraSeconds=round(show,3),city=city)
 def plate(kind,idx,path,elapsed):
  active=forecast_rows[idx] if kind=="forecast" else drama_rows.get(idx) if kind=="drama" else None
  ski_page=index==3 and active is not None and active>=len(d["lines"])
  im=Image.new("RGB",(1920,1080),"#102b46");dr=ImageDraw.Draw(im)
  dr.rectangle(box((0,0,1280,105)),fill="#081a2c")
  im.paste(logo,(device_px(22),(device_px(105)-logo.height)//2),logo)
  fit(dr,(220,22),"STEVENS WEATHER CENTER",1030,34,bold=True)
  fit(dr,(221,65),j["label"]+"  |  "+("SKI & MOUNTAIN WEATHER" if ski_page else d["title"].upper()),1029,21,"#87d9ff")
  if look.get("asset","").startswith("holiday-"):
   dr.rectangle(box((0,105,427,109)),fill="#ad2639")
   dr.rectangle(box((427,105,1280,109)),fill="#218a57")
  dr.rectangle(box((20,118,526,625)),fill="#1c405f",outline="#58bceb",width=5)
  if kind=="drama":
   art=bits[idx]
   try:
    asset=art["asset"]
    if not asset:
     fit(dr,(40,260),art["name"],465,30,"#ffcf98",True)
    else:
     if asset not in art_cache:
      raw=get("https://stevensweathercenter.com/characters/"+asset+".webp",3000000,86400,True)
      with Image.open(io.BytesIO(raw)) as original:art_cache[asset]=ImageOps.contain(original.convert("RGBA"),box((490,390)))
     picture=art_cache[asset]
     im.paste(picture,(device_px(23)+(device_px(500)-picture.width)//2,device_px(125)+(device_px(410)-picture.height)//2),picture)
   except Exception as exc:
    print("Optional character artwork unavailable:",type(exc).__name__)
    fit(dr,(40,260),art["name"],465,30,"#ffcf98",True)
   headline,subtitle,hunker=drama_caption(art)
   if hunker:dr.rectangle(box((28,520,518,550)),fill="#a51e2d")
   fit(dr,(40,525),headline,465,22,"white" if hunker else "#ffcf98",True)
   if subtitle:fit(dr,(40,552),subtitle,465,17,"#ffcf98",True)
  elif mapimg:
   mx,my=38,190;im.paste(mapimg,box((mx,my)))
   for city,lat,lon in ([(c["city"].split(",")[0],*map(float,SKI_POINTS[c["city"]].split(","))) for c in j.get("ski",[])] if ski_page else points):
    u,v=project(lon,lat,isworld)
    if 0<=u<=1 and 0<=v<=1:
     px,py=mx+u*mw,my+v*mh
     dr.ellipse(box((px-7,py-7,px+7,py+7)),fill="#ffcf6c",outline="#071827",width=3)
     fit(dr,(max(mx,min(px+10,mx+mw-100)),max(my,py-20)),city,100,15,"white",True)
   fit(dr,(40,545),"FORECAST LOCATIONS  |  NOT RADAR",465,18,"#87d9ff")
  else:
   fit(dr,(40,210),"OFFICIAL WEATHER ALERTS" if index==5 else "WEATHER OUTLOOK",465,25,"#ffcf98",True)
   fit(dr,(40,265),"National Weather Service" if index==5 else d["title"],465,22)
  dr.rectangle(box((20,575,526,625)),fill="#081a2c");fit(dr,(35,585),d["name"],470,29,bold=True)
  lines=d.get("skiLines",[]) if ski_page else d["lines"];y=135
  for k,line in enumerate(lines,len(d["lines"]) if ski_page else 0):
   dr.rounded_rectangle(box((540,y,1255,y+61)),radius=12,fill="#235c80" if k==active else "#122b43")
   fit(dr,(555,y+17),line,680,23,"white",k==active);y+=68
   assert y<=620
  dr.rectangle(box((0,640,1280,720)),fill="#081a2c")
  fit(dr,(30,650),"RECORDED "+stamp(j["capturedAt"]).astimezone(CT).strftime("%b %d %I:%M %p %Z")+" | OFFICIAL WEATHER SOURCES",1200,22,"#ffd397",True)
  fit(dr,(30,686),"NWS point forecast | Not resort snow depth or lift status" if ski_page else d["source"],1200,18,"#d5ecff")
  if studio_rows is not None and elapsed<show:
   im=studio_scene.board(im,camera,d["name"],city,
       [(p["period"],p["temp"],p["conditions"]) for p in studio_rows],wall,project(lon,lat,False),
       active=active-1 if active is not None and 1<=active<=len(studio_rows) else None,festive=look.get('asset','').startswith('holiday-'))
  im.save(path)
  return path
 listing=out/"plates.txt";entries=[];elapsed=0
 for i,(kind,idx,seconds) in enumerate(cues):
  frame=plate(kind,idx,out/f"plate-{i:03}.png",elapsed)
  elapsed+=seconds
  entries.extend([f"file '{frame.resolve()}'",f"duration {seconds:.6f}"])
 entries.append(f"file '{frame.resolve()}'");listing.write_text("\n".join(entries)+"\n")
 bg=out/"plates.mp4"
 call(["ffmpeg","-nostdin","-v","error","-y","-f","concat","-safe","0","-i",listing,"-vf","fps=25,format=yuv420p","-t",f"{duration:.3f}","-c:v","libx264","-threads","2","-preset","veryfast",bg])
 final=out/"segment.mp4"
 command=["ffmpeg","-nostdin","-v","error","-y","-i",bg,"-i",rawvid,"-i",out/"mix.wav"]
 if camera in ('desk','wall'):
  filters=studio_scene.layout(camera,show)
 else:
  filters=f"[1:v]fps=25,scale=750:674:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=750:674:(ow-iw)/2:(oh-ih)/2:color=0x081733,setsar=1[host];[0:v][host]overlay=34:182:repeatlast=0:eof_action=pass:enable='lt(t,{min(on_camera,n/25):.6f})',format=yuv420p[v]"
 call(command+["-filter_complex_threads","1","-filter_complex",filters,"-map","[v]","-map","2:a:0","-t",f"{duration:.3f}","-c:v","libx264","-threads","2","-preset","veryfast","-crf","21","-c:a","aac","-ar","48000","-ac","2","-b:a","128k","-movflags","+faststart",final])
 call(["ffmpeg","-v","error","-xerror","-i",final,"-f","null","-"])
 receipt=dict(desk=d["id"],wardrobe=look,edition=j["id"],duration=duration,voice=d["voice"],speechSpeed=round(speed*native,6),voiceEngine="chatterbox-turbo" if chatter else "kokoro-82m",routineBodyTempo=round(max(pace,1.0) if pace>1.005 else 1.0,6),animatedFrames=n,changedFrames=changes,music=not d["serious"],audioMix=audio_mix,presentation=("studio-"+camera if camera in ('desk','wall') else "animated-intro-dynamic-weather-graphics"),visualCues=len(cues),highlightRows=[forecast_rows[k] if kind=="forecast" else drama_rows.get(k) if kind=="drama" else None for kind,k,_ in cues],logoSha="173bfd58a65747f783873f0df45e2bace7ebb6bb",comedy=any(k=="drama" for k,_,_ in cues),bytes=final.stat().st_size,sha256=sha(final))
 (out/"receipt.json").write_text(json.dumps(receipt,indent=2));print(receipt)
def hourly_theme(path):
 # Owner, Dec 27 2026: replace the slow chord motif with three bright, upbeat
 # chimes. Original synthesis (no third-party audio): rising bell tones over a
 # light major lift, three seconds, used by the hourly and the feature segments.
 import math,wave,array
 rate=48000
 bells=((0.00,659.26),(0.20,880.00),(0.40,1108.73))   # rising, not any known jingle
 partials=((1.0,1.0,1.5),(2.0,.45,.8),(2.76,.30,.55),(5.40,.16,.3),(8.93,.08,.18))
 lift=(440.00,554.37,659.26)
 data=array.array("h")
 for i in range(3*rate):
  t=i/rate;v=0.0
  for start,f in bells:
   x=t-start
   if x<0:continue
   a=min(1,x/.004)
   for ratio,amp,decay in partials:v+=.11*a*amp*math.exp(-x/decay)*math.sin(2*math.pi*f*ratio*x)
  y=t-.40
  if y>0:
   pad=min(1,y/.25)*min(1,max(0,(2.95-t))/.6)
   v+=pad*sum(.022*math.sin(2*math.pi*f*y) for f in lift)
  v*=min(1,(3-t)/.12)
  data.append(round(32767*max(-.98,min(.98,v))))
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
 filt="[0:v]crop=1070:600:300:145,scale=976:-2,format=yuv420p,pad=1920:1080:(ow-iw)/2:98:color=0x081a2c,setsar=1,drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text='Hourly Forecast':fontcolor=white:fontsize=111:x=(w-tw)/2:y=765,drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:text='STEVENS WEATHER CENTER':fontcolor=0x87d9ff:fontsize=42:x=(w-tw)/2:y=912,format=yuv420p[v]"
 call(["ffmpeg","-nostdin","-v","error","-y","-loop","1","-framerate","25","-i",logo,"-i",sound,"-filter_complex_threads","1","-filter_complex",filt,"-map","[v]","-map","1:a:0","-t","3","-c:v","libx264","-threads","2","-preset","veryfast","-crf","21","-c:a","aac","-ar","48000","-ac","2","-b:a","128k","-movflags","+faststart",v])
 probe=json.loads(sp.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(v)]))
 assert [(v["width"],v["height"]) for v in probe["streams"] if v["codec_type"]=="video"]==[(1920,1080)]
 assert abs(float(probe["format"]["duration"])-3)<.1 and len(frames(v))==75
 info=sp.run(["ffmpeg","-hide_banner","-nostdin","-i",str(v),"-vn","-af","volumedetect","-f","null","-"],capture_output=True,text=True,check=True).stderr
 mean=re.search(r"mean_volume: (-?[0-9.]+) dB",info)
 assert mean and -35<float(mean[1])<-8,"Opening theme inaudible or too loud"
 receipt=dict(duration=3,videoFrames=75,title="Hourly Forecast",theme="upbeat-three-chime-v2",logoSha="173bfd58a65747f783873f0df45e2bace7ebb6bb",sha256=sha(v),meanVolume=float(mean[1]))
 logo.unlink();sound.unlink()
 return v,receipt
def assemble(root,segments,out):
 j=json.loads((root/"edition.json").read_text());validate_snow_edition(j);air=stamp(j["airAt"]);window(air,late=j.get("late",False));assert out.name==j["slot"];out.mkdir(exist_ok=False);rs=[]
 for d in j["reports"]:
  p=segments/d["id"];r=json.loads((p/"receipt.json").read_text());v=p/"segment.mp4"
  assert r["edition"]==j["id"] and r["desk"]==d["id"] and r["voice"]==d["voice"] and r["changedFrames"]>=12 and r["music"]== (not d["serious"])
  assert r["sha256"]==sha(v) and r["bytes"]==v.stat().st_size
  rs.append(r)
 print("ASSEMBLY: seven desk identities and digests verified",flush=True)
 # Owner rule 2026-12-24: the hourly edition airs on time. A change in the
 # official warning inventory since capture is logged, never a reason to
 # discard the recording. The recording states its capture time and the next
 # edition carries the new warnings. NHC status and forecast validity still hold.
 print("ASSEMBLY: comparing current official alerts with capture",flush=True)
 try:
  current=alerts()
  def urgent(rows):return {x["id"] for x in rows if x["priority"][0] or x["priority"][1]==4}
  changed=urgent(current)!=urgent(j["alerts"]) or not narrated_warnings_current(j["alerts"],current)
  print("ASSEMBLY: WARNINGS CHANGED SINCE CAPTURE; airing on time, next edition updates" if changed else "ASSEMBLY: warnings unchanged since capture",flush=True)
 except Exception as exc:
  print("ASSEMBLY: warning comparison unavailable; airing on time:",type(exc).__name__,flush=True)
 print("ASSEMBLY: checking NHC",flush=True)
 assert {x["name"] for x in tropical()}=={x["name"] for x in j["tropical"]},"Tropical change"
 assert all(stamp(c["periods"][0]["end"])>max(now(),air) for c in j["forecasts"].values()),"Forecast period expired"
 print("ASSEMBLY: rendering and verifying opening",flush=True)
 opening,opening_receipt=hourly_opening(out)
 print("ASSEMBLY: opening verified; concatenating exact segments",flush=True)
 listing=out/"concat.txt";listing.write_text("file '"+str(opening.resolve())+"'\n"+"".join("file '"+str((segments/d["id"]/"segment.mp4").resolve())+"'\n" for d in j["reports"]))
 v=out/(j["id"]+".mp4");call(["ffmpeg","-v","error","-f","concat","-safe","0","-i",listing,"-c","copy","-movflags","+faststart",v]);listing.unlink()
 print("ASSEMBLY: full 1080p audio/video decode",flush=True)
 call(["ffmpeg","-nostdin","-v","error","-xerror","-i",v,"-f","null","-"],timeout=240)
 print("ASSEMBLY: full decode passed; checking format and opening frames",flush=True)
 probe=json.loads(sp.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(v)]))
 assert any(s["codec_name"]=="h264" for s in probe["streams"]) and any(s["codec_name"]=="aac" for s in probe["streams"])
 assert [(v["width"],v["height"]) for v in probe["streams"] if v["codec_type"]=="video"]==[(1920,1080)]
 assert abs(float(probe["format"]["duration"])-3-sum(r["duration"] for r in rs))<2
 print("ASSEMBLY: duration seconds",probe["format"]["duration"],"desk seconds",[(r["desk"],round(r["duration"],3)) for r in rs],flush=True)
 assert 300<=float(probe["format"]["duration"])<=420,"Edition outside the existing independent admission runtime; fresh recovery required"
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
 elif mode=="test":check_plan();test_forecast_highlights()
 elif mode=="test-opening":
  import tempfile
  with tempfile.TemporaryDirectory() as d:
   v,r=hourly_opening(pl.Path(d));print("VERIFIED 3 SECOND OPENING",json.dumps(r))
 elif mode=="capture":capture(pl.Path(a[2]),stamp(a[3]),a[4])
 elif mode=="render":render(pl.Path(a[2]),int(a[3]),pl.Path(a[4]),pl.Path(a[5]))
 elif mode=="assemble":assemble(pl.Path(a[2]),pl.Path(a[3]),pl.Path(a[4]))
 else:raise ValueError(mode)
