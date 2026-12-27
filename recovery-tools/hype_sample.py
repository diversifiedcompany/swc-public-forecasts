"""Trial only: capture a real edition with the hyperbole switch on, for review.
Nothing here is published or aired."""
import datetime as dt, importlib, json, os, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
os.environ["SWC_HYPE"] = "1"
m = importlib.import_module("crew-hourly")
work = pathlib.Path(sys.argv[1])
now = dt.datetime.now(dt.timezone.utc)
air = (now + dt.timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
key = "trial-" + air.strftime("%Y-%m-%d-%H")
m.requested_plan = lambda root, a, t=None: dict(eligible=True, slot=key, late=False)
m.window = lambda *a, **k: None
work.mkdir(parents=True, exist_ok=True)
root = work / "edition"
m.capture(root, air, key)
j = json.loads((root / "edition.json").read_text())
m.validate_snow_edition(j)
lines = [f"Stevens Weather Center hyperbole sample, edition for {air.astimezone(m.CT).strftime('%-I %p %Z')} ({j['crew']} crew). Not aired.", ""]
for r in j["reports"]:
    h = r.get("hype")
    lines.append(f"== {r['name']} ({r['title']})" + ("  [serious desk: no jokes]" if r["serious"] else ""))
    lines.append(r["intro"] + " " + r["script"])
    for b in r.get("dramas", []):
        lines.append("  Drama line: " + b["text"])
    lines.append("  NEW hyperbole line: " + (h["text"] if h else "none (safety gate: alert, hazard words, world or alerts desk, or no matching weather)"))
    lines.append("")
(work / "hype-scripts.txt").write_text("\n".join(lines))
print("\n".join(lines))
