"""Validate hourly TV media. Fresh late replacements use the recorded briefing catalog."""
import datetime as dt, hashlib, importlib, json, pathlib as p, re, shutil, subprocess as sp, sys
from zoneinfo import ZoneInfo
m=importlib.import_module("crew-hourly")
CT=ZoneInfo("America/Chicago")
def need(ok,msg):
    if not ok:raise ValueError(msg)
def refresh_binding(r,j,t):
    original=m.stamp(j["capturedAt"])
    refreshed=m.stamp(j["refreshedAt"]) if "refreshedAt" in j else None
    if refreshed is not None:
        need(original<refreshed<=t and (refreshed-original).total_seconds()<=2400,"Invalid refresh chronology")
    changed=0
    for i,(report,desk) in enumerate(zip(j["reports"],r["desks"])):
        at=m.stamp(report.get("capturedAt",j["capturedAt"]))
        if at!=original:
            need(refreshed is not None and at==refreshed,"Invalid refreshed desk time")
            changed+=1
        # Legacy original receipts are accepted only when no refresh or
        # per-desk overrides are claimed. Every repaired desk is bound.
        bound=refreshed is not None or "reportSha256" in desk or "reportCapturedAt" in desk
        if bound:
            need(desk.get("reportSha256")==m.desk_render_digest(j,i),"Desk report hash mismatch")
            need(m.stamp(desk.get("reportCapturedAt",""))==at,"Desk capture timestamp mismatch")
            need(re.fullmatch(r"[a-f0-9]{64}",desk.get("sha256","")) and type(desk.get("bytes")) is int and desk["bytes"]>0,"Missing exact desk media proof")
    need(refreshed is None or changed>0,"No changed desk in claimed repair")

def identity(r,j,raw,data,air,t):
    fresh=j.get("late") is True and m.recovery_mode()
    need((-2099 if fresh else -600)<=(air-t).total_seconds()<=600,"Outside live admission window")
    local=air.astimezone(CT)
    key=local.strftime("%Y-%m-%d-%H")+("-fold1" if local.fold else "")
    need(air.minute==air.second==0 and local.hour not in (6,12,18) and r["slot"]==j["slot"]==key,"Reserved or mismatched slot")
    capture=m.stamp(r["recordedAt"])
    need(m.stamp(j["capturedAt"])==capture and m.stamp(j["airAt"])==m.stamp(r["airAt"])==air,"Capture identity")
    need((0<=(capture-air).total_seconds()<=1200 and 0<=(t-capture).total_seconds()<=900) if fresh else (-480<=(air-capture).total_seconds()<=900 and capture<=t),"Outside capture window")
    need(r["id"]==j["id"]==capture.strftime("swc-%Y%m%dT%H%M%SZ") and r["filename"]==r["id"]+".mp4","Media identity")
    need(hashlib.sha256(raw).hexdigest()==r["captureSha256"],"Capture hash")
    need(type(r["bytes"]) is int and 0<r["bytes"]<=100*1024**2 and len(data)==r["bytes"] and hashlib.sha256(data).hexdigest()==r["sha256"],"Media hash/bytes")
    need(300<=float(r["duration"])<=420 and r["status"]=="rendered-not-published","Not a normal-length completed edition")
    op=r["opening"];need(op["duration"]==3 and op["videoFrames"]==75 and op["title"]=="Hourly Forecast" and op["theme"]=="original-house-palette-hourly-v1" and -35<op["meanVolume"]<-8,"Approved opening missing")
    cast=tuple(x["voice"] for x in r["desks"])
    need([x["desk"] for x in r["desks"]]==[d[0] for d in m.DESKS] and cast in (tuple(d[2] for d in m.DESKS),m.LEGACY_VOICES),"Desk/voice identity")
    need([x["id"] for x in j["reports"]]==[d[0] for d in m.DESKS] and tuple(x["voice"] for x in j["reports"])==cast,"Capture/receipt voice identity")
    need(all(x["edition"]==r["id"] and x["changedFrames"]>=12 and x["music"]==(x["desk"]!="tyler-gale") for x in r["desks"]),"Motion/audio receipt")
    refresh_binding(r,j,t)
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
    active=m.alerts()
    def urgent(rows):return {x["id"] for x in rows if x["priority"][0] or x["priority"][1]==4}
    need(urgent(active)==urgent(j["alerts"]),"Material severe hazard change; hold")
    need(m.narrated_warnings_current(j["alerts"],active),"Narrated warnings changed; hold")
    need({x["name"] for x in m.tropical()}=={x["name"] for x in j["tropical"]},"Tropical status change; hold")
def add_row(rows,row,t):
    need(isinstance(rows,list) and len(rows)<=24,"Independent catalog capacity")
    same=[x for x in rows if x["slot"]==row["slot"]]
    if same:
        need(len(same)==1 and same[0]["id"]==row["id"] and same[0]["sha256"]==row["sha256"],"Live slot already occupied by different media")
        return rows
    rows=[x for x in rows if 0<=(t-m.stamp(x["approvedAt"])).total_seconds()<48*3600]+[row]
    return sorted(rows,key=lambda x:x["airAt"])[-24:]
