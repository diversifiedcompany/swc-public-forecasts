"""Bounded retry of the pinned Ampixa weight download, not the rendered forecast."""
import datetime
import email.utils
import pathlib
import time
import unittest

REPO = "ampixa/talkinghead"
REV = "4b65dd2b5df7c69264302a086d09dd999f26a185"

def throttle_response(error):
    seen = set()
    pending = [error]
    while pending:
        exc = pending.pop()
        if exc is None or id(exc) in seen:
            continue
        seen.add(id(exc))
        response = getattr(exc, "response", None)
        if getattr(response, "status_code", None) == 429:
            return response
        pending.extend((exc.__cause__, exc.__context__))
    return None

def retry_after(response, wall_clock):
    value = getattr(response, "headers", {}).get("Retry-After")
    if not value:
        return 0
    try:
        return max(0, int(value))
    except (ValueError, TypeError):
        try:
            date = email.utils.parsedate_to_datetime(value)
            if date.tzinfo is None:
                date = date.replace(tzinfo=datetime.timezone.utc)
            return max(0, date.timestamp() - wall_clock())
        except (ValueError, TypeError, OverflowError):
            return 0

def bounded_download(download, desk, sleep=time.sleep, wall_clock=time.time):
    # Per-render budget shared across all model files. Never restart synthesis or
    # use incomplete/obsolete weights to mask a provider rate-limit failure.
    remaining = 75.0
    completed = {}
    def wrapped(rel):
        nonlocal remaining
        root = completed.get(rel)
        if root is not None and (pathlib.Path(root) / rel).exists():
            return root
        for attempt in range(3):
            try:
                root = download(rel)
                if not (pathlib.Path(root) / rel).exists():
                    raise FileNotFoundError("Pinned model download incomplete")
                completed[rel] = root
                return root
            except Exception as exc:
                response = throttle_response(exc)
                if response is None or attempt == 2:
                    raise
                delay = max((8, 18)[attempt] + desk * 1.25, retry_after(response, wall_clock))
                if delay > remaining:
                    raise
                remaining -= delay
                print("Pinned avatar weights HTTP 429; bounded retry in", delay, "seconds", flush=True)
                sleep(delay)
    return wrapped

def install(weights, desk):
    if weights.HF_REPO != REPO or weights.HF_REVISION != REV:
        raise RuntimeError("Unreviewed Ampixa model revision; do not install retry")
    weights._download = bounded_download(weights._download, desk)

def self_test():
    import tempfile
    from types import SimpleNamespace
    from unittest.mock import Mock
    class Tests(unittest.TestCase):
        def limited(self, after=""):
            cause = RuntimeError("upstream throttle")
            cause.response = SimpleNamespace(status_code=429, headers={"Retry-After": after})
            outer = RuntimeError("wrapped missing snapshot")
            outer.__cause__ = cause
            return outer
        def test_retry_and_exact_cache(self):
            with tempfile.TemporaryDirectory() as d:
                root = pathlib.Path(d)
                (root / "common").mkdir()
                (root / "common/defaults.json").write_text("{}")
                fetch = Mock(side_effect=[self.limited("12"), root])
                waits = []
                fn = bounded_download(fetch, 0, sleep=waits.append)
                self.assertEqual(fn("common/defaults.json"), root)
                self.assertEqual(fn("common/defaults.json"), root)
                self.assertEqual(waits, [12])
                self.assertEqual(fetch.call_count, 2)
        def test_non_throttle_never_retried(self):
            fetch = Mock(side_effect=ValueError("integrity"))
            waits = []
            with self.assertRaises(ValueError):
                bounded_download(fetch, 0, sleep=waits.append)("common/defaults.json")
            self.assertEqual(fetch.call_count, 1)
            self.assertEqual(waits, [])
        def test_retry_after_above_budget_fails_closed(self):
            fetch = Mock(side_effect=self.limited("120"))
            waits = []
            with self.assertRaises(RuntimeError):
                bounded_download(fetch, 0, sleep=waits.append)("common/defaults.json")
            self.assertEqual(fetch.call_count, 1)
            self.assertEqual(waits, [])
        def test_attempt_limit(self):
            fetch = Mock(side_effect=self.limited())
            waits = []
            with self.assertRaises(RuntimeError):
                bounded_download(fetch, 6, sleep=waits.append)("common/defaults.json")
            self.assertEqual(fetch.call_count, 3)
            self.assertEqual(waits, [15.5, 25.5])
        def test_missing_file_never_cached(self):
            with tempfile.TemporaryDirectory() as d:
                fetch = Mock(return_value=pathlib.Path(d))
                with self.assertRaises(FileNotFoundError):
                    bounded_download(fetch, 0, sleep=lambda _: None)("common/defaults.json")
                self.assertEqual(fetch.call_count, 1)
        def test_pinned_revision(self):
            with self.assertRaises(RuntimeError):
                install(SimpleNamespace(HF_REPO=REPO, HF_REVISION="other"), 0)
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not result.wasSuccessful():
        raise SystemExit(1)
if __name__ == "__main__":
    self_test()
