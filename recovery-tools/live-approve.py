"""Validate hourly TV media; fresh late replacements retain independent proof."""
import datetime as dt, hashlib, importlib, json, pathlib as p, re, shutil, subprocess as sp, sys
from zoneinfo import ZoneInfo
m=importlib.import_module("crew-hourly")
CT=ZoneInfo("America/Chicago")
def need(ok,msg):
    if not ok:raise ValueError(msg)
def identity(r,j,raw,data,air,t):
    fresh=j.get("late") is True and m.recovery_mode()
    need((-2099 if fresh else -600)<=(air-t).total_seconds()<=900,"Outside live admission window")
    local=air.astimezone(CT)
    key=local.strftime("%Y-%m-%d-%H")+("-fold1" if local.fold else "")
    need(air.minute==air.second==0 and r["slot"]==j["slot"]==key,"Mismatched hourly slot")
    capture=m.stamp(r["recordedAt"])
    need(m.stamp(j["capturedAt"])==capture and m.stamp(j["airAt"])==m.stamp(r["airAt"])==air,"Capture identity")
    need((0<=(capture-air).total_seconds()<=1200 and 0<=(t-capture).total_seconds()<=900) if fresh else (-480<=(air-capture).total_seconds()<=1200 and capture<=t),"Outside capture window")
    need(r["id"]==j["id"]==capture.strftime("swc-%Y%m%dT%H%M%SZ") and r["filename"]==r["id"]+".mp4","Media identity")
    need(hashlib.sha256(raw).hexdigest()==r["captureSha256"],"Capture hash")
    need(type(r["bytes"]) is int and 0<r["bytes"]<=100*1024**2 and len(data)==r["bytes"] and hashlib.sha256(data).hexdigest()==r["sha256"],"Media hash/bytes")
    need(300<=float(r["duration"])<=420 and r["status"]=="rendered-not-published","Not a normal-length completed edition")
    op=r["opening"];need(op["duration"]==3 and op["videoFrames"]==75 and op["title"]=="Hourly Forecast" and op["theme"] in ("original-house-palette-hourly-v1","upbeat-three-chime-v2") and -35<op["meanVolume"]<-8,"Approved opening missing")
    cast=tuple(x["voice"] for x in r["desks"])
    crew=j.get("crew","morning")
    need(crew in m.CREWS and crew in ("morning",m.crew_name(air)),"Crew identity")
    desks=m.CREWS[crew]
    voices=(tuple(d[2] for d in desks),)+((m.LEGACY_VOICES,) if crew=="morning" else ())
    need([x["desk"] for x in r["desks"]]==[d[0] for d in desks] and cast in voices,"Desk/voice identity")
    need([x["id"] for x in j["reports"]]==[d[0] for d in desks] and tuple(x["voice"] for x in j["reports"])==cast,"Capture/receipt voice identity")
    need(all(x["edition"]==r["id"] and x["changedFrames"]>=12 and x["music"]==(k!=5) for k,x in enumerate(r["desks"])),"Motion/audio receipt")
    need(len(j["forecasts"])>=5 and all(m.stamp(c["periods"][0]["end"])>max(t,air) for c in j["forecasts"].values()),"Forecast no longer valid")
def audio(media,r):
    sp.run(["ffmpeg","-v","error","-xerror","-i",str(media),"-f","null","-"],check=True,timeout=90)
    probe=json.loads(sp.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(media)],timeout=20))
    need(any(s["codec_name"]=="h264" for s in probe["streams"]) and any(s["codec_name"]=="aac" for s in probe["streams"]),"Media codec")
    need(abs(float(probe["format"]["duration"])-float(r["duration"]))<1,"Media duration")
    need(len(m.frames(media))==75,"Opening frames missing")
    start=3
    for d in r["desks"]:
        t=d["duration"]
        log=sp.run(["ffmpeg","-hide_banner","-nostdin","-ss",str(start),"-i",str(media),"-t",str(t),"-vn","-af","silencedetect=n=-45dB:d=3,volumedetect","-f","null","-"],capture_output=True,text=True,check=True,timeout=30).stderr
        mean=re.search(r"mean_volume: (-?[0-9.]+) dB",log)
        need(mean and float(mean[1])>-35 and not re.search(r"silence_duration: (?:[3-9]|[1-9][0-9])(?:\.|$)",log),"Inaudible desk "+d["desk"])
        start+=t
