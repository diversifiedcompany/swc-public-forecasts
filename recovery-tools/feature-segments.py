"""Two rotating SWC hourly feature segments: attractions weather and sports weather.

Off by default. Nothing here airs unless feature-segments.json enables a segment
AND the station wheel is separately updated to play it. Official public weather
inputs only: NWS for US points, MET Norway (CC BY 4.0) via SWC for world points.

Usage:
  feature-segments.py test
  feature-segments.py capture attractions|sports OUTDIR [AIR_ISO]
  feature-segments.py render OUTDIR RENDERDIR MODELS
"""
import datetime as dt, importlib, json, os, pathlib as pl, re, sys, subprocess as sp
from zoneinfo import ZoneInfo

HERE = pl.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
crew = importlib.import_module("crew-hourly")
U, CT = crew.U, crew.CT
SWITCH = HERE / "feature-segments.json"

# Which desk of the crew on duty presents each feature (same desk in every crew).
DESK_FOR = {"attractions": 4, "sports": 1}   # World weather desk; Upcoming forecast desk

# name, place line, lat, lon, local zone. US points use NWS; world points use MET Norway via SWC.
US_ATTRACTIONS = [
 ("Walt Disney World", "near Orlando, Florida", 28.3852, -81.5639, "America/New_York"),
 ("Disneyland", "in Anaheim, California", 33.8121, -117.9190, "America/Los_Angeles"),
 ("the Statue of Liberty", "in New York Harbor", 40.6892, -74.0445, "America/New_York"),
 ("the Grand Canyon", "at the South Rim in Arizona", 36.0544, -112.1401, "America/Phoenix"),
 ("Yellowstone National Park", "near Old Faithful, Wyoming", 44.4605, -110.8281, "America/Denver"),
 ("Yosemite Valley", "in California", 37.7456, -119.5936, "America/Los_Angeles"),
 ("the Las Vegas Strip", "in Nevada", 36.1147, -115.1728, "America/Los_Angeles"),
 ("Niagara Falls", "in New York", 43.0828, -79.0742, "America/New_York"),
 ("the Golden Gate Bridge", "in San Francisco", 37.8199, -122.4783, "America/Los_Angeles"),
 ("Mount Rushmore", "in South Dakota", 43.8791, -103.4591, "America/Denver"),
 ("Times Square", "in New York City", 40.7580, -73.9855, "America/New_York"),
 ("the National Mall", "in Washington, D.C.", 38.8895, -77.0353, "America/New_York"),
 ("Universal Orlando", "in Florida", 28.4743, -81.4677, "America/New_York"),
 ("Kennedy Space Center", "on Florida's Space Coast", 28.5729, -80.6490, "America/New_York"),
 ("Great Smoky Mountains National Park", "near Gatlinburg, Tennessee", 35.7143, -83.5102, "America/New_York"),
 ("the Gateway Arch", "in St. Louis", 38.6247, -90.1848, "America/Chicago"),
 ("Navy Pier", "in Chicago", 41.8917, -87.6086, "America/Chicago"),
 ("the French Quarter", "in New Orleans", 29.9584, -90.0644, "America/Chicago"),
 ("the Alamo", "in San Antonio", 29.4260, -98.4861, "America/Chicago"),
 ("the Space Needle", "in Seattle", 47.6205, -122.3493, "America/Los_Angeles"),
 ("the Hollywood Walk of Fame", "in Los Angeles", 34.1016, -118.3269, "America/Los_Angeles"),
 ("Waikiki Beach", "in Honolulu, Hawaii", 21.2793, -157.8292, "Pacific/Honolulu"),
 ("Zion National Park", "in Utah", 37.2002, -112.9873, "America/Denver"),
 ("Arches National Park", "near Moab, Utah", 38.7331, -109.5925, "America/Denver"),
 ("Graceland", "in Memphis", 35.0477, -90.0260, "America/Chicago"),
 ("the Mall of America", "in Bloomington, Minnesota", 44.8549, -93.2422, "America/Chicago"),
 ("Mackinac Island", "in Michigan", 45.8492, -84.6189, "America/Detroit"),
 ("Indiana Dunes", "along Lake Michigan in Indiana", 41.6533, -87.0524, "America/Chicago"),
 ("Cedar Point", "in Sandusky, Ohio", 41.4822, -82.6835, "America/New_York"),
 ("the Liberty Bell", "in Philadelphia", 39.9496, -75.1503, "America/New_York"),
 ("Boston Common", "in Boston", 42.3550, -71.0656, "America/New_York"),
 ("Myrtle Beach", "in South Carolina", 33.6891, -78.8867, "America/New_York"),
 ("Pikes Peak", "near Colorado Springs", 38.8409, -105.0423, "America/Denver"),
 ("Key West", "in the Florida Keys", 24.5551, -81.7800, "America/New_York"),
 ("Monument Valley", "on the Utah and Arizona line", 36.9980, -110.0985, "America/Denver"),
 ("Grand Teton National Park", "in Wyoming", 43.7904, -110.6818, "America/Denver"),
 ("Acadia National Park", "on the coast of Maine", 44.3386, -68.2733, "America/New_York"),
 ("Lake Tahoe", "on the California and Nevada line", 39.0968, -120.0324, "America/Los_Angeles"),
 ("Denali National Park", "in Alaska", 63.7326, -148.9172, "America/Anchorage"),
 ("the Mississippi Riverfront", "in Memphis", 35.1495, -90.0490, "America/Chicago"),
]
WORLD_ATTRACTIONS = [
 ("the Eiffel Tower", "in Paris", 48.8584, 2.2945, "Europe/Paris"),
 ("the Colosseum", "in Rome", 41.8902, 12.4922, "Europe/Rome"),
 ("Big Ben", "in London", 51.5007, -0.1246, "Europe/London"),
 ("Machu Picchu", "in Peru", -13.1631, -72.5450, "America/Lima"),
 ("the Pyramids of Giza", "in Egypt", 29.9792, 31.1342, "Africa/Cairo"),
 ("the Great Wall", "near Beijing", 40.3588, 116.0200, "Asia/Shanghai"),
 ("the Taj Mahal", "in Agra, India", 27.1751, 78.0421, "Asia/Kolkata"),
 ("the Sydney Opera House", "in Australia", -33.8568, 151.2153, "Australia/Sydney"),
 ("Christ the Redeemer", "in Rio de Janeiro", -22.9519, -43.2105, "America/Sao_Paulo"),
 ("Lake Louise", "in Banff National Park, Canada", 51.4254, -116.1773, "America/Edmonton"),
 ("the CN Tower", "in Toronto", 43.6426, -79.3871, "America/Toronto"),
 ("Chichen Itza", "on Mexico's Yucatan Peninsula", 20.6843, -88.5678, "America/Merida"),
 ("Cancun", "in Mexico", 21.1619, -86.8515, "America/Cancun"),
 ("Tokyo Disneyland", "in Japan", 35.6329, 139.8804, "Asia/Tokyo"),
 ("Disneyland Paris", "in France", 48.8674, 2.7836, "Europe/Paris"),
 ("the Acropolis", "in Athens", 37.9715, 23.7257, "Europe/Athens"),
 ("the Sagrada Familia", "in Barcelona", 41.4036, 2.1744, "Europe/Madrid"),
 ("Santorini", "in Greece", 36.4618, 25.3753, "Europe/Athens"),
 ("Petra", "in Jordan", 30.3285, 35.4444, "Asia/Amman"),
 ("Angkor Wat", "in Cambodia", 13.4125, 103.8670, "Asia/Phnom_Penh"),
 ("Mount Fuji", "from Lake Kawaguchi, Japan", 35.4983, 138.7611, "Asia/Tokyo"),
 ("Stonehenge", "in England", 51.1789, -1.8262, "Europe/London"),
 ("Neuschwanstein Castle", "in Germany", 47.5576, 10.7498, "Europe/Berlin"),
 ("Zermatt and the Matterhorn", "in Switzerland", 46.0207, 7.7491, "Europe/Zurich"),
 ("Victoria Falls", "in southern Africa", -17.9243, 25.8572, "Africa/Harare"),
 ("the Burj Khalifa", "in Dubai", 25.1972, 55.2744, "Asia/Dubai"),
 ("Iguazu Falls", "in Argentina and Brazil", -25.6953, -54.4367, "America/Argentina/Buenos_Aires"),
 ("the Blue Lagoon", "in Iceland", 63.8804, -22.4495, "Atlantic/Reykjavik"),
]
US_PER_SEGMENT, WORLD_PER_SEGMENT = 3, 2