def approve(root,key):
    need(re.fullmatch(r"\d{4}-\d{2}-\d{2}-\d{2}(?:-fold1)?",key),"Unsafe slot key")
    candidate=root/("fresh-recovery" if m.recovery_mode() else "recovery")/key
    r=json.loads((candidate/"receipt.json").read_text())
    raw=(candidate/"edition.json").read_bytes();j=json.loads(raw)
    need(re.fullmatch(r"swc-\d{8}T\d{6}Z\.mp4",r["filename"]),"Unsafe media path")
    media=candidate/r["filename"];data=media.read_bytes();air=m.stamp(r["airAt"])
    identity(r,j,raw,data,air,m.now());audio(media,r);warnings(j)
    t=m.now();identity(r,j,raw,data,air,t)
    local=air.astimezone(CT)
    title="SWC Hourly Forecast - "+local.strftime("%B %d, %Y")+" (recorded) - "+local.strftime("%I %p").lstrip("0")+" seven-meteorologist update, captured "+m.fmt(m.stamp(r["recordedAt"]))
    row={k:r[k] for k in ("id","recordedAt","filename","sha256","bytes","slot","duration")}
    row.update(title=title,airAt=air.isoformat().replace("+00:00","Z"),editionKind="hourly-seven-presenter",approvedAt=t.isoformat().replace("+00:00","Z"),captureSha256=r["captureSha256"],mediaPath="live-media/"+r["filename"],liveApproved=True)
    manifest=root/"live-approved-media.json";old=json.loads(manifest.read_text()) if manifest.exists() else []
    if m.recovery_mode():
        need(j.get("late") is True,"Expected fresh replacement")
        need(not any(x["slot"]==key for x in old),"Live edition already approved")
        # The encoder's pre-air manifest cannot contain late captures.
        # Publish a dated, explicitly recorded briefing with actual timestamps.
        catalog=root/"approved-media.json"
        public=json.loads(catalog.read_text())
        need(isinstance(public,list) and len(public)<200,"Recorded catalog capacity")
        need(not any(x["id"]==r["id"] or x["filename"]==r["filename"] or
                 (x.get("airAt") and m.stamp(x["airAt"])==air) for x in public),"Duplicate recording or slot")
        target=root/r["filename"]
        need(not target.exists(),"Recording path occupied")
        item={k:row[k] for k in ("id","filename","recordedAt","sha256","bytes","airAt","title")}
        item.update(editionKind="recorded-hourly-update",liveExpires=int(air.timestamp())+3600,
                    title=title.replace("seven-meteorologist update","updated seven-meteorologist forecast"))
        shutil.copyfile(media,target)
        need(hashlib.sha256(target.read_bytes()).hexdigest()==r["sha256"],"Recorded copy mismatch")
        catalog.write_text(json.dumps(public+[item],indent=2)+"\n")
        (candidate/"tv-approval.json").write_text(json.dumps(dict(item,approvedAt=row["approvedAt"],captureSha256=r["captureSha256"]),indent=2))
        sp.run(["git","add","--",str(catalog),str(target)],check=True)
        print("VERIFIED FRESH RECORDED TV UPDATE",key,item["id"],item["sha256"])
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
    assert 300<=392.078985<=420 and not 300<=421<=420
    t=m.stamp("2026-12-12T12:57:00Z");base={"slot":"2026-12-12-07","id":"swc-test","sha256":"a","airAt":"2026-12-12T13:00:00Z","approvedAt":t.isoformat()}
    assert add_row([],base,t)==[base] and add_row([base],base,t)==[base]
    try:add_row([base],dict(base,sha256="b"),t)
    except ValueError:pass
    else:raise AssertionError("Conflicting slot was accepted")
    old=dict(base,slot="2026-12-09-07",approvedAt="2026-12-09T12:57:00Z")
    assert add_row([old],base,t)==[base]
    import copy
    original=t-dt.timedelta(minutes=12);fresh=t-dt.timedelta(minutes=2)
    snapshot=dict(id="swc-test",slot="2026-12-12-07",airAt="2026-12-12T13:00:00Z",label="7 AM CENTRAL",
                  capturedAt=original.isoformat(),refreshedAt=fresh.isoformat(),world=[],
                  reports=[dict(id=d[0],script="old") for d in m.DESKS])
    snapshot["reports"][5].update(script="corrected",capturedAt=fresh.isoformat())
    receipt=dict(desks=[dict(reportSha256=m.desk_render_digest(snapshot,i),reportCapturedAt=d.get("capturedAt",snapshot["capturedAt"]),
                             sha256="a"*64,bytes=1) for i,d in enumerate(snapshot["reports"])])
    refresh_binding(receipt,snapshot,t)
    for index in (0,5):
        altered=copy.deepcopy(snapshot);altered["reports"][index]["script"]="tampered"
        try:refresh_binding(receipt,altered,t)
        except ValueError:pass
        else:raise AssertionError("Altered repaired report accepted")
    wrong=copy.deepcopy(receipt);wrong["desks"][5]["reportCapturedAt"]=original.isoformat()
    try:refresh_binding(wrong,snapshot,t)
    except ValueError:pass
    else:raise AssertionError("Wrong desk capture time accepted")
    missing=copy.deepcopy(receipt);missing["desks"][0].pop("reportSha256")
    try:refresh_binding(missing,snapshot,t)
    except ValueError:pass
    else:raise AssertionError("Unbound reused desk accepted")
    print("Independent selective repair binding tests passed")
    print("Independent catalog collision, idempotence and retention tests passed")
if __name__=="__main__":
    if sys.argv[1]=="test":test()
    elif sys.argv[1]=="approve":approve(p.Path(sys.argv[2]),sys.argv[3])
    else:raise ValueError("Unknown mode")
