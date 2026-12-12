"""Bounded emergency seven-presenter recovery. Public inputs only; no credentials."""
import datetime as dt, hashlib, json, math, os, pathlib, re, subprocess as sp, sys, wave, concurrent.futures as cf, textwrap
from zoneinfo import ZoneInfo
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
UTC=dt.timezone.utc
CT=ZoneInfo("America/Chicago")
SITE="https://stevensweathercenter.com"
NWS="https://api.weather.gov"
ROOT=pathlib.Path(__file__).resolve().parent
CAST=[
 ("ava","Ava Hart","ava-hart","af_heart","en-us","Today's weather","876ab9ff9e37092bc18f7c0ddf0e6c30c3756928"),
 ("grant","Grant Mercer","grant-mercer","am_puck","en-us","Next few days","0b58a6fa69b3dae718dd565dd7fd8a4003ad4fda"),
 ("elena","Elena Frost","elena-frost","af_bella","en-us","Extended outlook","2d950417260750df95ef6b69d4b20b9202b367c4"),
 ("noah","Noah Skye","noah-skye","bm_george","en-gb","National weather","c05bb358c58c04758286c40a64487ff7692dc527"),
 ("lila","Lila Stone","lila-stone","bf_emma","en-gb","World weather","d79d052af0fb32f4d06bf24c7f0d631ec25fd9a4"),
 ("tyler","Tyler Gale","tyler-gale","am_onyx","en-us","National weather hazards","124b8fe4e5b8eabb876c30e89cc804d289f6ba6c"),
 ("marina","Marina Cross","marina-cross","af_kore","en-us","Tropical and coastal weather","e7a47fc422563729bf8bd9f5c03bafa5d0cc1f75")]