# Home venues: stadium, city, lat, lon, roof (open | dome | retractable | covered).
NFL_VENUES = {
 "Arizona Cardinals": ("State Farm Stadium", "Glendale, Arizona", 33.5276, -112.2626, "retractable"),
 "Atlanta Falcons": ("Mercedes-Benz Stadium", "Atlanta", 33.7554, -84.4008, "retractable"),
 "Baltimore Ravens": ("M&T Bank Stadium", "Baltimore", 39.2780, -76.6227, "open"),
 "Buffalo Bills": ("Highmark Stadium", "Orchard Park, New York", 42.7740, -78.7870, "open"),
 "Carolina Panthers": ("Bank of America Stadium", "Charlotte", 35.2258, -80.8528, "open"),
 "Chicago Bears": ("Soldier Field", "Chicago", 41.8623, -87.6167, "open"),
 "Cincinnati Bengals": ("Paycor Stadium", "Cincinnati", 39.0955, -84.5161, "open"),
 "Cleveland Browns": ("Huntington Bank Field", "Cleveland", 41.5061, -81.6995, "open"),
 "Dallas Cowboys": ("AT&T Stadium", "Arlington, Texas", 32.7473, -97.0945, "retractable"),
 "Denver Broncos": ("Empower Field at Mile High", "Denver", 39.7439, -105.0201, "open"),
 "Detroit Lions": ("Ford Field", "Detroit", 42.3400, -83.0456, "dome"),
 "Green Bay Packers": ("Lambeau Field", "Green Bay", 44.5013, -88.0622, "open"),
 "Houston Texans": ("NRG Stadium", "Houston", 29.6847, -95.4107, "retractable"),
 "Indianapolis Colts": ("Lucas Oil Stadium", "Indianapolis", 39.7601, -86.1639, "retractable"),
 "Jacksonville Jaguars": ("EverBank Stadium", "Jacksonville", 30.3239, -81.6373, "open"),
 "Kansas City Chiefs": ("Arrowhead Stadium", "Kansas City", 39.0489, -94.4839, "open"),
 "Las Vegas Raiders": ("Allegiant Stadium", "Las Vegas", 36.0909, -115.1833, "dome"),
 "Los Angeles Chargers": ("SoFi Stadium", "Inglewood, California", 33.9535, -118.3392, "covered"),
 "Los Angeles Rams": ("SoFi Stadium", "Inglewood, California", 33.9535, -118.3392, "covered"),
 "Miami Dolphins": ("Hard Rock Stadium", "Miami Gardens", 25.9580, -80.2389, "open"),
 "Minnesota Vikings": ("U.S. Bank Stadium", "Minneapolis", 44.9736, -93.2575, "dome"),
 "New England Patriots": ("Gillette Stadium", "Foxborough, Massachusetts", 42.0909, -71.2643, "open"),
 "New Orleans Saints": ("Caesars Superdome", "New Orleans", 29.9511, -90.0812, "dome"),
 "New York Giants": ("MetLife Stadium", "East Rutherford, New Jersey", 40.8135, -74.0745, "open"),
 "New York Jets": ("MetLife Stadium", "East Rutherford, New Jersey", 40.8135, -74.0745, "open"),
 "Philadelphia Eagles": ("Lincoln Financial Field", "Philadelphia", 39.9008, -75.1675, "open"),
 "Pittsburgh Steelers": ("Acrisure Stadium", "Pittsburgh", 40.4468, -80.0158, "open"),
 "San Francisco 49ers": ("Levi's Stadium", "Santa Clara, California", 37.4030, -121.9700, "open"),
 "Seattle Seahawks": ("Lumen Field", "Seattle", 47.5952, -122.3316, "open"),
 "Tampa Bay Buccaneers": ("Raymond James Stadium", "Tampa", 27.9759, -82.5033, "open"),
 "Tennessee Titans": ("Nissan Stadium", "Nashville", 36.1665, -86.7713, "open"),
 "Washington Commanders": ("Northwest Stadium", "Landover, Maryland", 38.9077, -76.8645, "open"),
}
ROOF_WORDS = {
 "dome": "{stadium} has a fixed roof, so the weather won't be a factor on the field.",
 "covered": "{stadium} is covered, so the field stays out of the weather.",
 "retractable": "{stadium} has a retractable roof, so conditions on the field depend on whether it's open.",
}
MAX_GAMES, GAME_WINDOW_HOURS = 5, 30


