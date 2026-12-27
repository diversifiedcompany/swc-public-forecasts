"""Pure slot selection for guarded recovery; all event data is treated as data."""
import datetime as dt
import hashlib,json,re
import unittest
from zoneinfo import ZoneInfo

UTC = dt.timezone.utc
CT = ZoneInfo("America/Chicago")
REPO = "diversifiedcompany/swc-public-forecasts"
PRODUCER = "SWC recurring seven-presenter hourly pre-air"

def stamp(value):
    t = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("Offset required")
    return t.astimezone(UTC)

def slot(air):
    local = air.astimezone(CT)
    return local.strftime("%Y-%m-%d-%H") + ("-fold1" if local.fold else "")

def bounded(air, now):
    if air.minute or air.second or air.microsecond:
        raise ValueError("Not an exact hourly slot")
    delta = (air-now).total_seconds()
    if not -1200 < delta <= 1200:
        raise ValueError("Recovery request outside bounded window")
    return air

def failure_air(event, capture, now):
    """Select only the exact capture from a failed trusted main producer."""
    run = event.get("workflow_run") or {}
    if ((event.get("repository") or {}).get("full_name") != REPO
            or (run.get("head_repository") or {}).get("full_name") != REPO
            or run.get("head_branch") != "main"
            or run.get("name") != PRODUCER
            or run.get("conclusion") != "failure"
            or run.get("event") not in ("push", "schedule", "workflow_dispatch")):
        raise ValueError("Untrusted or nonfailed source run")
    air = bounded(stamp(capture["airAt"]), now)
    captured = stamp(capture["capturedAt"])
    if capture.get("late") is True or capture.get("slot") != slot(air):
        raise ValueError("Wrong source slot")
    if not 300 <= (air-captured).total_seconds() <= 1200 or captured > now:
        raise ValueError("Source capture not within preair window")
    if capture.get("id") != captured.strftime("swc-%Y%m%dT%H%M%SZ"):
        raise ValueError("Source capture identity mismatch")
    return air

def exact_push_air(marker, now):
    return bounded(stamp(marker["airAt"]), now)

def delay_for(air, now):
    bounded(air, now)
    return max(0, 125 - (now-air).total_seconds())

def active_preair_runs(rows, air):
    """Within the current recovery window, defer to a still-running preair owner."""
    start = air - dt.timedelta(minutes=35)
    end = air + dt.timedelta(minutes=20)
    return [r["id"] for r in rows
            if r.get("head_branch") == "main"
            and r.get("event") in ("push", "schedule", "workflow_dispatch")
            and r.get("status") != "completed"
            and start <= stamp(r["created_at"]) < end]


def wait_for_preair_clear(fetch_rows, air, now, sleep, monotonic, max_wait=90, poll=10):
    """Give transient plan-only/maintenance owners a bounded chance to finish.
    Never disregard an active producer, extend the capture window, or cache its status.
    The caller must refresh the immutable slot ledgers after this returns.
    """
    started = monotonic()
    deadline = air + dt.timedelta(minutes=19, seconds=30)
    while True:
        owners = active_preair_runs(fetch_rows(), air)
        if not owners:
            return []
        remaining = min(max_wait - (monotonic() - started),
                        (deadline - now()).total_seconds())
        if remaining <= 0:
            return owners
        sleep(min(poll, remaining))

RECOVERY_MARKER="recovery-tools/fresh-recovery-request.json"
WEATHER_REASONS=("Material warning identities changed","Narrated warnings changed","Tropical status changed","Forecast period expired")
PUBLIC_WEATHER_REJECTIONS=("Material severe hazard change; hold","Narrated warnings changed; hold","Tropical status change; hold")

def replacement_marker(marker,original,air,t,admission=False):
    """Exact private rejection authorizes replacement preparation, not publication."""
    keys={"schema","airAt","slot","originalId","originalSha256","captureSha256","originalCommit","checkedAt","reason"}
    if not isinstance(marker,dict) or set(marker)!=keys or type(marker["schema"]) is not int or marker["schema"]!=1:
        return False
    if marker["slot"]!=slot(air) or stamp(marker["airAt"])!=air:
        return False
    checked=stamp(marker["checkedAt"])
    if air.astimezone(CT).hour in (6,12,18) or not -240<=(checked-air).total_seconds()<1200 or not 0<=(t-air).total_seconds()<(2100 if admission else 1200) or checked>t:
        return False
    return (marker["reason"] in WEATHER_REASONS
        and re.fullmatch(r"swc-\d{8}T\d{6}Z",marker["originalId"]) is not None
        and re.fullmatch(r"[a-f0-9]{40}",marker["originalCommit"]) is not None
        and all(re.fullmatch(r"[a-f0-9]{64}",marker[k]) is not None for k in ("originalSha256","captureSha256"))
        and original.get("liveApproved") is True
        and original.get("slot")==slot(air)
        and stamp(original["airAt"])==air
        and original.get("id")==marker["originalId"]
        and original.get("sha256")==marker["originalSha256"]
        and original.get("captureSha256")==marker["captureSha256"]
        and stamp(original["recordedAt"])<=stamp(original["approvedAt"])<=checked)