CITIES=[("Chicago, Illinois",41.8781,-87.6298),("Dallas, Texas",32.7767,-96.797),("Seattle, Washington",47.6062,-122.3321),("New York, New York",40.7128,-74.006),("Miami, Florida",25.7617,-80.1918),("Denver, Colorado",39.7392,-104.9903)]
WORLD=[("London",51.5074,-.1278),("Tokyo",35.6762,139.6503),("Sydney",-33.8688,151.2093),("Toronto",43.6532,-79.3832)]
HOSTS={"api.weather.gov","api.met.no","www.nhc.noaa.gov","stevensweathercenter.com"}
STATES=dict(zip("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split(),"Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Georgia|Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|Washington|West Virginia|Wisconsin|Wyoming|District of Columbia".split("|")))
def now():return dt.datetime.now(UTC)
def stamp(s):
    t=dt.datetime.fromisoformat(s.replace("Z","+00:00"))
    assert t.tzinfo
    return t.astimezone(UTC)
def ct(t):return t.astimezone(CT).strftime("%b %d, %I:%M %p %Z")
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def blob(b):return hashlib.sha1(("blob "+str(len(b))+"\0").encode()+b).hexdigest()
def get(url,limit=30000000,age=600):
    u=urlsplit(url);assert u.scheme=="https" and u.hostname in HOSTS and not u.username and not u.password
    with urlopen(Request(url,headers={"User-Agent":"StevensWeatherCenter/1.0 (https://stevensweathercenter.com)","Cache-Control":"no-cache","Accept":"*/*"}),timeout=20) as r:
        assert r.status==200 and urlsplit(r.url).hostname==u.hostname and int(r.headers.get("Age","0"))<=age
        b=r.read(limit+1)
    assert 0<len(b)<=limit
    return b
def jget(url,age=600):return json.loads(get(url,age=age))
def clean(s,n=2000):
    assert isinstance(s,str) and s.strip()
    s=" ".join(s.split());assert len(s)<=n and s.isprintable()
    return s
def expand(s):
    s=re.sub(r"\b(\d+(?:\.\d+)?)\s*NM\b",r"\1 nautical miles",s)
    return re.sub(r"\b[A-Z]{2}\b",lambda m:STATES.get(m.group(),m.group()),s)
def city(p,t):
    name,lat,lon=p
    url=jget(f"{NWS}/points/{lat},{lon}",age=86400)["properties"]["forecast"]
    assert re.fullmatch(r"https://api\.weather\.gov/gridpoints/[A-Z]{3}/\d+,\d+/forecast",url)
    prop=jget(url,3600)["properties"];issued=stamp(prop["updateTime"])
    assert -300<=(t-issued).total_seconds()<=43200
    periods=[]
    for q in prop["periods"]:
        st,en=stamp(q["startTime"]),stamp(q["endTime"])
        if en<=t:continue
        assert st<en and q["temperatureUnit"]=="F" and type(q["temperature"]) is int and -120<q["temperature"]<150
        periods.append(dict(name=clean(q["name"]),start=st.isoformat(),end=en.isoformat(),temp=q["temperature"],condition=clean(q["shortForecast"]),wind=clean(q["windSpeed"])))
    assert len(periods)>=6 and stamp(periods[0]["start"])<=t+dt.timedelta(hours=1)
    return dict(name=name,source=url,issued=issued.isoformat(),periods=periods)
def model(p,t):
    name,lat,lon=p
    url=f"https://api.met.no/weatherapi/locationforecast/2.0/compact?lat={lat}&lon={lon}"
    prop=jget(url,3600)["properties"];issued=stamp(prop["meta"]["updated_at"])
    assert -300<=(t-issued).total_seconds()<=43200
    q=min(prop["timeseries"],key=lambda x:abs((stamp(x["time"])-t).total_seconds()))
    valid=stamp(q["time"]);assert abs((valid-t).total_seconds())<=5400
    v=q["data"]["instant"]["details"]["air_temperature"];assert type(v) in (int,float) and -90<v<65
    return dict(name=name,temp=round(v*1.8+32),valid=valid.isoformat(),issued=issued.isoformat(),source=url)
def hazards(t):
    j=jget(NWS+"/alerts/active?status=actual",60)
    assert j.get("type")=="FeatureCollection" and not (j.get("pagination") or {}).get("next")
    selected=[]
    for f in j["features"]:
        p=f["properties"];e=p.get("event","")
        if p.get("status")!="Actual" or p.get("messageType") not in ("Alert","Update"):continue
        if not re.search(r"Warning|Watch|Advisory|Emergency",e,re.I) or not re.search(r"weather|storm|snow|wind|flood|tornado|hurricane|freeze|frost|fog|ice|heat|cold|blizzard|avalanche|surf|tsunami|dust|marine|coastal|rip current|fire",e,re.I):continue
        end=min(stamp(p["expires"]),stamp(p.get("ends") or p["expires"]))
        if not stamp(p["effective"])<=t<end:continue
        severity={"Extreme":4,"Severe":3,"Moderate":2,"Minor":1}.get(p.get("severity"),0)
        selected.append(dict(id=p["id"],event=clean(e),area=expand(clean("; ".join(p["areaDesc"].split(";")[:2]))),expires=end.isoformat(),severity=severity))
    return sorted(selected,key=lambda x:(-x["severity"],-int("Warning" in x["event"]),x["id"]))
def wmo(s,t):
    dd,hh,mm=int(s[:2]),int(s[2:4]),int(s[4:])
    v=[]
    for delta in (-31,0,31):
        b=t.replace(day=15)+dt.timedelta(days=delta)
        try:v.append(dt.datetime(b.year,b.month,dd,hh,mm,tzinfo=UTC))
        except ValueError:pass
    return min(v,key=lambda x:abs((x-t).total_seconds()))
def outlook(t):
    rows=jget(NWS+"/products/types/SWO")["@graph"]
    for p in sorted(rows,key=lambda x:x.get("issuanceTime",""),reverse=True)[:20]:
        if p.get("wmoCollectiveId")!="ACUS01" or p.get("issuingOffice")!="KWNS":continue
        try:
            raw=jget(p["@id"])["productText"]
            h=re.search(r"(?m)^\s*ACUS01 KWNS (\d{6})\s*$",raw)
            v=re.search(r"(?im)^\s*Valid\s+(\d{6})Z\s*-\s*(\d{6})Z",raw)
            if not h or not v or not re.search(r"Day 1 Convective Outlook",raw,re.I):continue
            issue=wmo(h[1],t);start=wmo(v[1],t);end=wmo(v[2],t)
            if not (-300<=(t-issue).total_seconds()<=43200 and start<=t<end):continue
            rest=raw[v.end():];m=re.search(r"(?ims)^\s*\.{2,}SUMMARY\.{2,}\s*(.*?)(?=^\s*\.{2,}[^.\n]+\.{2,}|^\s*\$\$|\Z)",rest)
            lead=rest[:m.start()] if m else rest
            found=re.findall(r"\b(MARGINAL|SLIGHT|ENHANCED|MODERATE|HIGH) RISK OF SEVERE THUNDERSTORMS?\b",lead,re.I)
            no=bool(re.search(r"NO SEVERE THUNDERSTORM AREAS FORECAST|NO SEVERE THUNDERSTORMS? (?:ARE|IS) (?:EXPECTED|FORECAST)",lead,re.I))
            if no==bool(found):continue
            levels=["Marginal","Slight","Enhanced","Moderate","High"]
            category="No severe area forecast" if no else max((x.title() for x in found),key=levels.index)
            summary=expand(clean(m[1])) if m else ("No severe thunderstorm area is forecast." if no else "")
            assert summary
            return dict(category=category,summary=summary,issued=issue.isoformat(),expires=end.isoformat(),source=p["@id"])
        except Exception:continue
    raise RuntimeError("Current official SPC day-one outlook unavailable")
def storms(t):
    j=jget("https://www.nhc.noaa.gov/CurrentStorms.json")
    a=j["activeStorms"];assert isinstance(a,list)
    r=[]
    for p in a:
        v=stamp(p["lastUpdate"]);assert -300<=(t-v).total_seconds()<=43200
        k=float(p["intensity"]);assert 0<=k<=250
        r.append(dict(name=clean(p["name"]),classification=clean(p["classification"]),knots=round(k),updated=v.isoformat()))
    return r
def capture(out):
    t=now();assert dt.datetime(2026,12,12,8,0,tzinfo=UTC)<=t<dt.datetime(2026,12,12,11,0,tzinfo=UTC),"Expired one-time recovery"
    with cf.ThreadPoolExecutor(max_workers=12) as pool:
        f=[pool.submit(city,p,t) for p in CITIES];w=[pool.submit(model,p,t) for p in WORLD]
        a=pool.submit(hazards,t);o=pool.submit(outlook,t);n=pool.submit(storms,t)
        cities=[x.result() for x in f];world=[x.result() for x in w];alerts=a.result();spc=o.result();nhc=n.result()
    reports={}
    def add(key,rows,spoken,serious=False):
        name=next(c[1] for c in CAST if c[0]==key)
        reports[key]=dict(rows=rows,spoken="I'm "+name+". "+spoken,serious=serious)
    def serious_periods(ps):
        return any(re.search(r"storm|tornado|hurricane|freez|ice|fog|heavy|blizzard|flood|smoke|dust|hail|danger|extreme|sleet|severe",q["condition"],re.I) or not 10<q["temp"]<100 for q in ps)
    def period(q):return f"{q['name']}: {q['temp']} F, {q['condition']}"
    def speak_period(q):return f"{q['name']}, {q['condition']}, with a forecast temperature of {q['temp']} degrees Fahrenheit."
    for key,c,lo,hi in [("ava",cities[0],0,2),("grant",cities[1],1,4),("elena",cities[2],4,6)]:
        ps=c["periods"][lo:hi];add(key,[c["name"],*map(period,ps),"NWS issued "+ct(stamp(c["issued"]))],f"For {c['name']}, "+" ".join(map(speak_period,ps))+(" Confidence decreases farther into the outlook." if key=="elena" else ""),serious_periods(ps))
    sel=[cities[i] for i in (0,1,2,3,5)]
    add("noah",[c["name"]+": "+period(c["periods"][0]) for c in sel],"Across the United States, selected forecast points: "+" ".join(c["name"]+": "+speak_period(c["periods"][0]) for c in sel),serious_periods([c["periods"][0] for c in sel]))
    add("lila",[f"{p['name']}: {p['temp']} F, model {ct(stamp(p['valid']))}" for p in world],"The MET Norway model estimates temperatures at these locations: "+" ".join(f"{p['name']}, {p['temp']} degrees Fahrenheit." for p in world)+" These are forecast model estimates, not current observations.",False)
    rows=["SPC Day 1: "+spc["category"],"Valid until "+ct(stamp(spc["expires"]))]
    speech="From the National Weather Service, the Storm Prediction Center Day One outlook is: "+spc["category"]+". "+spc["summary"]+". This outlook is not a warning."
    for x in alerts[:2]:
        rows.append(x["event"]+" - "+x["area"]);speech+=" "+x["event"]+" in areas including "+x["area"]+"."
    speech+=" Check weather.gov for complete local warnings and instructions."
    add("tyler",rows,speech,True)
    if nhc:
        r=[f"{x['name']} ({x['classification']}): {x['knots']} knots" for x in nhc]
        s="The National Hurricane Center lists active systems: "+" ".join(f"{x['name']}, maximum sustained winds {x['knots']} knots." for x in nhc)
    else:r=["NHC: No active storms in retrieved feed"];s="The National Hurricane Center reports no active storms in the retrieved feed."
    for c in (cities[4],cities[2]):
        r.append(c["name"]+": "+period(c["periods"][0]));s+=" "+c["name"]+": "+speak_period(c["periods"][0])
    add("marina",r,s+" These are coastal-city forecasts, not marine conditions.",bool(nhc) or serious_periods([cities[4]["periods"][0],cities[2]["periods"][0]]))
    assert set(reports)=={c[0] for c in CAST}
    d=dict(id=t.strftime("%Y%m%dT%H%M%SZ"),capturedAt=t.isoformat(),cities=cities,world=world,spc=spc,alerts=alerts,nhc=nhc,reports=reports)
    out.mkdir(parents=True,exist_ok=False);(out/"capture.json").write_text(json.dumps(d,indent=2)+"\n")
    print("Captured seven verified desks",d["id"])
def call(args,timeout=300):sp.run([str(x) for x in args],check=True,timeout=timeout)
def info(p):return json.loads(sp.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(p)]))
def render(inp,key,out):
    import numpy as np
    from PIL import Image,ImageDraw,ImageFont,ImageOps
    from kokoro_onnx import Kokoro
    from ampixa_talkinghead import Avatar
    import cv2,torch
    d=json.loads(inp.read_text());t=stamp(d["capturedAt"])
    assert 0<=(now()-t).total_seconds()<3600
    c=next(x for x in CAST if x[0]==key);_,name,portrait_id,voice,lang,title,digest=c
    r=d["reports"][key];out.mkdir(parents=True,exist_ok=False)
    portrait=out/"portrait.jpg";b=get(SITE+"/weather-team/"+portrait_id+".jpg",1000000,86400);assert blob(b)==digest,"Unverified presenter portrait";portrait.write_bytes(b)
    logo=out/"logo.png";b=get(SITE+"/swc-logo-original.png",2000000,86400);assert blob(b)=="5cf6f0e7a00ffd313370dfc36241f151c95b1772","Unverified logo";logo.write_bytes(b)
    model=pathlib.Path(os.environ["MODELS"])
    pcm,rate=Kokoro(str(model/"kokoro-v1.0.onnx"),str(model/"voices-v1.0.bin")).create(r["spoken"],voice=voice,lang=lang,speed=1.0)
    pcm=np.asarray(pcm,dtype=np.float32);assert rate==24000 and pcm.ndim==1 and np.isfinite(pcm).all() and np.max(np.abs(pcm))>.01 and 5<len(pcm)/rate<180
    def wav(p,a):
        with wave.open(str(p),"wb") as w:w.setparams((1,2,rate,0,"NONE","not compressed"));w.writeframes(np.round(np.clip(a,-1,1)*30000).astype("<i2").tobytes())
    speech=out/"speech.wav";wav(speech,pcm)
    # Original quiet instrumental bed under ordinary forecast segments only.
    bed=np.zeros(len(pcm),dtype=np.float32)
    if not r["serious"]:
        tt=np.arange(len(pcm),dtype=np.float32)/rate
        chords=[(130.81,164.81,196.00),(110.00,130.81,164.81),(87.31,130.81,174.61),(98.00,146.83,196.00)]
        for i,notes in enumerate(chords):
            x=np.mod(tt,16)-4*i;env=np.where((x>=0)&(x<4),np.sin(np.clip(x/4,0,1)*np.pi)**2,0)
            for f in notes:bed+=.018*env*np.sin(2*np.pi*f*tt)
    mix=out/"mix.wav";wav(mix,pcm*.91+bed)
    torch.set_num_threads(2);torch.set_num_interop_threads(1)
    raw=out/"presenter.mp4"
    Avatar(str(portrait),renderer="realtime",network_backend="onnx").speak(str(speech),str(raw),emotion="neutral",head_motion=.8,gestures="auto",seed=12)
    cap=cv2.VideoCapture(str(raw));n=changed=0;old=None
    while True:
        ok,f=cap.read()
        if not ok:break
        gray=cv2.resize(cv2.cvtColor(f,cv2.COLOR_BGR2GRAY),(96,96)).astype(np.float32)
        if old is not None and np.mean(np.abs(gray-old))>.05:changed+=1
        n+=1;old=gray
    cap.release();assert n>=30 and changed>=max(12,n//10),"No verified presenter motion"
    im=Image.new("RGB",(1280,720),"#102d46");draw=ImageDraw.Draw(im)
    font="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    def txt(x,y,s,size,color="white"):
        f=ImageFont.truetype(font,size)
        while draw.textlength(s,font=f)>1235-x and size>16:size-=1;f=ImageFont.truetype(font,size)
        draw.text((x,y),s,font=f,fill=color)
    draw.rectangle((0,0,1280,126),fill="#081b2d")
    with Image.open(logo) as p:
        p.thumbnail((205,108));im.paste(p,(20,8),p if p.mode=="RGBA" else None)
    txt(240,24,title.upper(),39);txt(240,74,name+" | SWC WEATHER CENTER",26,"#8cd7ff")
    draw.rounded_rectangle((28,148,595,610),16,fill="#0a2239")
    draw.rounded_rectangle((615,148,1254,610),16,fill="#1d4666")
    y=169
    for row in r["rows"]:
        lines=textwrap.wrap(row,44,break_long_words=False)
        for line in lines:
            if y>568:break
            txt(635,y,line,25);y+=31
        y+=10
    draw.rectangle((0,629,1280,720),fill="#081b2d")
    txt(26,641,"RECORDED "+ct(t)+" | OVERNIGHT RECOVERY",25,"#ffd39a")
    source="MET Norway model estimates (CC BY 4.0)" if key=="lila" else "NWS / NOAA Storm Prediction Center" if key=="tyler" else "NWS / National Hurricane Center" if key=="marina" else "National Weather Service point forecasts"
    txt(26,680,"SOURCE: "+source+" | weather.gov for current warnings",19)
    plate=out/"plate.png";im.save(plate)
    video=out/"segment.mp4";duration=len(pcm)/rate
    # Animate the actual presenter throughout the complete spoken segment.
    call(["ffmpeg","-nostdin","-v","error","-y","-loop","1","-framerate","30","-i",plate,"-i",raw,"-i",mix,"-filter_complex","[1:v]scale=550:452:force_original_aspect_ratio=decrease,pad=550:452:(ow-iw)/2:(oh-ih)/2:color=0x0a2239,setsar=1[person];[0:v][person]overlay=35:154:shortest=1[v]","-map","[v]","-map","2:a:0","-t",str(duration),"-r","30","-c:v","libx264","-preset","veryfast","-crf","23","-pix_fmt","yuv420p","-c:a","aac","-ar","48000","-ac","2","-movflags","+faststart",video],timeout=240)
    p=info(video);actual=float(p["format"]["duration"]);assert abs(actual-duration)<.7
    assert any(s["codec_type"]=="audio" and s["codec_name"]=="aac" for s in p["streams"])
    call(["ffmpeg","-nostdin","-v","error","-xerror","-i",video,"-f","null","-"])
    receipt=dict(edition=d["id"],desk=key,presenter=name,voice=voice,sourceFrames=n,changedFrames=changed,speechSeconds=duration,music=not r["serious"],sha256=sha(video),bytes=video.stat().st_size)
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n");print("Verified",name,receipt)
def assemble(inp,segments,out):
    d=json.loads(inp.read_text());t=stamp(d["capturedAt"]);check=now()
    assert 0<=(check-t).total_seconds()<=3600,"Expired recovery"
    fresh=outlook(check);assert (fresh["category"],fresh["summary"])==(d["spc"]["category"],d["spc"]["summary"]),"Material outlook changed"
    a=hazards(check);assert not {x["id"] for x in a if x["severity"]>=3 or "Warning" in x["event"]}-{x["id"] for x in d["alerts"]},"New warning"
    assert [(x["name"],x["classification"],x["knots"]) for x in storms(check)]==[(x["name"],x["classification"],x["knots"]) for x in d["nhc"]],"Tropical hazard changed"
    out.mkdir(parents=True,exist_ok=False);receipts=[];lines=[]
    for c in CAST:
        q=segments/("crew-"+c[0]);p=q/"segment.mp4";r=json.loads((q/"receipt.json").read_text())
        assert r["edition"]==d["id"] and r["desk"]==c[0] and r["presenter"]==c[1] and r["voice"]==c[3] and r["changedFrames"]>=12 and r["sha256"]==sha(p) and r["bytes"]==p.stat().st_size
        receipts.append(r);lines.append("file '"+str(p.resolve())+"'")
    lst=out/"concat.txt";lst.write_text("\n".join(lines)+"\n")
    final=out/("swc-"+d["id"]+".mp4")
    call(["ffmpeg","-nostdin","-v","error","-f","concat","-safe","0","-i",lst,"-c","copy","-movflags","+faststart",final]);lst.unlink()
    call(["ffmpeg","-nostdin","-v","error","-xerror","-i",final,"-f","null","-"])
    p=info(final);assert 30<float(p["format"]["duration"])<900 and final.stat().st_size<95_000_000
    assert any(s["codec_name"]=="h264" and s.get("width")==1280 and s.get("height")==720 for s in p["streams"])
    assert any(s["codec_name"]=="aac" for s in p["streams"])
    (out/"receipt.json").write_text(json.dumps(dict(edition=d["id"],capturedAt=d["capturedAt"],checkedAt=check.isoformat(),filename=final.name,sha256=sha(final),bytes=final.stat().st_size,segments=receipts,format="720p30, animated seven presenters, neural narration",status="rendered-not-yet-published",warningGate="passed",duration=p["format"]["duration"]),indent=2)+"\n")
    print("All seven verified",final.name,sha(final))
if __name__=="__main__":
    mode=sys.argv[1]
    if mode=="capture":capture(pathlib.Path(sys.argv[2]))
    elif mode=="render":render(pathlib.Path(sys.argv[2]),sys.argv[3],pathlib.Path(sys.argv[4]))
    elif mode=="assemble":assemble(pathlib.Path(sys.argv[2]),pathlib.Path(sys.argv[3]),pathlib.Path(sys.argv[4]))
    else:raise SystemExit("Unknown mode")