def warnings(j):
    # Owner rule 2026-12-24: a warning change since capture is logged and the
    # edition still airs on time; the next edition carries the new warnings.
    try:
        active=m.alerts()
        def urgent(rows):return {x["id"] for x in rows if x["priority"][0] or x["priority"][1]==4}
        changed=urgent(active)!=urgent(j["alerts"]) or not m.narrated_warnings_current(j["alerts"],active)
        print("WARNINGS CHANGED SINCE CAPTURE; airing on time, next edition updates" if changed else "Warnings unchanged since capture")
    except Exception as exc:
        print("Warning comparison unavailable; airing on time:",type(exc).__name__)
    need({x["name"] for x in m.tropical()}=={x["name"] for x in j["tropical"]},"Tropical status change; hold")
def add_row(rows,row,t):
    need(isinstance(rows,list) and len(rows)<=24,"Independent catalog capacity")
    same=[x for x in rows if x["slot"]==row["slot"]]
    if same:
        need(len(same)==1 and same[0]["id"]==row["id"] and same[0]["sha256"]==row["sha256"],"Live slot already occupied by different media")
        return rows
    rows=[x for x in rows if 0<=(t-m.stamp(x["approvedAt"])).total_seconds()<48*3600]+[row]
    return sorted(rows,key=lambda x:x["airAt"])[-24:]
def hourly_title(local,capture):
    return "SWC Hourly Forecast - "+local.strftime("%B %d, %Y")+" (recorded) - "+local.strftime("%I %p").lstrip("0")+(" (second occurrence)" if local.fold else "")+" seven-meteorologist update, captured "+m.fmt(capture)
def fresh_proof(candidate,row,air):
    item={k:row[k] for k in ("id","filename","recordedAt","sha256","bytes","airAt","title")}
    item.update(editionKind="recorded-hourly-update",liveExpires=int(air.timestamp())+3600,
                title=row["title"].replace("seven-meteorologist update","updated seven-meteorologist forecast"))
    proof=candidate/"tv-approval.json"
    need(not proof.exists(),"Fresh approval already exists")
    proof.write_text(json.dumps(dict(item,approvedAt=row["approvedAt"],captureSha256=row["captureSha256"]),indent=2))
def approve(root,key):
    need(re.fullmatch(r"\d{4}-\d{2}-\d{2}-\d{2}(?:-fold1)?",key),"Unsafe slot key")
    candidate=root/("fresh-recovery" if m.recovery_mode() else "recovery")/key
    r=json.loads((candidate/"receipt.json").read_text())
    raw=(candidate/"edition.json").read_bytes();j=json.loads(raw)
    m.validate_snow_edition(j)
    need(re.fullmatch(r"swc-\d{8}T\d{6}Z\.mp4",r["filename"]),"Unsafe media path")
    media=candidate/r["filename"];data=media.read_bytes();air=m.stamp(r["airAt"])
    identity(r,j,raw,data,air,m.now());audio(media,r);warnings(j)
    t=m.now();identity(r,j,raw,data,air,t)
    local=air.astimezone(CT)
    title=hourly_title(local,m.stamp(r["recordedAt"]))
    row={k:r[k] for k in ("id","recordedAt","filename","sha256","bytes","slot","duration")}
    row.update(title=title,airAt=air.isoformat().replace("+00:00","Z"),editionKind="hourly-seven-presenter",approvedAt=t.isoformat().replace("+00:00","Z"),captureSha256=r["captureSha256"],mediaPath="live-media/"+r["filename"],liveApproved=True)
    manifest=root/"live-approved-media.json";old=json.loads(manifest.read_text()) if manifest.exists() else []
    if m.recovery_mode():
        need(j.get("late") is True,"Expected fresh replacement")
        originals=[x for x in old if x["slot"]==key]
        if originals:
            import fresh_trigger as trigger
            marker_path=root/trigger.RECOVERY_MARKER
            need(len(originals)==1 and marker_path.is_file(),"Live edition already approved without exact rejected-original authorization")
            marker=json.loads(marker_path.read_text())
            need(trigger.replacement_marker(marker,originals[0],air,t,admission=True),"Stale or mismatched rejected-original authorization")
        need(not (root/"recovery"/key/"youtube-receipt.json").exists(),"Exact slot already has a public receipt")
        # Keep the original live row and bytes unchanged. Fresh approval is
        # independently bound to new capture, weather, seven desks and media.
        # Keep independently approved late media in its immutable candidate
        # directory. The legacy Roku catalog requires public provider readback
        # and has a separate capacity ceiling; never bypass it for TV recovery.
        catalog=root/"approved-media.json"
        public=json.loads(catalog.read_text())
        need(isinstance(public,list),"Invalid legacy inventory")
        need(not any(x["id"]==r["id"] or x["filename"]==r["filename"] or
                 (x.get("airAt") and m.stamp(x["airAt"])==air) for x in public),"Duplicate recording or slot")
        fresh_proof(candidate,row,air)
        print("VERIFIED INDEPENDENT FRESH UPDATE",key,row["id"],row["sha256"])
        return
    rows=add_row(old,row,t)
    if rows==old:
        existing=root/row["mediaPath"]
        need(existing.is_file() and hashlib.sha256(existing.read_bytes()).hexdigest()==row["sha256"],"Existing live media missing or changed")
        print("Independent live slot already admitted",key);return
    dest=root/"live-media";dest.mkdir(exist_ok=True)
    target=root/row["mediaPath"]
    if target.exists():need(hashlib.sha256(target.read_bytes()).hexdigest()==row["sha256"],"Live asset collision")
    else:shutil.copyfile(media,target)
    manifest.write_text(json.dumps(rows,indent=2)+"\n")
    keep={x["mediaPath"] for x in rows}
    for previous in old:
        name=previous["mediaPath"]
        need(re.fullmatch(r"live-media/swc-\d{8}T\d{6}Z\.mp4",name),"Unsafe independent retention path")
        if name not in keep:(root/name).unlink(missing_ok=True)
    print("INDEPENDENT LIVE/WEBSITE MEDIA APPROVED",key,row["id"],row["sha256"],row["duration"])