def switch():
    s = json.loads(SWITCH.read_text())
    assert set(s) == {"attractions", "sports"}
    for k in s.values():
        assert isinstance(k["enabled"], bool) and isinstance(k["name"], str) and k["name"].strip()
    assert s["sports"]["logos"] is False, "Team logos stay off until the owner decides"
    return s


def attraction_pick(air):
    h = int(air.timestamp() // 3600)
    us = [US_ATTRACTIONS[(h * US_PER_SEGMENT + k) % len(US_ATTRACTIONS)] for k in range(US_PER_SEGMENT)]
    world = [WORLD_ATTRACTIONS[(h * WORLD_PER_SEGMENT + k) % len(WORLD_ATTRACTIONS)] for k in range(WORLD_PER_SEGMENT)]
    return us, world


SYMBOLS = {
 "clearsky": "clear skies", "fair": "mostly clear skies", "partlycloudy": "a mix of sun and clouds",
 "cloudy": "cloudy skies", "fog": "fog", "lightrain": "light rain", "rain": "rain", "heavyrain": "heavy rain",
 "lightrainshowers": "a few light showers", "rainshowers": "rain showers", "heavyrainshowers": "heavy showers",
 "lightsleet": "light sleet", "sleet": "sleet", "heavysleet": "heavy sleet",
 "lightsleetshowers": "sleet showers", "sleetshowers": "sleet showers", "heavysleetshowers": "heavy sleet showers",
 "lightsnow": "light snow", "snow": "snow", "heavysnow": "heavy snow",
 "lightsnowshowers": "light snow showers", "snowshowers": "snow showers", "heavysnowshowers": "heavy snow showers",
}


def symbol_words(code, night=False):
    base = code.split("_")[0]
    thunder = "thunder" in base
    base = base.replace("andthunder", "")
    text = SYMBOLS.get(base)
    if text is None:
        raise ValueError("Unknown MET Norway symbol " + code)
    return text + (" with thunder" if thunder else "")


def symbol_label(code):
    w = symbol_words(code)
    return w[0].upper() + w[1:]


def world_point(item, air):
    name, place, lat, lon, zone = item
    u = f"https://stevensweathercenter.com/api/weather?kind=tracker-forecast&latitude={lat:.4f}&longitude={lon:.4f}"
    j = crew.get(u)
    assert not j.get("swcCacheStale")
    p = j["properties"]
    issue = crew.stamp(p["meta"]["updated_at"])
    assert -300 <= (crew.now() - issue).total_seconds() <= 43200
    x = min(p["timeseries"], key=lambda a: abs((crew.stamp(a["time"]) - air).total_seconds()))
    assert abs((crew.stamp(x["time"]) - air).total_seconds()) <= 7200
    t = x["data"]["instant"]["details"]["air_temperature"]
    assert -100 < t < 70
    code = (x["data"].get("next_1_hours") or x["data"].get("next_6_hours"))["summary"]["symbol_code"]
    symbol_words(code)
    return dict(kind="world", name=name, place=place, lat=lat, lon=lon, zone=zone, temp=round(t * 9 / 5 + 32),
                symbol=code, valid=x["time"], issue=issue.isoformat(), source="MET Norway via SWC (CC BY 4.0)")


def us_point(item, air):
    name, place, lat, lon, zone = item
    c = crew.point((name, f"{lat:.4f},{lon:.4f}"), air)
    p = c["periods"][0]
    return dict(kind="us", name=name, place=place, lat=lat, lon=lon, zone=zone, period=p, issue=c["issue"],
                source="National Weather Service")


def attraction_words(x):
    if x["kind"] == "us":
        w = crew.words(x["period"])
        return [f"Let's check {x['name']} {x['place']}.", w]
    t = crew.stamp(x["valid"]).astimezone(ZoneInfo(x["zone"]))
    local = "midnight" if (t.hour, t.minute) == (0, 0) else "noon" if (t.hour, t.minute) == (12, 0) else crew.spoken_time(t, t.tzinfo)
    return [f"Over at {x['name']} {x['place']}, it's around {local} local time.",
            f"Expect {symbol_words(x['symbol'])}, with temperatures near {x['temp']} degrees."]


def short_name(name):
    return name[4:] if name.startswith("the ") else name


def attraction_line(x):
    n = short_name(x["name"])
    n = n[0].upper() + n[1:]
    if x["kind"] == "us":
        p = x["period"]
        return f"{n} | {p['period']}: {p['temp']} F | {p['conditions']}"
    return f"{n} | {x['temp']} F | {symbol_label(x['symbol'])}"


def build_attractions(items, air, desk, name):
    lines, rows, spoken = [], [], []
    for i, x in enumerate(items):
        lines.append(attraction_line(x))
        for s in attraction_words(x):
            spoken.append(s); rows.append(i)
    intro = f"I'm {desk[1]} with Stevens Weather Center, and this is {name}."
    spoken.append("If you're heading out to see the sights, check the latest forecast before you go.")
    rows.append(None)
    sources = sorted({x["source"] for x in items})
    return dict(lines=lines, sentences=spoken, rows=rows, intro=intro, source="; ".join(sources))


# ---------------- sports ----------------

def schedule_games(air):
    """Games from the configured schedule source. 'manual' = sports/schedule.json,
    entered from the leagues' published schedules (facts only, no logos)."""
    src = switch()["sports"]["scheduleSource"]
    assert src == "manual", "Only the manual published-schedule source is enabled"
    rows = json.loads((HERE / "sports" / "schedule.json").read_text())["games"]
    out = []
    for g in rows:
        k = crew.stamp(g["kickoff"])
        if air - dt.timedelta(minutes=10) <= k <= air + dt.timedelta(hours=GAME_WINDOW_HOURS):
            v = g.get("venue") or dict(zip(("stadium", "city", "lat", "lon", "roof"), NFL_VENUES[g["home"]]))
            assert v["roof"] in ("open", "dome", "retractable", "covered")
            out.append(dict(g, venue=v))
    out.sort(key=lambda g: (g["venue"]["roof"] != "open", g["kickoff"]))
    return sorted(out[:MAX_GAMES], key=lambda g: g["kickoff"])


def hourly_at(lat, lon, when):
    u = crew.get(f"https://api.weather.gov/points/{lat:.4f},{lon:.4f}")["properties"]["forecastHourly"]
    assert re.fullmatch(r"https://api\.weather\.gov/gridpoints/[A-Z]{3}/\d+,\d+/forecast/hourly", u)
    p = crew.get(u, 4000000, 3600)["properties"]
    issue = crew.stamp(p["updateTime"])
    assert -300 <= (crew.now() - issue).total_seconds() <= 43200
    for x in p["periods"]:
        if crew.stamp(x["startTime"]) <= when < crew.stamp(x["endTime"]):
            assert type(x["temperature"]) is int and x["temperatureUnit"] == "F"
            pop = (x.get("probabilityOfPrecipitation") or {}).get("value")
            return dict(temp=x["temperature"], conditions=crew.safe(x["shortForecast"]),
                        wind=crew.safe(x["windDirection"] + " " + x["windSpeed"]),
                        chance=pop if type(pop) in (int, float) else None,
                        start=x["startTime"], issue=issue.isoformat(), source=u)
    raise ValueError("Kickoff outside the NWS hourly forecast")


def day_words(kickoff, air):
    k, a = kickoff.astimezone(CT), air.astimezone(CT)
    part = "morning" if k.hour < 12 else "afternoon" if k.hour < 17 else "evening" if k.hour < 20 else "night"
    days = (k.date() - a.date()).days
    if days == 0:
        return "Tonight" if part == "night" else "This " + part
    if days == 1:
        return "Tomorrow " + part
    return k.strftime("%A") + " " + part


def clock(t):
    local = t.astimezone(CT)
    return local.strftime("%I:%M %p").lstrip("0").replace(":00 ", " ")


def matchup(g):
    joiner = " vs. " if g.get("neutral") else " at "
    return g["away"] + joiner + g["home"]


def spoken_matchup(g):
    if g.get("neutral"):
        return g["away"] + " and " + g["home"] + " meet"
    return "the " + g["away"] + " visit the " + g["home"]


def game_words(g, air):
    k = crew.stamp(g["kickoff"])
    v = g["venue"]
    lead = f"{day_words(k, air)}, {('in the ' + g['event'] + ', ') if g.get('event') else ''}{spoken_matchup(g)} at {v['stadium']} in {v['city']}, kicking off at {crew.spoken_time(k, CT)}, Central time."
    f = g["forecast"]
    sky = crew.condition_copy(f["conditions"])
    direction, _, speed = f["wind"].partition(" ")
    wind = "with light winds" if direction.lower() == "calm" or speed.strip() in ("0 mph", "") else \
        "with " + crew.DIRECTIONS.get(direction, direction.lower()) + " winds at " + re.sub(r"\bmph\b", "miles per hour", speed)
    roof = v["roof"]
    if roof == "open":
        weather = f"At kickoff, {sky} and about {f['temp']} degrees, {wind}."
    else:
        weather = ROOF_WORDS[roof].format(stadium=v["stadium"]) + f" Outside the stadium, {sky}, around {f['temp']} degrees."
    out = [lead, weather]
    if roof == "open" and f["chance"] is not None and f["chance"] >= 30:
        out.append(f"There's a {round(f['chance'])} percent chance of precipitation around game time.")
    return out


def game_line(g):
    k = crew.stamp(g["kickoff"])
    f, roof = g["forecast"], g["venue"]["roof"]
    weather = f"{f['temp']} F | {f['conditions']}" if roof == "open" else ("Indoors | outside " + str(f["temp"]) + " F")
    return f"{g.get('label') or matchup(g)} | {clock(k)} CT | {weather}"


def build_sports(games, air, desk, name):
    lines, rows, spoken = [], [], []
    for i, g in enumerate(games):
        lines.append(game_line(g))
        for s in game_words(g, air):
            spoken.append(s); rows.append(i)
    intro = f"I'm {desk[1]} with Stevens Weather Center, and this is {name}."
    spoken.append("Game times can change, so check with the teams before you head to the stadium.")
    rows.append(None)
    return dict(lines=lines, sentences=spoken, rows=rows, intro=intro,
                source="NWS hourly forecasts at kickoff | Game times from published league schedules")


# ---------------- capture ----------------

def presenter(air, kind):
    name = crew.crew_for(air)
    if name != "morning" and not crew.crew_live(name):
        name = "morning"
    return name, crew.CREWS[name][DESK_FOR[kind]]


def capture(kind, out, air):
    s = switch()[kind]
    out.mkdir(parents=True, exist_ok=False)
    t = crew.now().replace(microsecond=0)
    crew_name, desk = presenter(air, kind)
    if kind == "attractions":
        us, world = attraction_pick(air)
        items = []
        for it in us:
            try: items.append(us_point(it, air))
            except Exception as e: print("Attraction held", it[0], type(e).__name__, e, flush=True)
        for it in world:
            try: items.append(world_point(it, air))
            except Exception as e: print("Attraction held", it[0], type(e).__name__, e, flush=True)
        assert len(items) >= 3, "Too few verified attraction forecasts"
        body = build_attractions(items, air, desk, s["name"])
        data = dict(items=items)
    else:
        games = []
        for g in schedule_games(air):
            v = g["venue"]
            try:
                g["forecast"] = hourly_at(v["lat"], v["lon"], crew.stamp(g["kickoff"]))
                games.append(g)
            except Exception as e:
                print("Game held", matchup(g), type(e).__name__, e, flush=True)
        assert len(games) >= 2, "Too few games with verified kickoff forecasts"
        body = build_sports(games, air, desk, s["name"])
        data = dict(games=games, logos=False)
    j = dict(kind=kind, title=s["name"], crew=crew_name, desk=desk[0], name=desk[1], voice=desk[2], lang=desk[3],
             portrait=desk[5], capturedAt=t.isoformat(), airAt=air.isoformat(), label=crew.p_label(air), **body, **data)
    validate(j)
    (out / "feature.json").write_text(json.dumps(j, indent=2))
    print(json.dumps(dict(kind=kind, presenter=desk[1], crew=crew_name, lines=j["lines"]), indent=1), flush=True)


def validate(j):
    assert j["kind"] in DESK_FOR and len(j["lines"]) >= 2 and len(j["lines"]) <= 6
    assert len(j["sentences"]) == len(j["rows"])
    assert {r for r in j["rows"] if r is not None} == set(range(len(j["lines"])))
    for s in j["sentences"] + [j["intro"]]:
        assert s.strip() and len(s) < 400 and all(c.isprintable() for c in s)
        assert not re.search(r"\b(logo|sponsor|official partner)\b", s, re.I)
    assert not re.search(r"snow\s+devil|rain\s+duchess|heat\s+tyrant|wind\s+lord|lady\s+sunshine", " ".join(j["sentences"]), re.I)


# ---------------- render ----------------

def render(root, out, models):
    import numpy as np, soundfile as sf, torch, cv2, io
    from PIL import Image, ImageDraw, ImageFont
    from ampixa_talkinghead import Avatar, renderers
    import cairosvg, studio_cast
    j = json.loads((root / "feature.json").read_text()); validate(j); out.mkdir(exist_ok=False)
    desks = crew.CREWS[j["crew"]]
    d = desks[DESK_FOR[j["kind"]]]
    assert d[0] == j["desk"] and d[5] == j["portrait"] and d[2] == j["voice"]
    raw = crew.approved_portrait(d[0], d[5]); assert crew.blob_sha(raw) == d[5], "Approved portrait hash mismatch"
    production = crew.stamp(j["airAt"])
    rate = 24000
    chatter = d[2].startswith("chatterbox:")
    if chatter:
        speak = crew.chatterbox_speaker(d[2].split(":", 1)[1], out)
    else:
        from kokoro_onnx import Kokoro
        tts = Kokoro(str(models / "kokoro-v1.0.onnx"), str(models / "voices-v1.0.bin"))
        def speak(texts, s):
            res = []
            for text in texts:
                pcm, r = tts.create(crew.pronunciation(text), voice=d[2], lang=d[3], speed=s); assert r == rate
                res.append(np.asarray(pcm, dtype=np.float32))
            return res
    voiced = speak([j["intro"]] + j["sentences"], crew.delivery_speed(d[0]))
    intro, bodies = voiced[0], voiced[1:]
    assert len(intro) > rate and np.max(np.abs(intro)) > .02
    pause = np.zeros(round(rate * crew.SENTENCE_PAUSE), dtype=np.float32)
    chunks, cues = [intro], [("intro", None, len(intro) / rate)]
    for row, body in zip(j["rows"], bodies):
        assert np.max(np.abs(body)) > .02
        chunks += [pause, body]; cues.append(("row", row, (len(body) + len(pause)) / rate))
    audio = np.concatenate(chunks); duration = len(audio) / rate
    assert 15 < duration < 180, duration
    on_camera = len(intro) / rate
    speech = out / "speech.wav"; sf.write(speech, audio[:round(rate * on_camera)], rate)
    assert torch.version.cuda is None and renderers.torch_device() == "cpu"
    torch.set_num_threads(max(2, min(4, os.cpu_count() or 2))); torch.set_num_interop_threads(1)
    portrait, rawvid = out / "portrait.png", out / "avatar.mp4"
    seasonal = studio_cast.festive(production)
    def animate(seasonal):
        return studio_cast.animate(d[0], production, "half", portrait, rawvid,
            lambda: Avatar(str(portrait), renderer="realtime", network_backend="onnx").speak(str(speech), str(rawvid), emotion="neutral", head_motion=.8, gestures="auto", seed=12), seasonal=seasonal)
    try: look = animate(seasonal)
    except Exception:
        if not seasonal: raise
        look = animate(False); look["seasonalFallback"] = True
    cap = cv2.VideoCapture(str(rawvid)); n = changes = 0; prev = None
    while True:
        ok, frame = cap.read()
        if not ok: break
        g = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (128, 128)).astype(np.float32)
        if prev is not None and np.mean(np.abs(g - prev)) > .05: changes += 1
        prev = g; n += 1
    cap.release(); assert n >= 30 and changes >= max(12, n // 8), "Actual presenter animation failed"
    mix, audio_mix = music_mix(audio, rate, production)
    sf.write(out / "mix.wav", mix, rate)
    plates(j, out, cues, duration)
    bg = out / "plates.mp4"
    crew.call(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", out / "plates.txt", "-vf", "fps=25,format=yuv420p", "-t", f"{duration:.3f}", "-c:v", "libx264", "-threads", "2", "-preset", "veryfast", bg])
    body = out / "body.mp4"
    show = min(on_camera, n / 25)
    filters = f"[1:v]fps=25,scale=750:674:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=750:674:(ow-iw)/2:(oh-ih)/2:color=0x081733,setsar=1[host];[0:v][host]overlay=34:182:repeatlast=0:eof_action=pass:enable='lt(t,{show:.6f})',format=yuv420p[v]"
    crew.call(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", bg, "-i", rawvid, "-i", out / "mix.wav", "-filter_complex_threads", "1", "-filter_complex", filters, "-map", "[v]", "-map", "2:a:0", "-t", f"{duration:.3f}", "-c:v", "libx264", "-threads", "2", "-preset", "veryfast", "-crf", "21", "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "128k", "-movflags", "+faststart", body])
    opening, _ = title_card(out, j["title"])
    final = out / "segment.mp4"
    crew.call(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", opening, "-i", body, "-filter_complex", "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]", "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-threads", "2", "-preset", "veryfast", "-crf", "21", "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "128k", "-movflags", "+faststart", final])
    crew.call(["ffmpeg", "-v", "error", "-xerror", "-i", final, "-f", "null", "-"])
    receipt = dict(kind=j["kind"], title=j["title"], desk=d[0], presenter=d[1], crew=j["crew"], airAt=j["airAt"],
                   capturedAt=j["capturedAt"], duration=round(duration + 3, 3), voiceEngine="chatterbox-turbo" if chatter else "kokoro-82m",
                   wardrobe=look, animatedFrames=n, changedFrames=changes, audioMix=audio_mix, lines=j["lines"],
                   logos=False, bytes=final.stat().st_size, sha256=crew.sha(final))
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2)); print(receipt, flush=True)


