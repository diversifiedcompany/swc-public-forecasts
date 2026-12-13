"""No network, audio generation, release or writes to the media inventory."""
import json
from datetime import date
from unittest import TestCase,main
import render as r
class Daily(TestCase):
 def test_inventory(self):
  day=date(2031,5,5)
  ix=json.loads((r.ROOT/'series-output/playout.json').read_text())
  batch=[dict(e,id='20310505'+e['id'][8:],title='Off-air test '+e['key'],
              urls=['https://www.weather.gov/']) for e in r.DATA]
  r.preflight(batch,ix,day)
  for bad in (batch[:-1],batch[:-1]+batch[:1],[dict(e,title='same') for e in batch]):
   with self.assertRaises(RuntimeError): r.preflight(bad,ix,day)
  with self.assertRaises(RuntimeError):r.preflight(batch,ix,date(2031,5,6))
  ix['batches'].append({'episodes':[dict(batch[0],series=batch[0]['key'])]})
  with self.assertRaises(RuntimeError):r.preflight(batch,ix,day)
 def test_dates(self):
  from unittest.mock import patch
  gate=patch.object(r.release_wardrobe,"FIRST_SHARED_DAY",date(2026,12,14))
  gate.start()
  self.addCleanup(gate.stop)
  self.addCleanup(r.portrait.cache_clear)
  for e in r.DATA:
   for seg in e['segments']:
    a=r.frame(dict(e,id='20310505'+e['id'][8:]),seg,0)
    b=r.frame(dict(e,id='20310506'+e['id'][8:]),seg,0)
    crop=(43,151,358,532)
    self.assertNotEqual(a.crop(crop).tobytes(),b.crop(crop).tobytes())
if __name__=='__main__': main()
