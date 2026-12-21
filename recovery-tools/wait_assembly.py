"""Prewarm independent admission without authorizing an unassembled edition."""
import datetime as dt
import json
import os
import sys
import time
import unittest
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

REPO = "diversifiedcompany/swc-public-forecasts"


def assembly_state(payload, run_id):
    """Only an exact successful assembly job from this workflow run is eligible."""
    if not isinstance(payload, dict):
        raise ValueError("Invalid workflow response")
    jobs = payload.get("jobs")
    if not isinstance(jobs, list) or payload.get("total_count") != len(jobs):
        raise ValueError("Incomplete workflow job inventory")
    if any(not isinstance(j, dict) for j in jobs):
        raise ValueError("Invalid job record")
    matches = [j for j in jobs if j.get("name") == "assemble"]
    if len(matches) > 1:
        raise ValueError("Ambiguous assembly job")
    if not matches:
        return "pending"
    job = matches[0]
    if job.get("run_id") != run_id:
        raise ValueError("Assembly belongs to a different run")
    if job.get("status") == "completed":
        return "success" if job.get("conclusion") == "success" else "failed"
    if job.get("conclusion") is not None:
        raise ValueError("Inconsistent assembly state")
    if job.get("status") not in {"queued", "in_progress", "waiting", "pending", "requested"}:
        raise ValueError("Unknown assembly state")
    return "pending"


def wait():
    if os.environ["GITHUB_REPOSITORY"] != REPO:
        raise ValueError("Wrong repository")
    run_id = int(os.environ["GITHUB_RUN_ID"])
    if run_id <= 0:
        raise ValueError("Invalid run identity")
    air = dt.datetime.fromisoformat(os.environ["AIR_AT"].replace("Z", "+00:00"))
    if air.utcoffset() is None or air.minute or air.second or air.microsecond:
        raise ValueError("Invalid exact airtime")
    deadline = air + dt.timedelta(minutes=9, seconds=45)
    endpoint = f"https://api.github.com/repos/{REPO}/actions/runs/{run_id}/jobs?filter=latest&per_page=100"
    request = Request(endpoint, headers={
        "Authorization": "Bearer " + os.environ["GH_TOKEN"],
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    while dt.datetime.now(dt.timezone.utc) < deadline:
        try:
            with urlopen(request, timeout=8) as response:
                state = assembly_state(json.load(response), run_id)
            if state == "success":
                print("Exact successful assembly confirmed for this workflow run", flush=True)
                return
            if state == "failed":
                raise RuntimeError("Assembly did not succeed; no admission")
        except HTTPError as exc:
            if exc.code not in {429, 500, 502, 503, 504}:
                raise
            print("Transient workflow inventory HTTP status", exc.code, flush=True)
        except (URLError, TimeoutError):
            print("Transient workflow inventory transport failure", flush=True)
        # Limit shared repository API use while render time remains generous.
        remaining = (air - dt.datetime.now(dt.timezone.utc)).total_seconds()
        time.sleep(15 if remaining > 120 else 3)
    raise TimeoutError("Assembly not verified before bounded admission deadline")


class AssemblyStateTests(unittest.TestCase):
    def evaluate(self, *jobs):
        return assembly_state({"total_count": len(jobs), "jobs": list(jobs)}, 123)

    def job(self, status="completed", conclusion="success", name="assemble", run_id=123):
        return dict(name=name, status=status, conclusion=conclusion, run_id=run_id)

    def test_exact_success(self):
        self.assertEqual(self.evaluate(self.job()), "success")

    def test_unavailable_and_active(self):
        self.assertEqual(self.evaluate(self.job(name="presenters")), "pending")
        self.assertEqual(self.evaluate(self.job("in_progress", None)), "pending")

    def test_terminal_failures(self):
        for conclusion in ("failure", "cancelled", "skipped", "timed_out", None):
            self.assertEqual(self.evaluate(self.job(conclusion=conclusion)), "failed")

    def test_wrong_run_and_duplicate(self):
        with self.assertRaises(ValueError):
            self.evaluate(self.job(run_id=124))
        with self.assertRaises(ValueError):
            self.evaluate(self.job(), self.job())

    def test_incomplete_or_inconsistent(self):
        with self.assertRaises(ValueError):
            assembly_state({"total_count": 2, "jobs": [self.job()]}, 123)
        with self.assertRaises(ValueError):
            self.evaluate(self.job("in_progress", "success"))


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        unittest.main(argv=[sys.argv[0]])
    elif sys.argv[1:] == ["wait"]:
        wait()
    else:
        raise SystemExit("Expected test or wait")
