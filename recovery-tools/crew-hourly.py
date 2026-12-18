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
# Retain every narrated sentence; only modestly tighten routine body speech
# when the actual synthesized duration would consume the hourly wheel.
ROUTINE_DESK_BUDGET={"ava-hart":54,"grant-mercer":55,"elena-frost":54,"noah-skye":60,"lila-stone":32}
def routine_pace_factor(desk,serious,total,intro):
 if serious or desk not in ROUTINE_DESK_BUDGET:return 1.0
 budget=ROUTINE_DESK_BUDGET[desk]
 if total<=budget or not 0<intro<budget:return 1.0
 return min(1.14,max(1.0,(total-intro)/(budget-intro)))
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
 valid=(-2100<delta<=0) if late and not capture else (-480<=delta<=0) if late else (-600<delta<=900) if not capture else (300<=delta<=900)
 if recovery_mode() and late:valid=(-1200<=delta<=0) if capture else (-2100<delta<=0)
 assert valid,"Outside authorized hourly production window"
def requested_plan(root,air,t=None):
 t=t or now()
 local=air.astimezone(CT)
 key=local.strftime("%Y-%m-%d-%H")+("-fold1" if local.fold else "")
 delta=(air-t).total_seconds()
 late=(-1200 if recovery_mode() else -480)<=delta<=0
 eligible=air.minute==air.second==air.microsecond==0 and (late or 300<=delta<=900) and not (root/("fresh-recovery" if recovery_mode() else "recovery")/key).exists()
 return dict(eligible=eligible,slot=key,airAt=air.isoformat(),label=p_label(air),late=late)
