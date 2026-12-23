"""Off-air compatibility planner for current seven-desk renderer.

This does not authorize reuse, assemble media, publish, or relax any weather
gate. It identifies the exact dependency changes that a later receipt-bound
selective repair must render. No original or admitted recording is modified.
"""
import copy
import datetime as dt
import hashlib
import importlib
import json
import pathlib
import sys

crew = importlib.import_module("crew-hourly")
KEYS = {"editorialVersion", "capturedAt", "id", "slot", "airAt", "label",
        "late", "reports", "forecasts", "world", "alerts", "tropical", "ski"}

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
        separators=(",", ":"), allow_nan=False).encode()).hexdigest()

def dependency_payload(edition, i):
    """Bind all current render/highlight sources conservatively, including
    complete point rows and editorial inputs, not merely displayed strings."""
    d = edition["reports"][i]
    sources = {}
    if i in (0, 1, 2):
        city = d["lines"][0]
        sources["forecasts"] = {city: edition["forecasts"][city]}
    elif i == 3:
        cities = [line.split(":")[0] for line in d["lines"]]
        sources["forecasts"] = {city: edition["forecasts"][city] for city in cities}
        sources["ski"] = edition["ski"]
    elif i == 4:
        sources["world"] = edition["world"]
    elif i == 5:
        sources["alerts"] = edition["alerts"]
    elif i == 6:
        sources["forecasts"] = {"Boston": edition["forecasts"]["Boston"]}
        sources["tropical"] = edition["tropical"]
    else:
        raise ValueError("Unknown desk")
    return {"version": 2, "index": i, "editorialVersion": edition["editorialVersion"],
            "slot": edition["slot"], "airAt": edition["airAt"], "label": edition["label"],
            "report": {k: v for k, v in d.items() if k != "capturedAt"}, "sources": sources}

def render_binding(edition, i):
    at = edition["reports"][i].get("capturedAt", edition["capturedAt"])
    capture = crew.stamp(at)
    if not crew.stamp(edition["capturedAt"]) <= capture <= crew.now() + dt.timedelta(seconds=10):
        raise ValueError("Invalid desk capture chronology")
    return {"reportDependencySha256": digest(dependency_payload(edition, i)),
            "reportCapturedAt": at}

def verify_binding(edition, i, receipt):
    expected = render_binding(edition, i)
    if any(receipt.get(k) != v for k, v in expected.items()):
        raise ValueError("Desk dependency or capture binding mismatch")

def validate(edition):
    if set(edition) != KEYS:
        raise ValueError("Unknown or missing snapshot fields; review renderer dependencies")
    if len(edition["reports"]) != 7:
        raise ValueError("Incomplete desks")
    for i, d in enumerate(edition["reports"]):
        if "capturedAt" in d or d["id"] != crew.DESKS[i][0] or d["voice"] != crew.DESKS[i][2]:
            raise ValueError("Unexpected desk identity or previously refreshed input")
    crew.validate_snow_edition(edition)
    for i in range(7):
        crew.forecast_highlights(edition, i)

def plan(original, fresh):
    validate(original)
    validate(fresh)
    for key in ("slot", "airAt", "label", "editorialVersion"):
        if original[key] != fresh[key]:
            raise ValueError("Cross-slot or incompatible editorial refresh")
    before, after = map(crew.stamp, (original["capturedAt"], fresh["capturedAt"]))
    if not before < after <= crew.now() + dt.timedelta(seconds=10):
        raise ValueError("Invalid capture chronology")
    if after - before > dt.timedelta(minutes=40):
        raise ValueError("Outside bounded refresh interval")
    # Do not alter the existing slot eligibility rules.
    crew.window(crew.stamp(original["airAt"]), late=original["late"])
    rows = []
    for i in range(7):
        old, new = original["reports"][i], fresh["reports"][i]
        if any(old[k] != new[k] for k in ("id", "name", "voice", "lang", "portrait", "serious")):
            raise ValueError("Cast or serious-coverage identity changed")
        a, b = digest(dependency_payload(original, i)), digest(dependency_payload(fresh, i))
        rows.append(dict(index=i, desk=old["id"], originalDigest=a, freshDigest=b,
                         renderRequired=a != b, captureAt=fresh["capturedAt"] if a != b else original["capturedAt"]))
    # Timestamp and edition identity are separate provenance. A later renderer
    # must explicitly bind these per-desk values to actual immutable receipts.
    return dict(version=2, slot=original["slot"], airAt=original["airAt"],
                edition=original["id"], originalCapture=original["capturedAt"],
                freshCapture=fresh["capturedAt"], originalDigest=digest(original),
                freshDigest=digest(fresh), desks=rows, publicationAuthorized=False)

