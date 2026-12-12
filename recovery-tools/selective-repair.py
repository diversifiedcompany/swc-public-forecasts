"""Offline selective repair staging. Never uploads or changes an existing edition."""
import importlib.util
import json
import pathlib as pl
import shutil
import sys

spec=importlib.util.spec_from_file_location("crew",pl.Path(__file__).with_name("crew-hourly.py"))
crew=importlib.util.module_from_spec(spec)
spec.loader.exec_module(crew)

def prepare(original_root,fresh_root,segments,out):
    original=json.loads((original_root/"edition.json").read_text())
    fresh=json.loads((fresh_root/"edition.json").read_text())
    assert not original.get("refreshedAt"),"Only one bounded selective repair"
    merged,changed=crew.selective_refresh_snapshot(original,fresh)
    crew.window(crew.stamp(original["airAt"]),late=original.get("late",False))
    assert not out.exists() and changed,"Never overwrite or stage a needless repair"
    for i,d in enumerate(original["reports"]):
        assert d["id"]==crew.DESKS[i][0]
        if i in changed:continue
        p=segments/d["id"];r=json.loads((p/"receipt.json").read_text());v=p/"segment.mp4"
        crew.verify_desk_render(original,i,r)
        crew.verify_desk_render(merged,i,r)
        assert r["edition"]==original["id"] and r["desk"]==d["id"] and r["voice"]==d["voice"]
        assert r["changedFrames"]>=12 and r["music"]==(not d["serious"])
        assert r["sha256"]==crew.sha(v) and r["bytes"]==v.stat().st_size,"Original media changed"
    out.mkdir()
    (out/"edition").mkdir();(out/"segments").mkdir()
    (out/"edition"/"edition.json").write_text(json.dumps(merged,indent=2))
    for i,d in enumerate(original["reports"]):
        if i in changed:continue
        src=segments/d["id"];dest=out/"segments"/d["id"];dest.mkdir()
        for filename in ("receipt.json","segment.mp4"):
            shutil.copyfile(src/filename,dest/filename)
        r=json.loads((dest/"receipt.json").read_text())
        assert crew.sha(dest/"segment.mp4")==r["sha256"] and (dest/"segment.mp4").stat().st_size==r["bytes"]
    plan=dict(edition=original["id"],slot=original["slot"],airAt=original["airAt"],
              originalCapture=original["capturedAt"],refreshedAt=fresh["capturedAt"],
              changed=[dict(index=i,name=original["reports"][i]["id"]) for i in changed],
              reused=[d["id"] for i,d in enumerate(original["reports"]) if i not in changed],
              originalSnapshotSha256=crew.sha(original_root/"edition.json"),
              freshSnapshotSha256=crew.sha(fresh_root/"edition.json"),
              mergedSnapshotSha256=crew.sha(out/"edition"/"edition.json"))
    (out/"repair-plan.json").write_text(json.dumps(plan,indent=2))
    return plan

def test():
    import copy,tempfile,datetime as dt
    from unittest.mock import patch
    t=crew.now().replace(microsecond=0)-dt.timedelta(minutes=2)
    with tempfile.TemporaryDirectory() as tmp,patch.object(crew,"window"):
        root=pl.Path(tmp);a=root/"original";b=root/"fresh";seg=root/"desks"
        for p in (a,b,seg):p.mkdir()
        j=dict(id="swc-test",slot="test",airAt=t.isoformat(),label="TEST",capturedAt=t.isoformat(),
               forecasts={},world=[],alerts=[],tropical=[],
               reports=[dict(id=d[0],name=d[1],voice=d[2],lang=d[3],portrait=d[5],serious=i==5,script="old",drama=None) for i,d in enumerate(crew.DESKS)])
        k=copy.deepcopy(j);k["capturedAt"]=(t+dt.timedelta(minutes=1)).isoformat();k["reports"][5]["script"]="new warning"
        (a/"edition.json").write_text(json.dumps(j));(b/"edition.json").write_text(json.dumps(k))
        for i,d in enumerate(j["reports"]):
            p=seg/d["id"];p.mkdir();v=p/"segment.mp4";v.write_bytes(("fixture-"+d["id"]).encode())
            r=dict(edition=j["id"],desk=d["id"],voice=d["voice"],changedFrames=12,music=not d["serious"],
                   reportSha256=crew.desk_render_digest(j,i),reportCapturedAt=j["capturedAt"],sha256=crew.sha(v),bytes=v.stat().st_size)
            (p/"receipt.json").write_text(json.dumps(r))
        result=prepare(a,b,seg,root/"repair")
        assert [x["index"] for x in result["changed"]]==[5] and len(result["reused"])==6
        assert not (root/"repair"/"segments"/crew.DESKS[5][0]).exists()
        v=seg/crew.DESKS[0][0]/"segment.mp4";v.write_bytes(b"corrupt")
        try:prepare(a,b,seg,root/"bad")
        except AssertionError:pass
        else:raise AssertionError("Tampered original media was reused")
        assert not (root/"bad").exists()
    print("Offline selective repair staging and tamper rejection passed")

if __name__=="__main__":
    if sys.argv[1:]==["test"]:test()
    else:
        assert len(sys.argv)==5
        print(json.dumps(prepare(*map(pl.Path,sys.argv[1:]))))