def music_mix(audio, rate, production):
    import numpy as np
    t = np.arange(len(audio)) / rate; duration = len(audio) / rate
    part = crew.station_daypart(production)
    theme = HERE / "music" / (part + ".opus")
    raw = sp.check_output(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(theme), "-ar", str(rate), "-ac", "1", "-f", "f32le", "-"], timeout=20)
    track = np.frombuffer(raw, dtype="<f4")
    bed = track[(np.arange(len(audio)) + 23 * rate) % len(track)].copy()
    bed *= np.minimum(1, t / .35) * np.minimum(1, (duration - t) / .35)
    voice = audio * .88
    active = voice[np.abs(voice) > .015]; voice_rms = float(np.sqrt(np.mean(active ** 2)))
    bed *= crew.narration_bed_target(voice_rms) / float(np.sqrt(np.mean(bed ** 2)))
    bed_rms = float(np.sqrt(np.mean(bed ** 2)))
    assert bed_rms <= voice_rms * .18
    return np.clip(voice + bed, -.98, .98), dict(arrangement="daypart-" + part, musicRelativeDb=round(20 * np.log10(bed_rms / voice_rms), 2))


def title_card(out, title):
    logo = out / "opening-logo.webp"; logo.write_bytes(crew.approved_logo_bytes())
    sound = out / "opening-theme.wav"; crew.hourly_theme(sound)
    v = out / "opening.mp4"
    safe_title = title.replace("'", "").replace(":", "")
    filt = ("[0:v]crop=1070:600:300:145,scale=976:-2,format=yuv420p,pad=1920:1080:(ow-iw)/2:98:color=0x081a2c,setsar=1,"
            f"drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text='{safe_title}':fontcolor=white:fontsize=111:x=(w-tw)/2:y=765,"
            "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:text='STEVENS WEATHER CENTER':fontcolor=0x87d9ff:fontsize=42:x=(w-tw)/2:y=912,format=yuv420p[v]")
    crew.call(["ffmpeg", "-nostdin", "-v", "error", "-y", "-loop", "1", "-framerate", "25", "-i", logo, "-i", sound, "-filter_complex_threads", "1", "-filter_complex", filt, "-map", "[v]", "-map", "1:a:0", "-t", "3", "-c:v", "libx264", "-threads", "2", "-preset", "veryfast", "-crf", "21", "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "128k", "-movflags", "+faststart", v])
    logo.unlink(); sound.unlink()
    return v, None


def points_of(j):
    if j["kind"] == "attractions":
        return [(short_name(x["name"]), x["lat"], x["lon"], x["kind"] == "world") for x in j["items"]]
    return [(g["venue"]["city"].split(",")[0], g["venue"]["lat"], g["venue"]["lon"], False) for g in j["games"]]


def plates(j, out, cues, duration, logo_bytes=None):
    """Same studio graphics language as the hourly desks: header, map, highlighted rows, footer."""
    import io, math, cairosvg
    from PIL import Image, ImageDraw, ImageFont
    def px(n): return round(1.5 * n)
    def box(c): return tuple(px(n) for n in c)
    def font(size, b=False): return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans" + ("-Bold" if b else "") + ".ttf", px(size))
    def fit(dr, xy, text, width, size, color="white", bold=False):
        while size > 12 and dr.textlength(text, font=font(size, bold)) > px(width): size -= 1
        dr.text(box(xy), text, font=font(size, bold), fill=color)
    def project(lon, lat, world):
        r = math.pi / 180
        if world:
            m = math.sqrt(3) / 2; theta = math.asin(m * math.sin(lat * r)); t2 = theta * theta; t6 = t2 * t2 * t2
            x = 1000 * lon * r * math.cos(theta) / (m * (1.340264 - 3 * .081106 * t2 + t6 * (7 * .000893 + 9 * .003796 * t2)))
            y = 1000 * (-theta * (1.340264 - .081106 * t2 + t6 * (.000893 + .003796 * t2)))
            return (x + 2780) / 5560, (y + 1390) / 2780
        p1, p2 = 29.5 * r, 45.5 * r; n = (math.sin(p1) + math.sin(p2)) / 2; c = math.cos(p1) ** 2 + 2 * n * math.sin(p1); rho0 = math.sqrt(c - 2 * n * math.sin(37.5 * r)) / n
        rho = math.sqrt(c - 2 * n * math.sin(lat * r)) / n; theta = n * (lon + 96) * r
        return (1000 * rho * math.sin(theta) + 399) / 784, (1000 * (rho * math.cos(theta) - rho0) + 277) / 514
    pts = points_of(j)
    maps = {}
    for world in (False, True):
        mw, mh = (470, 235) if world else (470, 308)
        f = HERE / "maps" / ("villain-world.svg" if world else "villain-us.svg")
        maps[world] = (Image.open(io.BytesIO(cairosvg.svg2png(url=str(f), output_width=px(mw), output_height=px(mh)))).convert("RGB"), mw, mh)
    with Image.open(io.BytesIO(logo_bytes or crew.approved_logo_bytes())) as original:
        logo = original.convert("RGBA").crop((300, 145, 1370, 745))
    logo.thumbnail(box((174, 96)), Image.Resampling.LANCZOS)
    stamp = crew.stamp(j["capturedAt"]).astimezone(CT).strftime("%b %d %I:%M %p %Z")
    def plate(active, path):
        im = Image.new("RGB", (1920, 1080), "#102b46"); dr = ImageDraw.Draw(im)
        dr.rectangle(box((0, 0, 1280, 105)), fill="#081a2c")
        im.paste(logo, (px(22), (px(105) - logo.height) // 2), logo)
        fit(dr, (220, 22), "STEVENS WEATHER CENTER", 1030, 34, bold=True)
        fit(dr, (221, 65), j["label"] + "  |  " + j["title"].upper(), 1029, 21, "#87d9ff")
        dr.rectangle(box((20, 118, 526, 625)), fill="#1c405f", outline="#58bceb", width=5)
        world = active is not None and pts[active][3]
        if active is None: world = all(p[3] for p in pts)
        mapimg, mw, mh = maps[world]
        mx, my = 38, 190; im.paste(mapimg, box((mx, my)))
        for k, (name, lat, lon, isworld) in enumerate(pts):
            if isworld != world: continue
            u, v = project(lon, lat, world)
            if 0 <= u <= 1 and 0 <= v <= 1:
                x, y = mx + u * mw, my + v * mh; r = 10 if k == active else 7
                dr.ellipse(box((x - r, y - r, x + r, y + r)), fill="#ffcf6c" if k == active else "#9fc7e0", outline="#071827", width=3)
                if k == active: fit(dr, (max(mx, min(x + 12, mx + mw - 150)), max(my, y - 22)), name, 150, 15, "white", True)
        fit(dr, (40, 545), ("WORLD" if world else "UNITED STATES") + "  |  FORECAST LOCATIONS, NOT RADAR", 465, 18, "#87d9ff")
        dr.rectangle(box((20, 575, 526, 625)), fill="#081a2c"); fit(dr, (35, 585), j["name"], 470, 29, bold=True)
        y = 135
        for k, line in enumerate(j["lines"]):
            dr.rounded_rectangle(box((540, y, 1255, y + 61)), radius=12, fill="#235c80" if k == active else "#122b43")
            fit(dr, (555, y + 17), line, 680, 22, "white", k == active); y += 68
        assert y <= 620
        dr.rectangle(box((0, 640, 1280, 720)), fill="#081a2c")
        fit(dr, (30, 650), "RECORDED " + stamp + " | OFFICIAL WEATHER SOURCES", 1200, 22, "#ffd397", True)
        fit(dr, (30, 686), j["source"], 1200, 18, "#d5ecff")
        im.save(path); return path
    entries = []
    for i, (_, row, seconds) in enumerate(cues):
        frame = plate(row, out / f"plate-{i:03}.png")
        entries += [f"file '{frame.resolve()}'", f"duration {seconds:.6f}"]
    entries.append(f"file '{frame.resolve()}'")
    (out / "plates.txt").write_text("\n".join(entries) + "\n")


# ---------------- tests ----------------

def test():
    s = switch()
    assert s["attractions"]["enabled"] is False and s["sports"]["enabled"] is False, "Both segments stay off until approved"
    air = crew.stamp("2026-12-27T21:00:00Z")
    seen = set()
    for h in range(13):
        us, world = attraction_pick(air + dt.timedelta(hours=h))
        assert len({x[0] for x in us}) == 3 and len({x[0] for x in world}) == 2
        seen |= {x[0] for x in us}
    assert len(seen) == 39, len(seen)   # no US repeat for 13 hours
    for code in ("clearsky_day", "partlycloudy_night", "lightrainshowersandthunder_day", "heavysnow", "fog"):
        symbol_words(code)
    p = dict(period="This Afternoon", temp=78, conditions="Sunny", day=True, wind="E 5 mph")
    a = [dict(kind="us", name="Walt Disney World", place="near Orlando, Florida", lat=28.38, lon=-81.56, zone="America/New_York", period=p, source="National Weather Service"),
         dict(kind="world", name="the Eiffel Tower", place="in Paris", lat=48.85, lon=2.29, zone="Europe/Paris", temp=41, symbol="cloudy", valid="2026-12-27T21:00:00Z", source="MET Norway via SWC (CC BY 4.0)")]
    b = build_attractions(a, air, crew.EVENING[4], "Destination Forecast")
    assert b["rows"] == [0, 0, 1, 1, None], b
    assert b["sentences"][3] == "Expect cloudy skies, with temperatures near 41 degrees.", b["sentences"]
    assert b["lines"][1] == "Eiffel Tower | 41 F | Cloudy skies"
    f = dict(temp=38, conditions="Mostly Clear", wind="S 10 mph", chance=10)
    open_g = dict(away="San Francisco 49ers", home="Kansas City Chiefs", kickoff="2026-12-27T21:25:00Z", venue=dict(zip(("stadium", "city", "lat", "lon", "roof"), NFL_VENUES["Kansas City Chiefs"])), forecast=f)
    dome_g = dict(away="New York Giants", home="Detroit Lions", kickoff="2026-12-29T01:15:00Z", venue=dict(zip(("stadium", "city", "lat", "lon", "roof"), NFL_VENUES["Detroit Lions"])), forecast=dict(f, chance=60))
    bowl = dict(away="Virginia Tech", home="Army", neutral=True, college=True, event="Military Bowl", kickoff="2026-12-28T19:00:00Z",
                venue=dict(stadium="Navy-Marine Corps Memorial Stadium", city="Annapolis, Maryland", lat=38.9845, lon=-76.5070, roof="open"), forecast=dict(f, chance=40))
    w = game_words(open_g, air)
    assert w[0] == "This afternoon, the San Francisco 49ers visit the Kansas City Chiefs at Arrowhead Stadium in Kansas City, kicking off at three twenty five in the afternoon, Central time.", w
    assert w[1] == "At kickoff, the skies should be mostly clear and about 38 degrees, with south winds at 10 miles per hour.", w
    d = game_words(dome_g, air)
    assert d[0].startswith("Tomorrow evening, the New York Giants visit the Detroit Lions") and "fixed roof" in d[1] and len(d) == 2, d
    m = game_words(bowl, air)
    assert m[0].startswith("Tomorrow afternoon, in the Military Bowl, Virginia Tech and Army meet") and len(m) == 3, m
    assert game_line(dome_g) == "New York Giants at Detroit Lions | 7:15 PM CT | Indoors | outside 38 F", game_line(dome_g)
    sp_ = build_sports([open_g, dome_g, bowl], air, crew.EVENING[1], "Game Day Forecast")
    j = dict(kind="sports", title="Game Day Forecast", **sp_)
    validate(j)
    # Schedule window, outdoor games preferred, sorted by kickoff.
    games = schedule_games(air)
    assert games and all(crew.stamp(g["kickoff"]) >= air - dt.timedelta(minutes=10) for g in games)
    print("Verified rotation, wording, roof handling, schedule window and switches.", [matchup(g) for g in games])


def main():
    cmd = sys.argv[1]
    if cmd == "test": return test()
    if cmd == "capture":
        air = crew.stamp(sys.argv[4]) if len(sys.argv) > 4 else crew.now().replace(minute=0, second=0, microsecond=0) + dt.timedelta(hours=1)
        return capture(sys.argv[2], pl.Path(sys.argv[3]), air)
    if cmd == "render": return render(pl.Path(sys.argv[2]), pl.Path(sys.argv[3]), pl.Path(sys.argv[4]))
    raise SystemExit("unknown command")


if __name__ == "__main__":
    main()