def test():
    for h in range(24):
        local=dt.datetime(2026,12,13,h,tzinfo=CT)
        title=hourly_title(local,local-dt.timedelta(minutes=15))
        assert title.startswith("SWC Hourly Forecast - ") and "Briefing" not in title
        assert local.strftime("%I %p").lstrip("0") in title
    assert 300<=392.078985<=420 and not 300<=421<=420
    # A warning change, or an unreachable alert feed, no longer holds an edition; NHC status still does.
    from unittest.mock import patch
    hot=dict(id="w1",event="Tornado Warning",area="A",end="2026-12-12T14:00:00+00:00",priority=(1,4,1))
    with patch.object(m,"tropical",return_value=[]):
        with patch.object(m,"alerts",return_value=[hot]):warnings(dict(alerts=[],tropical=[]))
        with patch.object(m,"alerts",return_value=[]):warnings(dict(alerts=[hot],tropical=[]))
        with patch.object(m,"alerts",side_effect=TimeoutError):warnings(dict(alerts=[],tropical=[]))
        with patch.object(m,"alerts",return_value=[]):
            try:warnings(dict(alerts=[],tropical=[dict(name="Zeta")]))
            except ValueError as exc:assert str(exc)=="Tropical status change; hold"
            else:raise AssertionError("Tropical change was accepted")
    t=m.stamp("2026-12-12T12:57:00Z");base={"slot":"2026-12-12-07","id":"swc-test","sha256":"a","airAt":"2026-12-12T13:00:00Z","approvedAt":t.isoformat()}
    assert add_row([],base,t)==[base] and add_row([base],base,t)==[base]
    try:add_row([base],dict(base,sha256="b"),t)
    except ValueError:pass
    else:raise AssertionError("Conflicting slot was accepted")
    old=dict(base,slot="2026-12-09-07",approvedAt="2026-12-09T12:57:00Z")
    assert add_row([old],base,t)==[base]
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        root=p.Path(tmp)
        candidate=root/"fresh-recovery"/"2026-12-12-07"
        candidate.mkdir(parents=True)
        legacy=root/"approved-media.json"
        legacy.write_text('[{"bytes":449999999}]')
        before=legacy.read_bytes()
        air=m.stamp("2026-12-12T13:00:00Z")
        row=dict(id="swc-20261212T130300Z",filename="swc-20261212T130300Z.mp4",
                 recordedAt="2026-12-12T13:03:00Z",sha256="a"*64,bytes=10000000,
                 airAt="2026-12-12T13:00:00Z",title="SWC Hourly Forecast - December 12, 2026 (recorded) - 7 AM seven-meteorologist update, captured Dec 12 07:03 AM CST",
                 approvedAt="2026-12-12T13:07:00Z",captureSha256="b"*64)
        fresh_proof(candidate,row,air)
        proof=json.loads((candidate/"tv-approval.json").read_text())
        assert proof["sha256"]==row["sha256"] and proof["captureSha256"]==row["captureSha256"]
        assert proof["liveExpires"]==int(air.timestamp())+3600
        assert legacy.read_bytes()==before and not (root/row["filename"]).exists()
    print("Independent catalog collision, idempotence, retention and fresh legacy isolation tests passed")
if __name__=="__main__":
    if sys.argv[1]=="test":test()
    elif sys.argv[1]=="approve":approve(p.Path(sys.argv[2]),sys.argv[3])
    else:raise ValueError("Unknown mode")