def plan(root,t=None):
 t=t or now()
 air,key,label=target(t)
 eligible=45<=t.minute<=54 and not (root/"recovery"/key).exists()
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
 assert len(editorial_dramas(0,air,clear_city,[safe_period,dict(safe_period,period="Tonight")]))==2
 snow=dict(safe_period,conditions="Chance Light Snow",temp=32)
 snowbit=editorial_dramas(0,air,clear_city,[snow])[0]
 assert snowbit["eotw"]
 reports=[dict(dramas=editorial_dramas(i,air,clear_city,[snow,dict(snow,period="Tonight")])) for i in (0,1,2,6)]
 finalize_eotw_narration(reports,air)
 snowbits=[b for d in reports for b in d["dramas"]]
 assert len(snowbits)==8 and all(b["eotw"] for b in snowbits)
 test_drama_deck(air)
 assert sum("End of the World" in b["text"] for b in snowbits)==1
 assert sum("E O T W" in b["text"] for b in snowbits)==1
 assert "official alert" in snowbits[0]["text"]
 assert all(a["text"]!=b["text"] for a,b in zip(snowbits,snowbits[1:]))
 assert all(d["drama"] is d["dramas"][0] for d in reports)
 assert all(drama_caption(b)[2] for b in snowbits)
 finalize_eotw_narration(reports,air)
 assert sum("End of the World" in b["text"] for b in snowbits)==1
 snowbit=snowbits[0]
 assert drama_caption(snowbit)==("HUNKER DOWN | SNOW DEVIL ATTACK PLANNED","EOTW = END OF THE WORLD | SWC HUMOR",True)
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
 assert set(VOICE_SPEEDS)=={d[0] for d in DESKS} and all(1<speed<=1.06 for speed in VOICE_SPEEDS.values())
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
DRAMA={
 "snow":("Snow Devil","snow",(
 "The Snow Devil is demanding custody of {p}", "The Snow Devil has appointed {p} to her winter cabinet", "The Snow Devil has filed a fictional claim on {p}", "The Snow Devil plans to seize {p} in a theatrical coup",
 "Winter's grand villain has put {p} on the negotiating table", "The Snow Devil is auditioning {p} for a winter blockbuster", "The Snow Devil has challenged {p} to a duel of dramatic proportions", "The Snow Devil has reserved the royal throne for {p}",
 "The Snow Devil has declared {p} the crown jewel of her empire", "The Snow Devil is holding a press conference about {p}", "The Snow Devil has written a ridiculous manifesto about {p}", "The Snow Devil wants a monument built to {p}",
 "Our frosty antagonist is plotting to confiscate {p}", "The Snow Devil is attempting to nationalize {p}", "The Snow Devil has nominated {p} for a lifetime achievement award", "The Snow Devil has opened a fictional court case over {p}"),
 ("the cocoa cabinet","the living room sofa","the last clean mitten","the heated car seat","the flannel pajamas","the fuzzy slippers","the wool scarf","the electric blanket","the radiator","the thermos","the laundry basket","the spare duvet","the fireplace","the penguin's hat","the winter coat","the sock drawer"),
 ("The blanket committee is outraged.","The mittens demand a recount.","The cocoa union is unimpressed.","The couch has hired a lawyer.","The thermostat refuses to comment.","The penguins want royalties.","The sock drawer calls this absurd.","The flannel industry is taking notes.")),
 "rain":("Rain Duchess","rain",(
 "The Rain Duchess is drawing up a fictional treaty with {p}","Her royal dampness has summoned {p} to the palace","The Rain Duchess has declared {p} part of her kingdom","The Rain Duchess wants naming rights to {p}",
 "The Rain Duchess is recruiting {p} for her royal parade","The umbrella empress has presented {p} with a ceremonial crown","The Rain Duchess has put {p} in charge of her puddle parliament","The Rain Duchess is auditioning {p} for her latest soap opera",
 "The Rain Duchess is trying to take over {p}","The Rain Duchess has written an operatic tribute to {p}","The queen of drizzle has requested an audience with {p}","The Rain Duchess is demanding an international summit about {p}",
 "The Rain Duchess has filed a ridiculous patent for {p}","The Rain Duchess is insisting on a portrait of {p}","The Rain Duchess has nominated {p} for a royal medal","The Rain Duchess has invited {p} to a fictional banquet"),
 ("the umbrella stand","the windshield wipers","the rain boots","the garden hose","the patio cushions","the duck pond","the trench coat","the paper bag","the puddle","the frog's beach towel","the car wash","the wet sneaker","the porch awning","the rubber duck","the doormat","the laundry line"),
 ("The dry socks formally object.","The umbrellas want overtime.","The ducks are quite impressed.","The windshield wipers demand a raise.","The shoes are negotiating separately.","The patio furniture has no comment.","The raincoat union is skeptical.","The frogs insist on front row seats.")),
 "sun":("Lady Sunshine","sun",(
 "Lady Sunshine is staging a victory parade for {p}","Our radiant heroine is presenting a golden trophy to {p}","Lady Sunshine has declared a fictional holiday honoring {p}","Sunshine's leading lady has booked a spotlight for {p}",
 "Lady Sunshine has nominated {p} for a starring role","Lady Sunshine is throwing a gala in honor of {p}","The queen of brightness has commissioned a portrait of {p}","Lady Sunshine has drafted a victory speech about {p}",
 "Lady Sunshine is offering a royal invitation to {p}","The clouds have lost their theatrical battle for {p}","Lady Sunshine is celebrating her fictional conquest of {p}","Our sunny champion has declared {p} a national treasure",
 "Lady Sunshine has ordered a red carpet for {p}","Lady Sunshine is producing a spectacular musical about {p}","Lady Sunshine has turned her attention to {p}","The sunshine delegation has unveiled a ceremonial statue of {p}"),
 ("the picnic blanket","the lawn chair","the sunglasses","the porch swing","the solar panel","the garden bench","the window box","the beach towel","the open curtains","the patio table","the houseplant","the camera lens","the convertible","the sun visor","the flowerpot","the hammock"),
 ("The clouds are demanding a recount.","The sunglasses committee is delighted.","The lawn chairs are applauding.","The houseplants want tickets.","The clouds are rehearsing their concession speech.","The patio has issued a standing ovation.","The garden gnomes want a sequel.","The shadows have requested a meeting.")),
 "gray":("Lady Sunshine","sun",(
 "The cloud parliament has laid fictional claim to {p}","Lady Sunshine is filing an appeal over {p}","The gray empire is holding negotiations about {p}","The clouds have written a dramatic screenplay about {p}",
 "Lady Sunshine's fictional resistance is rallying around {p}","The clouds are staging an elaborate takeover of {p}","Lady Sunshine has requested a dramatic spotlight for {p}","The gray delegation has nominated {p} for a supporting role",
 "The clouds are demanding naming rights to {p}","Lady Sunshine has promised a theatrical comeback featuring {p}","The cloud parliament has commissioned a portrait of {p}","The gray brigade is auditioning {p} for a mystery movie",
 "Lady Sunshine is negotiating the release of {p}","The clouds have organized a fictional referendum on {p}","The cloud council has claimed a starring role for {p}","Lady Sunshine is writing her comeback speech about {p}"),
 ("the window","the gray blanket","the camera","the porch","the garden bench","the skylight","the paint swatch","the office lamp","the coffee mug","the window shade","the theater curtain","the photograph","the silver lining","the lampshade","the sofa","the ceiling"),
 ("The shadows have filed a complaint.","The sunshine lobby is taking notes.","The cloud delegates demand applause.","The theater curtains want royalties.","The paint store is bewildered.","The lamps want a bigger role.","The windows are requesting mediation.","The studio lighting crew is skeptical.")),
 "night":("Lady Sunshine","sun",(
 "The moon has booked a starring role for {p}","The stars have demanded a theatrical tribute to {p}","The night shift has nominated {p} for an award","The moon is hosting a fictional gala for {p}",
 "Lady Sunshine has left the evening stage to {p}","The constellation committee has commissioned a portrait of {p}","The midnight theater is auditioning {p} for its next show","The moon has invited {p} onto its red carpet",
 "The celestial cast is holding a press conference about {p}","The moon wants a Hollywood production budget for {p}","The stars have offered a ceremonial trophy to {p}","The night crew has written a ridiculous musical about {p}",
 "The moon has opened a fictional talent contest starring {p}","The evening orchestra is dedicating its performance to {p}","The night sky has reserved a front row seat for {p}","The stars have submitted a dramatic petition on behalf of {p}"),
 ("the telescope","the porch light","the owl","the star chart","the bedroom curtains","the streetlamp","the nightstand","the sleepy cat","the moonlit garden","the binoculars","the cricket","the constellation map","the moth","the camera tripod","the planetarium","the raccoon"),
 ("The stars have requested royalties.","The owl wants a solo.","The moths are lining up for tickets.","The crickets demand an encore.","The night crew is taking bows.","The telescope has no comment.","The moon's agent is delighted.","The constellations demand equal billing.")),
 "heat":("Heat Tyrant","heat",(
 "The Heat Tyrant is drawing up a fictional decree about {p}","The Heat Tyrant is trying to annex {p}","The king of warm afternoons has demanded custody of {p}","The Heat Tyrant has nominated {p} for his royal cabinet",
 "The Heat Tyrant has challenged {p} to a theatrical showdown","The Heat Tyrant wants naming rights to {p}","Our overheated antagonist has commissioned a statue of {p}","The Heat Tyrant is holding a fictional auction for {p}",
 "The Heat Tyrant has declared {p} the pinnacle of his empire","The Heat Tyrant is auditioning {p} for his summer blockbuster","The Heat Tyrant has written a manifesto about {p}","The Heat Tyrant has claimed the royal throne for {p}",
 "The Heat Tyrant has demanded a dramatic tribute to {p}","The Heat Tyrant is campaigning for control of {p}","The Heat Tyrant has opened fictional negotiations over {p}","The Heat Tyrant is recruiting {p} for a lavish parade"),
 ("the ice cube tray","the popsicle","the electric fan","the lemonade stand","the shady bench","the freezer","the sun umbrella","the cold soda","the swimming float","the ceiling fan","the chilled watermelon","the picnic cooler","the ice cream cone","the cotton shirt","the window blinds","the chocolate bar"),
 ("The popsicles demand a recount.","The ice cubes are unimpressed.","The lemonade committee objects.","The fans want overtime.","The freezer refuses to comment.","The ice cream lobby is taking notes.","The patio umbrella wants diplomatic immunity.","The shade delegation is skeptical.")),
 "studio":("Lady Sunshine","sun",(
 "Lady Sunshine has proposed a fictional studio takeover featuring {p}","The Snow Devil has written a comedy sketch about {p}","The weather cast is holding auditions for {p}","The weather villains are fighting for billing alongside {p}",
 "Lady Sunshine has commissioned a theatrical portrait of {p}","The Snow Devil has demanded a starring role for {p}","Our studio characters have reserved the red carpet for {p}","The weather cast has nominated {p} for a fictional award",
 "Lady Sunshine is rehearsing a victory speech about {p}","The Snow Devil has opened negotiations over {p}","The weather cast is producing a ridiculous musical starring {p}","The studio characters have scheduled a fictional summit about {p}",
 "Lady Sunshine has invited {p} to the studio gala","The Snow Devil has requested a ceremonial tribute to {p}","The weather cast is debating naming rights to {p}","Our fictional studio crew has declared a holiday for {p}"),
 ("the world map","the globe","the geography textbook","the studio desk","the pointer","the atlas","the teleprompter","the studio microphone","the camera","the map legend","the compass","the map stand","the swivel chair","the green screen","the studio clock","the chart"),
 ("The geography department formally objects.","The camera crew is asking for overtime.","The map department wants royalties.","The studio furniture is unimpressed.","The globe is requesting a lawyer.","The producers demand a rehearsal.","The control room has no comment.","The teleprompter calls this a plot twist."))
}
DRAMA_SLOTS_PER_HOUR=32
DRAMA_VARIANTS_PER_KIND=8192
# Two independent, weather-specific prop banks and 32 complete one-sentence
# comic structures: 8,192 complete jokes per category. No detachable stock
# punchline can recur from one edition to the next.
DRAMA_SECOND_PROPS={
 "snow":("a penguin in earmuffs","a shivering garden gnome","a cocoa salesman","a talking snowman","a mitten merchant","a flannel tailor","a blanket inspector","a woolly mammoth","a bespectacled reindeer","a hibernating bear","a sweater salesman","a scarf collector","a snowflake accountant","a slipper detective","a disgruntled polar bear","a retired sled dog"),
 "rain":("a frog in a raincoat","a duck with a briefcase","a puddle inspector","a soggy mailman","a rubber boot salesman","a drenched garden gnome","an umbrella repairman","a paper boat captain","a theatrical raindrop","a disgruntled earthworm","a wiper mechanic","a rain barrel collector","a duckling with a clipboard","a soggy scarecrow","a raincoat tailor","a moody goldfish"),
 "sun":("a sunbathing garden gnome","a sunflower with sunglasses","a solar panel salesman","a patio furniture dealer","a suntan lotion salesman","a flower cart driver","a lawn chair inspector","a butterfly in a tuxedo","a lizard with a beach umbrella","a picnic basket salesman","a sun visor designer","a gardener with a megaphone","a sunglasses collector","a rooster with a sunhat","a hummingbird in a bow tie","a hammock salesman"),
 "gray":("a cloud in a trench coat","a gloomy houseplant","a gray paint salesman","a disgruntled window washer","a curtain inspector","a shadow detective","a puzzled photographer","a lampshade salesman","a silver lining merchant","a suspicious weather vane","a fog-free cloud sculptor","a sleepy office plant","a moody landscape painter","a gray sweater designer","a theater lighting technician","a cloudy-day poet"),
 "night":("a moonwalking owl","a sleepy astronomer","a cricket in a tuxedo","a raccoon with a flashlight","a telescope salesman","a moth in sunglasses","a star chart collector","a night shift gardener","a constellation artist","a drowsy moon poet","a nighttime camera operator","a midnight radio host","a sleepy planetarium guide","a nocturnal violinist","a nightstand inspector","a yawning stargazer"),
 "heat":("a melting ice cream mascot","a popsicle salesman","a disgruntled ice vendor","a lemonade entrepreneur","a lizard in a sunhat","a sweating garden gnome","a freezer repairman","a fan salesman","a watermelon merchant","a picnic cooler inspector","a chocolate sculptor","a shade-tree broker","a sun umbrella salesman","a pool float designer","a thermos collector","a sunburnt cartoon cactus"),
 "studio":("a globe salesman","a confused cartographer","a geography teacher","a map collector","a weather studio intern","a compass repairman","a tropical postcard artist","a geography quiz champion","a world atlas editor","a map pointer salesman","a studio floor manager","a globe-polishing robot","a camera operator in slippers","a travel brochure designer","a studio mascot","a confused mapmaker")
}
DRAMA_HERO={
 "snow":"The Snow Devil","rain":"The Rain Duchess","sun":"Lady Sunshine",
 "gray":"The cloud parliament","night":"The moon","heat":"The Heat Tyrant","studio":"The weather cast"
}
DRAMA_STRUCTURES=(
 "{h} has hired {q} to negotiate exclusive rights to {p}.",
 "Imagine {q} trying to persuade {h} to surrender {p}.",
 "{h} just offered {q} a lifetime membership in the fan club for {p}.",
 "Somewhere {q} is demanding that {h} return {p}.",
 "{q} has opened a museum dedicated entirely to {p}, with {h} as curator.",
 "In our imaginary universe, {h} and {q} are battling over {p}.",
 "{h} has entered {p} in a talent contest judged by {q}.",
 "{q} just challenged {h} to a staring contest for ownership of {p}.",
 "The fictional headline tonight involves {p}, {q}, and a very dramatic appearance by {h}.",
 "{h} is auditioning {q} for the starring role in a musical about {p}.",
 "{q} is offering guided tours of {p}, which {h} has declared a monument.",
 "{h} has commissioned {q} to design a ridiculously elaborate throne for {p}.",
 "In the weather theater, {p} has been put under the supervision of {q} by {h}.",
 "{q} deserves an award for surviving the elaborate spectacle {h} planned around {p}.",
 "{h} wants {q} to build an entire theme park around {p}.",
 "{q} has sent {h} a bill for the ceremonial unveiling of {p}.",
 "{p} is the subject of an outrageous fictional documentary narrated by {q}.",
 "You could probably sell tickets to watch {q} attempt to carry off {p}.",
 "Apparently {q} is conducting top-secret rehearsals for a parade featuring {p}.",
 "The imaginary auction for {p} has one very determined bidder: {q}.",
 "{q} is plotting to make {p} the centerpiece of a spectacular stage show.",
 "Today's ridiculous subplot features {q} trying to get an autograph from {p}.",
 "If this were an awards show, {q} would present the grand prize to {p}.",
 "{q} is demanding a standing ovation before the curtain rises on {p}.",
 "The grand fictional adventure of {q} has been interrupted by a dispute over {p}.",
 "In a completely absurd plot twist, {q} is the self-appointed guardian of {p}.",
 "{q} is trying to launch a luxury brand inspired entirely by {p}.",
 "Somebody should tell {q} that {p} is not an appropriate presidential campaign manager.",
 "The imaginary opera about {p} has a surprise lead performer: {q}.",
 "{q} has requested a red carpet and a brass band for the arrival of {p}.",
 "The fictional morning paper is running a front-page interview with {q} about {p}.",
 "Nobody expected {q} to become the world's foremost authority on {p}."
)
DRAMA_KIND_STRUCTURES={
 "snow":(
 "{h} has cornered the market on {p}, but {q} is organizing a winter resistance.",
 "The Snow Devil's latest empire has one weakness: {p}, defended by {q}.",
 "{q} has proposed a treaty exchanging {p} for a little peace from {h}.",
 "{h} is holding {p} hostage in a cartoon castle until {q} pays up in cocoa.",
 "{p} has become priceless after {q} announced a fictional bidding war on winter comforts.",
 "{q} has commissioned a heated fortress around {p} to foil the Snow Devil.",
 "The Snow Devil thinks she owns winter, until {q} shows up with {p}.",
 "The battle for warm toes has reached absurd proportions, with {q} guarding {p}.",
 "{h} is offering a royal bounty on {p}, and {q} intends to collect.",
 "{q} has founded a rival kingdom where {p} is the crown jewel.",
 "{p} is apparently the only thing standing between the Snow Devil and a victory parade led by {q}.",
 "{q} has hired a team of cartoon penguins to defend {p} from the Snow Devil.",
 "The Snow Devil's grand plan fell apart when {q} arrived carrying {p}.",
 "{q} is making a fortune selling imaginary insurance against the Snow Devil stealing {p}.",
 "The blanket economy has gone completely berserk because {q} bought {p}.",
 "{h} has demanded a winter coronation, but {q} insists the crown belongs to {p}."
 ),
 "rain":(
 "{h} is plotting to turn {p} into a royal yacht, with {q} at the helm.",
 "{q} is building a puddle empire on the back of {p}.",
 "{h} has launched a nationwide fictional umbrella convention starring {q} and {p}.",
 "{q} has entered {p} in a windscreen-wiper beauty pageant.",
 "The raincoat industry may never recover from {q} trying to sell {p} as couture.",
 "{h} has decreed that {p} deserves a moat designed by {q}.",
 "{q} just offered waterproofing lessons to {p} at the Rain Duchess's palace.",
 "The Rain Duchess's royal navy has one new flagship: {p}, captained by {q}.",
 "{q} is trying to convert {p} into a luxury floating resort.",
 "{h} would like to appoint {q} ambassador to the sovereign nation of {p}.",
 "The puddle parliament has unanimously nominated {q} to protect {p}.",
 "{q} is writing a tragic opera about {p} and the tyranny of damp socks.",
 "{h} has opened a cartoon car wash where {q} polishes {p}.",
 "{q} has challenged the Rain Duchess to a splashing contest for {p}.",
 "The umbrella empire has announced a takeover of {p}, with {q} handling negotiations.",
 "{q} thinks every royal rain parade ought to feature {p} on a silver float."
 ),
 "sun":(
 "{h} is planning a glorious comeback tour with {q} carrying {p}.",
 "{q} has challenged {h} to a contest for the best seat beside {p}.",
 "The sunglasses economy is celebrating after {q} discovered the radiant glory of {p}.",
 "{h} has ordered a sparkling crown for {p}, designed by {q}.",
 "{q} wants to make {p} the official mascot of the sunshine revolution.",
 "The clouds have surrendered to a spectacular victory parade starring {q} and {p}.",
 "{h} is dedicating her next sunny-day anthem to {q} and {p}.",
 "{q} has proclaimed {p} a landmark in the grand history of sunshine.",
 "The lawn chair lobby has thrown its support behind {q} and {p}.",
 "{h} has built a fictional palace out of sunbeams for {q} and {p}.",
 "{q} is petitioning the sun to give {p} its own star on the walk of fame.",
 "Lady Sunshine's fan club has elected {q} to lead a parade honoring {p}.",
 "{q} just challenged the cloud parliament to explain why {p} deserves no sunlight.",
 "{h} is presenting an imaginary sunshine scholarship to {q} for outstanding work with {p}.",
 "{q} has invested the entire fictional sunglasses fortune in {p}.",
 "{h} is staging an unprecedented triumph for {p}, with {q} playing the trumpet."
 ),
 "gray":(
 "The cloud parliament has seized the theatrical spotlight, leaving {q} to negotiate for {p}.",
 "{q} is searching for Lady Sunshine behind {p} in a very low-budget detective movie.",
 "The clouds have launched a fictional gray empire, with {q} in charge of {p}.",
 "{q} is trying to sell {p} as a revolutionary new shade of gray.",
 "Lady Sunshine has filed a dramatic appeal on behalf of {q} and {p}.",
 "{q} is demanding a silver lining on the warranty for {p}.",
 "The cloud brigade has nominated {q} to draw a curtain across {p}.",
 "{q} suspects that the clouds have hidden the sunshine inside {p}.",
 "Lady Sunshine's understudy is {q}, who arrived carrying {p}.",
 "The gray kingdom has announced a bizarre fashion week starring {q} and {p}.",
 "{q} has promised a spectacular return of color to {p} in a fictional campaign.",
 "The clouds are staging a melodrama starring {p}, directed by {q}.",
 "{q} just sent the cloud parliament a formal request for better lighting on {p}.",
 "The gloomy theater has booked {q} for a solo performance beside {p}.",
 "Lady Sunshine's fictional rescue mission begins with {q} and {p}.",
 "{q} has made a fortune selling imaginary sunshine subscriptions through {p}."
 ),
 "night":(
 "The moon has promoted {q} to chief lighting officer in charge of {p}.",
 "{q} is mounting an expedition across the imaginary lunar surface with {p}.",
 "The stars have reserved an exclusive backstage pass for {q} and {p}.",
 "{q} is trying to spot a constellation that looks exactly like {p}.",
 "The moon's fictional Hollywood premiere features {q} emerging from behind {p}.",
 "{q} just asked the stars to switch on a spotlight for {p}.",
 "The midnight orchestra has hired {q} to perform a concerto for {p}.",
 "{q} is negotiating a movie deal about the secret nightlife of {p}.",
 "The moon is presenting a lifetime achievement award to {q} for services to {p}.",
 "{q} claims to have discovered a new imaginary planet entirely made of {p}.",
 "The stars have nominated {q} to guard {p} until sunrise.",
 "{q} is starting a midnight fan club dedicated to {p}.",
 "The celestial lighting department has misplaced its spotlight, and {q} is investigating {p}.",
 "{q} has booked the entire fictional Milky Way for a party honoring {p}.",
 "The moon has reserved a seat beside {p} for the night shift's celebrity, {q}.",
 "{q} is trying to convince the night sky that {p} is the next big star."
 ),
 "heat":(
 "The Heat Tyrant has challenged {q} to a duel over {p} in a cartoon palace.",
 "{q} is building a fictional refrigerator empire around {p}.",
 "The ice cube economy has rallied behind {q} and {p}.",
 "{h} has declared {p} the crown jewel of summer and {q} its guardian.",
 "{q} is negotiating with the Heat Tyrant for diplomatic immunity for {p}.",
 "The popsicle rebellion has nominated {q} to defend {p}.",
 "{h} is attempting a spectacular takeover of {p}, but {q} has other plans.",
 "{q} is launching an imaginary cooling-off resort centered on {p}.",
 "The Heat Tyrant's throne has been challenged by {q} wielding {p}.",
 "{q} is demanding a national monument to the inventor of {p}.",
 "The shade kingdom has appointed {q} to lead a parade celebrating {p}.",
 "{q} is applying for a fictional patent on an invention inspired by {p}.",
 "The Heat Tyrant has booked {q} for a show called Revenge of {p}.",
 "{q} has promised to build a palace for {p} entirely out of imaginary ice.",
 "The lemonade market has gone wild after {q} demanded ownership of {p}.",
 "{q} has nominated {p} for a summer hero award, much to the Heat Tyrant's dismay."
 ),
 "studio":(
 "{q} has submitted a fictional map amendment demanding a continent named after {p}.",
 "The world desk is preparing a ludicrous expedition led by {q} and financed with {p}.",
 "{q} is trying to convince the studio cast that {p} deserves its own time zone.",
 "A fictional international summit stars {q}, who arrived carrying {p}.",
 "{q} has proposed a grand world tour for {p}, with all the characters as tour guides.",
 "The studio's imaginary geography award goes to {q} for a documentary about {p}.",
 "{q} is trying to fit an entire imaginary planet into {p}.",
 "The world map has been nominated for a starring role alongside {q} and {p}.",
 "{q} has volunteered to navigate a fictional round-the-world voyage using {p}.",
 "The weather characters are debating a world tour designed by {q} around {p}.",
 "{q} insists the international weather desk needs a monument to {p}.",
 "The globe's fictional tourism campaign features {q} advertising {p}.",
 "{q} has announced a ridiculous world record involving {p}.",
 "The cartography department is filming a comedy with {q} as the explorer of {p}.",
 "The studio's fictional travel agency is promoting a journey to meet {q} and admire {p}.",
 "{q} has declared the world's most spectacular souvenir to be {p}."
 )
}
def verify_snow_devil_copy(kind,text):
 # Canon: the Snow Devil is a woman. A generated single-villain snow cue
 # (or a shared cue naming her) must not contain ambiguous masculine
 # pronouns or characterize her as male. Reject, never globally rewrite:
 # other characters, forecast facts and recorded editions remain untouched.
 if kind=="snow" or re.search(r"\bsnow devil\b",text,re.I):
  if re.search(r"\b(?:he|him|his|himself)\b",text,re.I) or re.search(r"\bsnow devil\s+(?:is|was|remains|became)\s+(?:(?:a|an|the)\s+)?(?:man|male|boy|king|prince)\b",text,re.I):
   raise ValueError("Snow Devil continuity: use she/her/hers or her name; avoid ambiguous masculine pronouns")
