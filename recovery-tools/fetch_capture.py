"""Bounded exact-run capture transfer. No prior-run fallback."""
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import unittest

def timestamp(s):
    v = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    if v.tzinfo is None:
        raise ValueError("Missing capture time zone")
    return v

def fetch(repo, run, slot, air, out, *, execute=subprocess.run, pause=time.sleep,
          attempts=96, deadline_seconds=480):
    if not re.fullmatch(r"[0-9]+", run) or repo != "diversifiedcompany/swc-public-forecasts":
        raise ValueError("Unexpected source run")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}-\d{2}(?:-fold1)?", slot):
        raise ValueError("Invalid slot")
    out = pathlib.Path(out)
    if out.exists():
        raise ValueError("Capture destination already exists")
    stop = time.monotonic() + deadline_seconds
    for i in range(attempts):
        remaining = stop - time.monotonic()
        if remaining <= 0:
            break
        with tempfile.TemporaryDirectory(prefix="swc-capture-", dir=out.parent) as tmp:
            dest = pathlib.Path(tmp) / "edition"
            try:
                result = execute(["gh", "run", "download", run, "--repo", repo,
                                  "--name", "captured-official-weather", "--dir", str(dest)],
                                 timeout=min(20, remaining), check=False)
                ok = result.returncode == 0
            except subprocess.TimeoutExpired:
                ok = False
            if ok:
                snapshot = json.loads((dest / "edition.json").read_text())
                if snapshot["slot"] != slot or timestamp(snapshot["airAt"]) != timestamp(air):
                    raise ValueError("Capture identity mismatch; no render")
                dest.rename(out)
                print("Exact current-run capture downloaded", run, slot)
                return
        if i + 1 < attempts and time.monotonic() < stop:
            pause(min(5, max(0, stop-time.monotonic())))
    raise RuntimeError("Current-run capture transfer unavailable before deadline")

class CaptureTests(unittest.TestCase):
    repo = "diversifiedcompany/swc-public-forecasts"
    slot = "2026-12-16-10"
    air = "2026-12-16T16:00:00Z"

    def test_transient_download_race(self):
        calls = []
        def download(args, **kw):
            calls.append(args)
            dest = pathlib.Path(args[-1])
            dest.mkdir()
            if len(calls) == 1:
                (dest / "partial").write_text("incomplete")
                return subprocess.CompletedProcess(args, 1)
            (dest / "edition.json").write_text(json.dumps(
                {"slot": self.slot, "airAt": "2026-12-16T16:00:00+00:00"}))
            return subprocess.CompletedProcess(args, 0)
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "edition"
            fetch(self.repo, "123", self.slot, self.air, out, execute=download,
                  pause=lambda _: None, attempts=2)
            self.assertTrue((out / "edition.json").is_file())
            self.assertFalse((out / "partial").exists())
            self.assertEqual(len(calls), 2)
            self.assertTrue(all(c[3] == "123" for c in calls))

    def test_wrong_slot_never_admitted(self):
        def download(args, **kw):
            dest = pathlib.Path(args[-1])
            dest.mkdir()
            (dest / "edition.json").write_text(json.dumps(
                {"slot": "2026-12-16-09", "airAt": self.air}))
            return subprocess.CompletedProcess(args, 0)
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "edition"
            with self.assertRaisesRegex(ValueError, "identity mismatch"):
                fetch(self.repo, "123", self.slot, self.air, out, execute=download)
            self.assertFalse(out.exists())

    def test_exhaustion_no_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "edition"
            with self.assertRaises(RuntimeError):
                fetch(self.repo, "123", self.slot, self.air, out,
                      execute=lambda *a, **k: subprocess.CompletedProcess(a, 1),
                      pause=lambda _: None, attempts=2)
            self.assertFalse(out.exists())

if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        unittest.main(argv=[sys.argv[0]], verbosity=2)
    else:
        fetch(*sys.argv[1:6])
