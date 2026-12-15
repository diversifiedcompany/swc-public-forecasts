import datetime as dt
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("crew", Path(__file__).with_name("crew-hourly.py"))
crew = importlib.util.module_from_spec(spec)
spec.loader.exec_module(crew)

class Editorial(unittest.TestCase):
    def test_snow_brand_matches_actual_benign_period(self):
        air=dt.datetime(2026,12,15,15,tzinfo=dt.timezone.utc)
        city=dict(city="Chicago",comedyClear=True)
        ordinary=dict(period="Today",conditions="Sunny",detail="Sunny",temp=31,day=True,wind="N 5 mph")
        snow=dict(ordinary,period="Tonight",conditions="Chance Snow Flurries",detail="A chance of snow flurries",day=False)
        result=crew.editorial_drama(0,air,city,[ordinary,snow])
        self.assertTrue(result["eotw"])
        self.assertIn("End of the World",result["text"])
        self.assertIn("not an official weather warning",result["text"])
        self.assertIn("tonight",result["anchor"].lower())
        self.assertFalse(crew.drama(city,[ordinary],air,0)["eotw"])
        self.assertIsNone(crew.drama(dict(city,comedyClear=False),[snow],air,0))
        self.assertIsNone(crew.drama(city,[dict(snow,conditions="Heavy Snow")],air,0))
        self.assertIsNone(crew.drama(city,[snow],air,5))

if __name__ == "__main__":
    unittest.main()