def recovery_allowed(read,air,t,warning_check):
    """Allow ordinary missing-slot recovery or an exact proven stale original.
    read(path) returns immutable main bytes, or None only for confirmed absence.
    Network, parsing or identity errors must never become a recovery permit.
    """
    key=slot(air)
    public=json.loads(read("approved-media.json"))
    if any(x.get("slot")==key or (x.get("airAt") and stamp(x["airAt"])==air) for x in public):
        return False
    if read("recovery/"+key+"/youtube-receipt.json") is not None:
        return False
    originals=[x for x in json.loads(read("live-approved-media.json")) if x["slot"]==key]
    if not originals:return True
    if len(originals)!=1:raise ValueError("Ambiguous existing live slot")
    marker_bytes=read(RECOVERY_MARKER)
    if marker_bytes is None:return False
    original=originals[0]
    marker=json.loads(marker_bytes)
    if not replacement_marker(marker,original,air,t):return False
    raw=read("recovery/"+key+"/edition.json")
    if raw is None or hashlib.sha256(raw).hexdigest()!=marker["captureSha256"]:
        raise ValueError("Original capture digest mismatch")
    snapshot=json.loads(raw)
    if snapshot.get("slot")!=key or snapshot.get("id")!=original["id"] or snapshot.get("late") is True or stamp(snapshot["airAt"])!=air or stamp(snapshot["capturedAt"])!=stamp(original["recordedAt"]):
        raise ValueError("Original capture identity mismatch")
    forecasts=snapshot.get("forecasts")
    if not isinstance(forecasts,dict) or len(forecasts)<5:
        raise ValueError("Original forecast inventory incomplete")
    if any(stamp(x["periods"][0]["end"])<=max(t,air) for x in forecasts.values()):
        return True
    try:
        warning_check(snapshot)
    except ValueError as exc:
        if str(exc) in PUBLIC_WEATHER_REJECTIONS:return True
        raise
    # The old candidate may once again be valid. Do not render a competing
    # update merely because an earlier weather check was negative.
    return False

