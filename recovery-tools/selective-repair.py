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
    assert not out.exists(),"Never overwrite a repair"
    # The hazard may have reverted during official recapture. Recheck the
    # unchanged original through all assembly gates, with no rerender.
    if not changed:merged=original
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
              originalCapture=original["capturedAt"],refreshedAt=fresh["capturedAt"],recheckOnly=not changed,
              changed=[dict(index=i,name=original["reports"][i]["id"]) for i in changed],
              reused=[d["id"] for i,d in enumerate(original["reports"]) if i not in changed],
              originalSnapshotSha256=crew.sha(original_root/"edition.json"),
              freshSnapshotSha256=crew.sha(fresh_root/"edition.json"),
              mergedSnapshotSha256=crew.sha(out/"edition"/"edition.json"))
    (out/"repair-plan.json").write_text(json.dumps(plan,indent=2))
    return plan

def execute_repair(original_root,fresh_root,segments,out,models):
    """Stage, render only changed desks, then run the existing full assembly gate.
    No writes to the original edition and no publishing or admission here.
    """
    plan=prepare(original_root,fresh_root,segments,out)
    edition=out/"edition"; staged=out/"segments"
    air=crew.stamp(plan["airAt"])
    merged=json.loads((edition/"edition.json").read_text())
    for d in plan["changed"]:
        crew.window(air,late=merged.get("late",False))
        dest=staged/d["name"]
        assert not dest.exists(),"Changed desk path already occupied"
        crew.render(edition,d["index"],dest,models)
        r=json.loads((dest/"receipt.json").read_text())
        crew.verify_desk_render(merged,d["index"],r)
        assert r["sha256"]==crew.sha(dest/"segment.mp4")
        assert r["bytes"]==(dest/"segment.mp4").stat().st_size
    assembled=out/"assembled"/plan["slot"]
    assembled.parent.mkdir()
    return finalize_repair(original_root,fresh_root,segments,out,assembled)