def drama_line(kind,air,cue):
 # Bijection on (hour mod 256,cue mod 32): end=(11h+c) mod 32,
 # key=(109h+14c) mod 256. For a given end, 109-154=-45 is
 # odd, so h mod 32 is recoverable and then the whole hour is unique.
 assert 0<=cue<DRAMA_SLOTS_PER_HOUR
 _,_,_,props,_=DRAMA[kind]
 others=DRAMA_SECOND_PROPS[kind]
 assert len(props)==len(others)==16 and len(DRAMA_STRUCTURES)==32
 hour=int(air.timestamp()//3600)
 end=(hour*11+cue)%32
 key=(hour*109+cue*14)%256
 k=key+256*end
 structure=DRAMA_KIND_STRUCTURES[kind][end] if end<16 else DRAMA_STRUCTURES[end]
 text=structure.format(h=DRAMA_HERO[kind],p=props[key//16],q=others[key%16])
 verify_snow_devil_copy(kind,text)
 return text[0].upper()+text[1:],f"v2:{kind}:{k}"
def drama(city,periods,air,desk,turn=0):
 if desk==5 or not city.get("comedyClear") or not periods:return None
 for q in periods:
  if not 15<=q["temp"]<=90:return None
  detail=q.get("detail","")
  # An explicit low-accumulation sentence is ordinary snow, not itself
  # an official hazard. Preserve every other safety exclusion.
  if re.search(r"snow|flurr",q["conditions"],re.I):
   detail=re.sub(r"\b(?:new )?snow accumulation of less than (?:half an|a half) inch possible\b\.?|\blittle or no snow accumulation expected\b\.?","",detail,flags=re.I)
  if re.search(r"heavy|thunder|severe|freez|ice|blizzard|fog|flood|sleet|hurricane|tornado|windy|danger|gust|accumulat|squall|hail|frost|blowing|advisory|warning|watch",q["conditions"]+" "+detail,re.I):return None
  if max([int(x) for x in re.findall(r"\d+",q.get("wind",""))] or [0])>=20:return None
 q=periods[-1];c=q["conditions"].lower()
 kind="snow" if "snow" in c or "flurr" in c or q["temp"]<=32 else "rain" if "rain" in c or "shower" in c else "heat" if q["temp"]>=80 else "gray" if "cloudy" in c and "sunny" not in c else "sun" if "sunny" in c or "clear" in c and q["day"] else "night" if "clear" in c and not q["day"] else None
 if kind is None:return None
 name,asset,*_=DRAMA[kind]
 actual_snow=bool(re.search(r"snow|flurr",c))
 headlines={"snow":"SNOW DEVIL ON THE PROWL","rain":"RAIN DUCHESS MAKES HER MOVE","sun":"LADY SUNSHINE TRIUMPHS","gray":"THE CLOUD PARLIAMENT TAKES OVER","night":"THE MOON TAKES THE SPOTLIGHT","heat":"THE HEAT TYRANT TAKES THE STAGE"}
 headline=headlines[kind]
 text,_=drama_line(kind,air,turn)
 chance=None
 if actual_snow:
  headline="SNOW DEVIL ATTACK PLANNED"
 elif kind=="rain" and type(q.get("chance")) in (int,float) and 0<=q["chance"]<=100:
  chance=round(q["chance"])
  headline=f"RAIN DUCHESS SAYS {chance}% CHANCE"
 return dict(name=name,asset=asset,text=text,headline=headline,eotw=actual_snow,kind=kind,chance=chance)
def drama_caption(art):
 if art.get("eotw") is True:
  return "HUNKER DOWN | "+art["headline"],"EOTW = END OF THE WORLD | SWC HUMOR",True
 return art.get("headline",art["name"].upper()),"",False

def editorial_dramas(index,air,city=None,periods=None,national=None):
 # Humor belongs beside the verified benign period, not beside a hazard.
 # A local alert or unknown local alert state still excludes weather jokes.
 if index==5:return []
 if index==4:
  # Only studio-cast humor here: international model temperatures do not
  # establish the absence of local warnings or dangerous conditions.
  text,_=drama_line("studio",air,0)
  return [dict(name="Snow Devil" if text.startswith("The Snow Devil") else "Lady Sunshine",asset="snow" if text.startswith("The Snow Devil") else "sun",kind="studio",text=text,anchor="Let's see what the forecast looks like around the world.")]
 choices=[(s,s["periods"][:1]) for s in national] if national is not None else [(city,periods or [])] if city else []
 bits=[]
 for s,ps in choices:
  for q in ps:
   bit=drama(s,[q],air,index,len(bits))
   if bit:
    bits.append(dict(bit,anchor=("In "+s["city"]+", " if national is not None else "")+words(q)))
 return bits
def editorial_drama(index,air,city=None,periods=None,national=None):
 bits=editorial_dramas(index,air,city,periods,national)
 return bits[0] if bits else None

def finalize_eotw_narration(reports,air):
 # One edition-wide cue sequence; deterministic retries keep the same lines.
 # The first actual snow cue gets the single spoken EOTW definition.
 cue=0
 snow_count=0
 used=set()
 for report in reports:
  for bit in report.get("dramas",[]):
   kind=bit["kind"]
   text,key=drama_line(kind,air,cue)
   assert key not in used
   used.add(key)
   bit["dramaId"]=key
   if kind=="studio":
    bit["name"]="Snow Devil" if text.startswith("The Snow Devil") else "Lady Sunshine"
    bit["asset"]="snow" if bit["name"]=="Snow Devil" else "sun"
   if bit.get("eotw") is True:
    if snow_count==0:
     text+=" E O T W means End of the World. That's SWC weather humor, not an official alert."
    snow_count+=1
   if kind=="rain" and bit.get("chance") is not None:
    text+=f" The official precipitation chance is {bit['chance']} percent."
   bit["text"]=text
   cue+=1
  if report.get("dramas"):report["drama"]=report["dramas"][0]

def test_drama_deck(air):
 # The actual Dec 18 1 PM Central cue was found in the admitted edition.
 # Preserve its wording, slot and ID apart from the erroneous pronoun.
 exact_air=stamp("2026-12-18T19:00:00Z")
 assert drama_line("snow",exact_air,13)==("The Snow Devil thinks she owns winter, until a flannel tailor shows up with the winter coat.","v2:snow:1765")
 for kind,text in (("snow","The Snow Devil thinks he owns winter."),("snow","The Snow Devil appointed him to his cabinet."),("snow","The Snow Devil is a man."),("studio","The Snow Devil has invited him."),("studio","The Snow Devil is a prince."),("snow","Our frosty antagonist crowned himself.")):
  try:verify_snow_devil_copy(kind,text)
  except ValueError:pass
  else:raise AssertionError((kind,text))
 for text in ("The Snow Devil thinks she owns winter.","The Snow Devil is protecting her cabinet.","The crown is hers.","The Snow Devil has hired a cocoa salesman."):
  verify_snow_devil_copy("snow",text)
 verify_snow_devil_copy("heat","The Heat Tyrant has nominated the fan for his royal cabinet.")
 # Also protect the retained legacy templates, including the two bad
 # possessive pronouns, in addition to every fully generated deck entry.
 for text in DRAMA["snow"][2]:
  verify_snow_devil_copy("snow",text)
 for text in DRAMA["studio"][2]:
  verify_snow_devil_copy("studio",text)
 # Enumerate actual complete strings, not hypothetical permutations.
 catalog=set()
 for kind in DRAMA:
  lines=set()
  for hour in range(256):
   t=air+dt.timedelta(hours=hour)
   for cue in range(DRAMA_SLOTS_PER_HOUR):
    text,key=drama_line(kind,t,cue)
    assert text not in lines,(kind,key)
    lines.add(text)
  assert len(lines)==DRAMA_VARIANTS_PER_KIND
  assert not (catalog & lines)
  catalog.update(lines)
 assert len(catalog)==57344
 # Simulate the maximum cue load with each category for 48 hours;
 # the deck enumeration above also covers any mixed category assignment.
 for kind in DRAMA:
  reports=[dict(dramas=[dict(kind=kind,eotw=kind=="snow") for _ in range(4)]) for _ in range(7)]
  finalize_eotw_narration(reports,air)
  bits=[b for r in reports for b in r["dramas"]]
  assert len({b["text"] for b in bits})==28
  assert len({b["dramaId"] for b in bits})==28
  assert all(drama_line(kind,air,i)[0].count(".")==1 for i in range(28))
  # Prohibit detachable stock sentences and verify uniqueness across 48 hours.
  recent=[drama_line(kind,air+dt.timedelta(hours=h),c)[0] for h in range(48) for c in range(32)]
  assert len(set(recent))==48*32
  assert all(line.count(".")==1 for line in recent)
  assert sum("End of the World" in b["text"] for b in bits)==(1 if kind=="snow" else 0)
 print("Verified 57,344 unique complete lines; 256-hour collision-free deck per category")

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
  d=DESKS[i];intro=f"I'm {d[1]} with Stevens Weather Center.";bits=editorial_dramas(i,air,city,periods,national);data.append(dict(id=d[0],name=d[1],voice=d[2],lang=d[3],title=d[4],portrait=d[5],lines=lines,intro=intro,script=script,source=src,serious=i==5,drama=bits[0] if bits else None,dramas=bits))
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
 import studio_cast
 portrait=out/"portrait.png"
 production=stamp(j["airAt"])
 framing="full" if (production.astimezone(CT).hour+index)%2==0 else "half"
 tts=Kokoro(str(models/"kokoro-v1.0.onnx"),str(models/"voices-v1.0.bin"))
 speed=delivery_speed(d["id"])
 intro,rate=tts.create(pronunciation(d["intro"]),voice=d["voice"],lang=d["lang"],speed=speed)
 assert rate==24000
 intro=np.asarray(intro,dtype=np.float32)
 assert len(intro)>2*rate and np.max(np.abs(intro))>.02
 # Separate complete sentences into actual speech cues, never arbitrary visual timers.
 sentences=re.split(r"(?<=[.!?])\s+(?=[A-Z])",d["script"])
 chunks=[intro]; cues=[("intro",0,len(intro)/rate)]
 bits=d.get("dramas",[]) or ([d["drama"]] if d.get("drama") else [])
 assert not (d["serious"] and bits),"No comedy in serious coverage"
 after={}
 for k,bit in enumerate(bits):
  anchor=bit.get("anchor")
  pos=next((i for i,s in enumerate(sentences) if anchor and anchor in s),len(sentences)-1 if not anchor else None)
  if pos is None:continue
  if index in (0,1,2,6) and pos+1<len(sentences) and sentences[pos+1].startswith(("The wind ","Expect ","Winds should stay calm.")):pos+=1
  after.setdefault(pos,[]).append(k)
 for i,phrase in enumerate(sentences):
  body,body_rate=tts.create(pronunciation(phrase),voice=d["voice"],lang=d["lang"],speed=speed)
  body=np.asarray(body,dtype=np.float32);assert body_rate==rate and np.max(np.abs(body))>.02
  start=sum(len(x) for x in chunks)/rate
  chunks.append(np.zeros(rate//5,dtype=np.float32));chunks.append(body)
  cues.append(("forecast",i,sum(len(x) for x in chunks)/rate-start))
  for k in after.get(i,[]):
   body,body_rate=tts.create(pronunciation(bits[k]["text"]),voice=d["voice"],lang=d["lang"],speed=speed)
   body=np.asarray(body,dtype=np.float32);assert body_rate==rate and np.max(np.abs(body))>.02
   chunks.extend([np.zeros(rate//5,dtype=np.float32),body]);cues.append(("drama",k,(len(body)+rate//5)/rate))
 audio=np.concatenate(chunks)
 assert rate==24000 and audio.ndim==1 and np.isfinite(audio).all() and np.max(np.abs(audio))>.02
 duration=len(audio)/rate;assert 8<duration<150
 pace=routine_pace_factor(d["id"],d["serious"],duration,len(intro)/rate)
 if pace>1:
  body=audio[len(intro):]
  paced=np.frombuffer(paced_body_bytes(body.astype("<f4").tobytes(),rate,pace),dtype="<f4")
  assert len(paced)>0 and np.isfinite(paced).all() and np.max(np.abs(paced))>.02
  assert abs(len(paced)/rate-len(body)/rate/pace)<.25
  ratio=len(paced)/len(body)
  cues=[cues[0]]+[(kind,k,seconds*ratio) for kind,k,seconds in cues[1:]]
  audio=np.concatenate([intro,paced]);duration=len(audio)/rate
 import studio_scene
 chosen=studio_scene.camera(d['id'],production)
 on_camera=len(intro)/rate
 if chosen and index in (0,2) and d["lines"][0] in CITIES:
  framing=chosen
  on_camera=studio_scene.take(cues,12.6)
 speech=out/"speech.wav";sf.write(speech,audio[:round(rate*on_camera)],rate)
 assert torch.version.cuda is None and renderers.torch_device()=="cpu"
 torch.set_num_threads(2);torch.set_num_interop_threads(1)
 rawvid=out/"avatar.mp4"
 look=studio_cast.animate(d["id"],production,framing,portrait,rawvid,
    lambda:Avatar(str(portrait),renderer="realtime",network_backend="onnx").speak(str(speech),str(rawvid),emotion="neutral",head_motion=.8,gestures="auto",seed=12))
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
 def plate(kind,idx,path):
  im=Image.new("RGB",(1920,1080),"#102b46");dr=ImageDraw.Draw(im)
  dr.rectangle(box((0,0,1280,105)),fill="#081a2c")
  im.paste(logo,(device_px(22),(device_px(105)-logo.height)//2),logo)
  fit(dr,(220,22),"STEVENS WEATHER CENTER",1030,34,bold=True)
  fit(dr,(221,65),j["label"]+"  |  "+d["title"].upper(),1029,21,"#87d9ff")
  dr.rectangle(box((20,118,526,625)),fill="#1c405f",outline="#58bceb",width=5)
  if kind=="drama":
   art=bits[idx]
   try:
    asset=art["asset"]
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
   for city,lat,lon in points:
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
  lines=d["lines"];y=135
  active=None
  # Highlight the row corresponding to the spoken forecast when its text is present.
  if kind=="forecast":
   phrase=sentences[idx].lower()
   for k,line in enumerate(lines):
    label=line.split(":")[0].split(" | ")[0].lower()
    if len(label)>2 and re.search(r"(?<!\w)"+re.escape(label)+r"(?!\w)",phrase):active=k;break
  for k,line in enumerate(lines):
   dr.rounded_rectangle(box((540,y,1255,y+61)),radius=12,fill="#235c80" if kind=="forecast" and k==active else "#122b43")
   fit(dr,(555,y+17),line,680,23,"white",k==active);y+=68
   assert y<=620
  dr.rectangle(box((0,640,1280,720)),fill="#081a2c")
  fit(dr,(30,650),"RECORDED "+stamp(j["capturedAt"]).astimezone(CT).strftime("%b %d %I:%M %p %Z")+" | OFFICIAL WEATHER SOURCES",1200,22,"#ffd397",True)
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
 command=["ffmpeg","-nostdin","-v","error","-y","-i",bg,"-i",rawvid,"-i",out/"mix.wav"]
 camera=look['framing']
 if camera in ('desk','wall'):
  city,lat,lon=points[0]
  periods=j['forecasts'][city]['periods']
  rows=periods[3:7] if index==2 else periods[:3]
  assert all(short_line(p) in d['lines'] for p in rows)
  wall=cairosvg.svg2png(url=str(mapfile),output_width=1000,output_height=656)
  image=studio_scene.board(Image.open(out/'plate-000.png'),camera,d['name'],city,
          [(p['period'],p['temp'],p['conditions']) for p in rows],wall,project(lon,lat,False))
  path=out/'studio.png';image.save(path)
  command.extend(['-i',path])
  show=min(on_camera,n/25)
  look.update(cameraSeconds=round(show,3),city=city)
  filters=f"[0:v][3:v]overlay=0:0:enable='lt(t,{show:.6f})'[base];"+studio_scene.layout(camera,show).replace('[0:v]','[base]')
 else:
  filters=f"[1:v]fps=25,scale=750:674:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=750:674:(ow-iw)/2:(oh-ih)/2:color=0x081733,setsar=1[host];[0:v][host]overlay=34:182:repeatlast=0:eof_action=pass:enable='lt(t,{min(on_camera,n/25):.6f})',format=yuv420p[v]"
 call(command+["-filter_complex_threads","1","-filter_complex",filters,"-map","[v]","-map","2:a:0","-t",f"{duration:.3f}","-c:v","libx264","-threads","2","-preset","veryfast","-crf","21","-c:a","aac","-ar","48000","-ac","2","-b:a","128k","-movflags","+faststart",final])
 call(["ffmpeg","-v","error","-xerror","-i",final,"-f","null","-"])
 receipt=dict(desk=d["id"],wardrobe=look,edition=j["id"],duration=duration,voice=d["voice"],speechSpeed=speed,routineBodyTempo=round(pace,6),animatedFrames=n,changedFrames=changes,music=not d["serious"],audioMix=audio_mix,presentation=("studio-"+camera if camera in ('desk','wall') else "animated-intro-dynamic-weather-graphics"),visualCues=len(cues),logoSha="173bfd58a65747f783873f0df45e2bace7ebb6bb",comedy=any(k=="drama" for k,_,_ in cues),bytes=final.stat().st_size,sha256=sha(final))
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
 filt="[0:v]crop=1070:600:300:145,scale=976:-2,format=yuv420p,pad=1920:1080:(ow-iw)/2:98:color=0x081a2c,setsar=1,drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text='Hourly Forecast':fontcolor=white:fontsize=111:x=(w-tw)/2:y=765,drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:text='STEVENS WEATHER CENTER':fontcolor=0x87d9ff:fontsize=42:x=(w-tw)/2:y=912,format=yuv420p[v]"
 call(["ffmpeg","-nostdin","-v","error","-y","-loop","1","-framerate","25","-i",logo,"-i",sound,"-filter_complex_threads","1","-filter_complex",filt,"-map","[v]","-map","1:a:0","-t","3","-c:v","libx264","-threads","2","-preset","veryfast","-crf","21","-c:a","aac","-ar","48000","-ac","2","-b:a","128k","-movflags","+faststart",v])
 probe=json.loads(sp.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(v)]))
 assert [(v["width"],v["height"]) for v in probe["streams"] if v["codec_type"]=="video"]==[(1920,1080)]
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
 print("ASSEMBLY: seven desk identities and digests verified",flush=True)
 # Recheck urgent warning identities and NHC status before publishing candidate.
 print("ASSEMBLY: checking current official alerts",flush=True)
 current=alerts()
 print("ASSEMBLY: current official alerts fetched",flush=True)
 def urgent(rows):return {x["id"] for x in rows if x["priority"][0] or x["priority"][1]==4}
 assert urgent(current)==urgent(j["alerts"]),"Urgent alert change; fresh weather required"
 assert narrated_warnings_current(j["alerts"],current),"Narrated warning change; fresh weather required"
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
 elif mode=="test":check_plan()
 elif mode=="test-opening":
  import tempfile
  with tempfile.TemporaryDirectory() as d:
   v,r=hourly_opening(pl.Path(d));print("VERIFIED 3 SECOND OPENING",json.dumps(r))
 elif mode=="capture":capture(pl.Path(a[2]),stamp(a[3]),a[4])
 elif mode=="render":render(pl.Path(a[2]),int(a[3]),pl.Path(a[4]),pl.Path(a[5]))
 elif mode=="assemble":assemble(pl.Path(a[2]),pl.Path(a[3]),pl.Path(a[4]))
 else:raise ValueError(mode)
