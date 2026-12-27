"""Trial only: fetch the free data the Hunker wide card uses, for a sample.
NWS point alerts and the SWC weather adapter (MET Norway), one place at a time."""
import gzip, json, sys, time, urllib.request
UA = {"User-Agent": "StevensWeatherCenter/1.0 (https://stevensweathercenter.com)", "Accept": "application/geo+json, application/json"}
def get(url):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return r.read().decode()
        except Exception as exc:
            err = exc; time.sleep(2 + attempt * 3)
    raise err
rows = json.load(open(sys.argv[1]))
out = {}
for tier, name, state, lat, lon in rows:
    p = f"{lat:.4f},{lon:.4f}"
    rec = {"tier": tier, "name": name, "state": state}
    for kind, url in (("alerts", "https://api.weather.gov/alerts/active?status=actual&point=" + p),
                      ("forecast", f"https://stevensweathercenter.com/api/weather?kind=forecast&latitude={lat:.4f}&longitude={lon:.4f}")):
        try:
            rec[kind] = get(url); rec[kind + "At"] = time.time()
        except Exception as exc:
            rec[kind + "Error"] = type(exc).__name__ + ": " + str(exc)[:200]
        time.sleep(0.7)
    out[p] = rec
    print(name, state, "ok" if "alerts" in rec and "forecast" in rec else "held", flush=True)
with gzip.open(sys.argv[2], "wt") as f:
    json.dump(dict(fetchedAt=time.time(), places=out), f)
