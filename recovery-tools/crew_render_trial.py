"""Trial only: full render of one Overnight desk from a real captured edition, portrait read locally."""
import importlib, json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
m = importlib.import_module("crew-hourly")
src, index, work, models = pathlib.Path(sys.argv[1]), int(sys.argv[2]), pathlib.Path(sys.argv[3]), pathlib.Path(sys.argv[4])
j = json.loads(src.read_text())
air = j["airAt"]; j["crew"] = "overnight"
for k, d in enumerate(m.OVERNIGHT):
    r = j["reports"][k]
    r.update(id=d[0], name=d[1], voice=d[2], lang=d[3], portrait=d[5], intro=f"I'm {d[1]} with Stevens Weather Center.")
root = work / "edition"; root.mkdir(parents=True, exist_ok=True)
(root / "edition.json").write_text(json.dumps(j))
real_get = m.get
def get(url, *a, **k):
    if url.startswith("https://stevensweathercenter.com/weather-team/"):
        return (pathlib.Path(__file__).with_name("trial-portraits") / url.rsplit("/", 1)[1]).read_bytes()
    return real_get(url, *a, **k)
m.get = get
m.crew_desks = lambda a: m.OVERNIGHT
import datetime as _dt
m.NEW_CREWS_FROM = _dt.datetime(2000,1,1,tzinfo=_dt.timezone.utc)
m.crew_for = lambda a: "overnight"
try:
    m.render(root, index, work / "out", models)
except BaseException:
    import traceback
    for line in traceback.format_exc().strip().splitlines()[-12:]:
        print("::error::" + line.replace("%", "%25"), flush=True)
    raise
print("::warning::render trial ok for", j["reports"][index]["id"])
