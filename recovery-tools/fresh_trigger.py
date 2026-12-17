"""Pure slot selection for guarded recovery; all event data is treated as data."""
import datetime as dt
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
    if not -1200 < delta <= 900:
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
    if not 300 <= (air-captured).total_seconds() <= 900 or captured > now:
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

class TriggerTests(unittest.TestCase):
    def setUp(self):
        self.air = stamp("2026-12-16T13:00:00Z")
        self.now = stamp("2026-12-16T12:50:33Z")
        self.event = {"repository":{"full_name":REPO},"workflow_run":{
            "head_repository":{"full_name":REPO},"head_branch":"main",
            "name":PRODUCER,"conclusion":"failure","event":"push"}}
        self.capture = {"airAt":"2026-12-16T13:00:00Z","capturedAt":"2026-12-16T12:45:05Z",
                        "slot":"2026-12-16-07","id":"swc-20261216T124505Z","late":False}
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