def finalize_repair(original_root,fresh_root,original_segments,staging,assembled):
    """Accept only this exact repair plan, copied or matrix-rendered segments,
    and a new assembly in the original still-valid scheduled slot.
    """
    edition=staging/"edition";staged=staging/"segments"
    plan=json.loads((staging/"repair-plan.json").read_text())
    original=json.loads((original_root/"edition.json").read_text())
    fresh=json.loads((fresh_root/"edition.json").read_text())
    merged=json.loads((edition/"edition.json").read_text())
    expected,changed=crew.selective_refresh_snapshot(original,fresh)
    if not changed:expected=original
    assert merged==expected and plan["recheckOnly"]==(not changed),"Wrong corrected snapshot"
    assert plan["originalSnapshotSha256"]==crew.sha(original_root/"edition.json")
    assert plan["freshSnapshotSha256"]==crew.sha(fresh_root/"edition.json")
    assert plan["mergedSnapshotSha256"]==crew.sha(edition/"edition.json")
    assert plan["edition"]==original["id"] and plan["slot"]==original["slot"] and plan["airAt"]==original["airAt"]
    assert plan["originalCapture"]==original["capturedAt"] and plan["refreshedAt"]==fresh["capturedAt"]
    assert plan["changed"]==[dict(index=i,name=original["reports"][i]["id"]) for i in changed]
    assert plan["reused"]==[d["id"] for i,d in enumerate(original["reports"]) if i not in changed]
    assert {p.name for p in staged.iterdir()}=={d["id"] for d in original["reports"]},"Unexpected/missing staged desk"
    assert assembled.name==original["slot"] and not assembled.exists(),"Candidate path occupied or wrong slot"
    crew.window(crew.stamp(plan["airAt"]),late=merged.get("late",False))
    for i,d in enumerate(merged["reports"]):
        p=staged/d["id"];v=p/"segment.mp4";r=json.loads((p/"receipt.json").read_text())
        crew.verify_desk_render(merged,i,r)
        assert r["edition"]==original["id"] and r["desk"]==d["id"] and r["voice"]==d["voice"]
        assert r["changedFrames"]>=12 and r["music"]==(not d["serious"])
        assert r["sha256"]==crew.sha(v) and r["bytes"]==v.stat().st_size
        if i not in changed:
            src=original_segments/d["id"]
            old=json.loads((src/"receipt.json").read_text())
            crew.verify_desk_render(original,i,old)
            assert r==old and old["sha256"]==crew.sha(src/"segment.mp4") and old["bytes"]==(src/"segment.mp4").stat().st_size,"Reused segment differs from original"
    # Existing assembly independently checks every desk, exact hashes, fresh
    # official warnings/tropical state, validity, decoding and duration.
    crew.assemble(edition,staged,assembled)
    receipt=json.loads((assembled/"receipt.json").read_text())
    assert receipt["captureSha256"]==plan["mergedSnapshotSha256"]
    assert receipt["id"]==plan["edition"] and receipt["slot"]==plan["slot"]
    assert receipt["airAt"]==plan["airAt"]
    assert crew.stamp(receipt["recordedAt"])==crew.stamp(plan["originalCapture"])
    assert receipt["sha256"]==crew.sha(assembled/receipt["filename"])
    assert receipt["bytes"]==(assembled/receipt["filename"]).stat().st_size
    return dict(plan,assembledReceiptSha256=crew.sha(assembled/"receipt.json"))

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
        # Exercise the orchestration using deterministic fake media; actual
        # renderer/assembly remains the production implementation.
        calls=[]
        def render_mock(edition,index,dest,models):
            calls.append(index);dest.mkdir()
            merged=json.loads((edition/"edition.json").read_text())
            d=merged["reports"][index];v=dest/"segment.mp4";v.write_bytes(b"corrected-warning")
            r=dict(edition=merged["id"],desk=d["id"],voice=d["voice"],changedFrames=12,music=False,
                   reportSha256=crew.desk_render_digest(merged,index),reportCapturedAt=d["capturedAt"],
                   sha256=crew.sha(v),bytes=v.stat().st_size)
            (dest/"receipt.json").write_text(json.dumps(r))
        def assemble_mock(edition,staged,out):
            merged=json.loads((edition/"edition.json").read_text())
            for i,d in enumerate(merged["reports"]):
                p=staged/d["id"];r=json.loads((p/"receipt.json").read_text())
                crew.verify_desk_render(merged,i,r)
                assert r["sha256"]==crew.sha(p/"segment.mp4")
            out.mkdir();v=out/"candidate.mp4";v.write_bytes(b"assembled")
            (out/"receipt.json").write_text(json.dumps(dict(id=merged["id"],slot=merged["slot"],
                airAt=merged["airAt"],recordedAt=merged["capturedAt"],captureSha256=crew.sha(edition/"edition.json"),
                filename=v.name,sha256=crew.sha(v),bytes=v.stat().st_size)))
        with patch.object(crew,"render",side_effect=render_mock),patch.object(crew,"assemble",side_effect=assemble_mock):
            result=execute_repair(a,b,seg,root/"executed",root/"models")
            assert calls==[5] and result["assembledReceiptSha256"]
            # A separately rendered matrix result must retain the exact copied
            # bytes and immutable plan; a substituted receipt cannot pass.
            staged=root/"executed"
            v=staged/"segments"/crew.DESKS[0][0]/"segment.mp4"
            v.write_bytes(b"tampered-copy")
            try:finalize_repair(a,b,seg,staged,root/"test")
            except AssertionError:pass
            else:raise AssertionError("Tampered copied desk accepted")
            assert not (root/"test").exists()
            # A reverted warning change requires a fresh assembly gate, not
            # a second render or a fictional refreshed timestamp.
            k=copy.deepcopy(j);k["capturedAt"]=(t+dt.timedelta(minutes=1)).isoformat()
            (b/"edition.json").write_text(json.dumps(k));calls.clear()
            check=execute_repair(a,b,seg,root/"recheck",root/"models")
            assert check["recheckOnly"] and calls==[]
            k["reports"][5]["script"]="new warning"
            (b/"edition.json").write_text(json.dumps(k))

        v=seg/crew.DESKS[0][0]/"segment.mp4";v.write_bytes(b"corrupt")
        try:prepare(a,b,seg,root/"bad")
        except AssertionError:pass
        else:raise AssertionError("Tampered original media was reused")
        assert not (root/"bad").exists()
    print("Offline selective repair staging and tamper rejection passed")

if __name__=="__main__":
    if sys.argv[1:]==["test"]:test()
    elif len(sys.argv)==7 and sys.argv[1]=="execute":
        print(json.dumps(execute_repair(*map(pl.Path,sys.argv[2:]))))
    elif len(sys.argv)==7 and sys.argv[1]=="finalize":
        print(json.dumps(finalize_repair(*map(pl.Path,sys.argv[2:]))))
    else:
        assert len(sys.argv)==5
        print(json.dumps(prepare(*map(pl.Path,sys.argv[1:]))))