class TriggerTests(unittest.TestCase):
    def setUp(self):
        self.air = stamp("2026-12-16T13:00:00Z")
        self.now = stamp("2026-12-16T12:50:33Z")
        self.event = {"repository":{"full_name":REPO},"workflow_run":{
            "head_repository":{"full_name":REPO},"head_branch":"main",
            "name":PRODUCER,"conclusion":"failure","event":"push"}}
        self.capture = {"airAt":"2026-12-16T13:00:00Z","capturedAt":"2026-12-16T12:45:05Z",
                        "slot":"2026-12-16-07","id":"swc-20261216T124505Z","late":False}
    def test_rejected_original_requires_exact_authorization_and_new_weather(self):
        from unittest.mock import Mock
        t=self.air+dt.timedelta(minutes=5)
        key=slot(self.air)
        snapshot=dict(self.capture,forecasts={str(i):{"periods":[{"end":"2026-12-16T14:00:00Z"}]} for i in range(5)})
        raw=json.dumps(snapshot).encode()
        original=dict(slot=key,id=self.capture["id"],airAt=self.capture["airAt"],recordedAt=self.capture["capturedAt"],approvedAt="2026-12-16T12:54:00Z",sha256="a"*64,captureSha256=hashlib.sha256(raw).hexdigest(),liveApproved=True)
        marker=dict(schema=1,airAt=self.capture["airAt"],slot=key,originalId=original["id"],originalSha256=original["sha256"],captureSha256=original["captureSha256"],originalCommit="b"*40,checkedAt="2026-12-16T12:57:00Z",reason="Material warning identities changed")
        files={"approved-media.json":b"[]","live-approved-media.json":json.dumps([original]).encode(),"recovery/"+key+"/edition.json":raw}
        check=Mock(side_effect=ValueError("Material severe hazard change; hold"))
        self.assertFalse(recovery_allowed(files.get,self.air,t,check))
        check.assert_not_called()
        files[RECOVERY_MARKER]=json.dumps(marker).encode()
        self.assertTrue(recovery_allowed(files.get,self.air,t,check))
        check.assert_called_once_with(snapshot)
        self.assertTrue(replacement_marker(marker,original,self.air,self.air+dt.timedelta(minutes=30),admission=True))
        self.assertFalse(replacement_marker(marker,original,self.air,self.air+dt.timedelta(minutes=30)))
        self.assertFalse(recovery_allowed(files.get,self.air,t,Mock()))
        for field,value in (("originalSha256","c"*64),("slot","other"),("checkedAt","2026-12-16T12:20:00Z"),("reason","network timeout"),("schema",True)):
            files[RECOVERY_MARKER]=json.dumps(dict(marker,**{field:value})).encode()
            self.assertFalse(recovery_allowed(files.get,self.air,t,check))
        files[RECOVERY_MARKER]=json.dumps(marker).encode()
        with self.assertRaises(TimeoutError):recovery_allowed(files.get,self.air,t,Mock(side_effect=TimeoutError))
        files["approved-media.json"]=json.dumps([{"airAt":self.capture["airAt"]}]).encode()
        self.assertFalse(recovery_allowed(files.get,self.air,t,check))
        files["approved-media.json"]=b"[]"
        files["recovery/"+key+"/youtube-receipt.json"]=b"{}"
        self.assertFalse(recovery_allowed(files.get,self.air,t,check))
        del files["recovery/"+key+"/youtube-receipt.json"]
        files["recovery/"+key+"/edition.json"]=b"tampered"
        with self.assertRaisesRegex(ValueError,"digest"):recovery_allowed(files.get,self.air,t,check)
        files["live-approved-media.json"]=b"[]"
        self.assertTrue(recovery_allowed(files.get,self.air,t,check))

    def test_active_preair_owner_excludes_unrelated_and_completed(self):
        row = {"id": 1, "head_branch": "main", "event": "push",
               "status": "in_progress", "created_at": "2026-12-16T12:36:46Z"}
        rows = [row, dict(row,id=2,status="completed"),
                dict(row,id=3,created_at="2026-12-16T11:36:46Z"),
                dict(row,id=4,head_branch="feature"),
                dict(row,id=5,created_at="2026-12-16T13:34:00Z")]
        self.assertEqual(active_preair_runs(rows,self.air),[1])
    def test_transient_preair_owner_clears_without_ignoring_active(self):
        row = {"id": 77, "head_branch": "main", "event": "push",
               "status": "in_progress", "created_at": "2026-12-16T13:03:00Z"}
        elapsed = [0]
        def sleep(seconds):
            elapsed[0] += seconds
        def now():
            return self.air + dt.timedelta(minutes=4, seconds=elapsed[0])
        def fetch():
            return [row if elapsed[0] < 20 else dict(row,status="completed")]
        self.assertEqual(wait_for_preair_clear(fetch,self.air,now,sleep,lambda:elapsed[0]),[])
        self.assertEqual(elapsed[0],20)
        elapsed[0]=0
        self.assertEqual(wait_for_preair_clear(lambda:[row],self.air,now,sleep,lambda:elapsed[0]),[77])
        self.assertEqual(elapsed[0],90)
    def test_owner_wait_stops_before_capture_deadline(self):
        row = {"id": 78, "head_branch": "main", "event": "schedule",
               "status": "in_progress", "created_at": "2026-12-16T13:03:00Z"}
        elapsed=[0]
        def sleep(seconds):
            elapsed[0]+=seconds
        def now():
            return self.air + dt.timedelta(minutes=19, seconds=25+elapsed[0])
        self.assertEqual(wait_for_preair_clear(lambda:[row],self.air,now,sleep,lambda:elapsed[0]),[78])
        self.assertEqual(elapsed[0],5)
    def test_actual_failure_window(self):
        self.assertEqual(failure_air(self.event,self.capture,self.now),self.air)
        self.assertEqual(delay_for(self.air,self.now),692)
    def test_current_hour_and_expiry(self):
        self.assertEqual(failure_air(self.event,self.capture,stamp("2026-12-16T13:11:00Z")),self.air)
        for t in ("2026-12-16T13:20:00Z","2026-12-16T14:02:00Z","2026-12-16T12:44:59Z"):
            with self.assertRaises(ValueError):
                failure_air(self.event,self.capture,stamp(t))
    def test_wrong_source(self):
        for key,value in (("head_branch","feature"),("head_repository",{"full_name":"other/repo"}),
                          ("conclusion","success"),("name","another workflow"),("event","pull_request")):
            bad=dict(self.event,workflow_run=dict(self.event["workflow_run"],**{key:value}))
            with self.assertRaises(ValueError):
                failure_air(bad,self.capture,self.now)
    def test_wrong_capture(self):
        for key,value in (("slot","2026-12-16-08"),("late",True),("id","swc-invalid"),
                          ("capturedAt","2026-12-16T12:44:59Z"),("airAt","2026-12-16T13:01:00Z")):
            with self.assertRaises(ValueError):
                failure_air(self.event,dict(self.capture,**{key:value}),self.now)
    def test_exact_marker_and_dst(self):
        self.assertEqual(exact_push_air(self.capture,self.now),self.air)
        self.assertEqual(slot(stamp("2026-11-01T06:00:00Z")),"2026-11-01-01")
        self.assertEqual(slot(stamp("2026-11-01T07:00:00Z")),"2026-11-01-01-fold1")
        with self.assertRaises(ValueError):
            exact_push_air({"airAt":"2026-12-16T14:00:00Z"},self.now)

if __name__ == "__main__":
    unittest.main()