def test():
    from unittest.mock import patch
    t = crew.now().replace(microsecond=0) - dt.timedelta(minutes=2)
    cities = ("Chicago", "New York", "Denver", "Dallas", "Boston")
    reports = []
    for i, d in enumerate(crew.DESKS):
        lines = [cities[i]] if i < 3 else ["Dallas: 10 F", "Boston: 20 F"] if i == 3 else ["fixture"]
        reports.append(dict(id=d[0], name=d[1], voice=d[2], lang=d[3], portrait=d[5],
                            serious=i == 5, lines=lines, script="fixture"))
    j = dict(editorialVersion="condition-matched-v3", capturedAt=t.isoformat(),
             id="original", slot="test", airAt=t.isoformat(), label="TEST", late=False,
             reports=reports, forecasts={c: {"periods":[{"temp":10}], "comedyClear":True} for c in cities},
             world=[{"city":"Tokyo"}], alerts=[], tropical=[], ski=[{"city":"Mountain"}])
    k = copy.deepcopy(j); k.update(id="fresh", capturedAt=(t+dt.timedelta(minutes=1)).isoformat())
    changed = lambda a,b: [x["index"] for x in plan(a,b)["desks"] if x["renderRequired"]]
    with patch.object(crew,"validate_snow_edition"), patch.object(crew,"forecast_highlights"), patch.object(crew,"window"):
        assert changed(j,k) == []
        k["alerts"]=[{"id":"new-warning"}]
        assert changed(j,k) == [5]
        k["ski"]=[{"city":"Other mountain"}]
        assert changed(j,k) == [3,5]
        k["forecasts"]["Denver"]["comedyClear"]=False
        assert changed(j,k) == [2,3,5]
        # Denver is not in this synthetic national deck, so include it there
        # to verify that shared city dependencies invalidate both desks.
        k["reports"][3]["lines"].append("Denver: 10 F")
        assert changed(j,k) == [2,3,5]
        k["world"]=[{"city":"London"}]; k["tropical"]=[{"name":"fixture"}]
        assert changed(j,k) == [2,3,4,5,6]
        k["reports"][0]["script"]="new narration"
        result=plan(j,k)
        assert [x["index"] for x in result["desks"] if x["renderRequired"]]==[0,2,3,4,5,6]
        assert result["desks"][1]["captureAt"]==j["capturedAt"]
        assert result["desks"][5]["captureAt"]==k["capturedAt"]
        assert not result["publicationAuthorized"]
        binding=render_binding(j, 5)
        verify_binding(j, 5, binding)
        for bad in ({}, dict(binding,reportCapturedAt=k["capturedAt"])):
            try: verify_binding(j, 5, bad)
            except ValueError: pass
            else: raise AssertionError("Unbound or mistimed desk accepted")
        try: verify_binding(k, 5, binding)
        except ValueError: pass
        else: raise AssertionError("Changed alert source accepted")
        changed_capture=copy.deepcopy(j)
        changed_capture["reports"][5]["capturedAt"]=k["capturedAt"]
        assert render_binding(changed_capture, 5)["reportDependencySha256"] == binding["reportDependencySha256"]
        assert render_binding(changed_capture, 5)["reportCapturedAt"] != binding["reportCapturedAt"]
        for field,value in (("slot","other"),("editorialVersion","unknown"),("extra",True)):
            bad=copy.deepcopy(k);bad[field]=value
            try: plan(j,bad)
            except ValueError: pass
            else: raise AssertionError("Incompatible snapshot accepted")
    print("Current-renderer dependency planner: change isolation and fail-closed provenance passed")

if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        test()
    else:
        assert len(sys.argv)==3
        print(json.dumps(plan(*[json.loads(pathlib.Path(p).read_text()) for p in sys.argv[1:]]),indent=2))
