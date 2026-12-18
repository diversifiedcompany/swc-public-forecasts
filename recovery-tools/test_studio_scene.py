from datetime import datetime,timedelta,timezone
import unittest
import studio_scene as s
from PIL import Image
import io
class SceneTests(unittest.TestCase):
 def test_rotation(self):
  t=datetime(2026,12,18,6,tzinfo=timezone.utc)
  for h in range(48):
   dt=t+timedelta(hours=h)
   self.assertEqual({s.camera(a,dt) for a in s.HOSTS},{'desk','wall'})
   self.assertIsNone(s.camera('tyler-gale',dt))
  for name in s.HOSTS:
   for i in [0,1]:
    dt=t+timedelta(days=i)
    base=s.studio_cast.shot(name,dt,'full')[1]
    for k in ['desk','wall']:
     b,r=s.shot(name,dt,k)
     self.assertEqual(base['outfit'],r['outfit'])
     self.assertEqual(Image.open(io.BytesIO(b)).size,(620,620))
     self.assertEqual(s.sha256(b).hexdigest(),r['portraitSha256'])
     self.assertEqual(r['framing'],k)
 def test_cut(self):
  intro=('intro',0,2.4)
  parts=[intro,('forecast',0,2.5),('forecast',1,5.2),('drama',0,1)]
  self.assertAlmostEqual(s.take(parts),10.1)
  self.assertAlmostEqual(s.take(parts,7),4.9)
  self.assertEqual(s.take([intro,('drama',0,1)]),2.4)
  for k in s.SETS:
   self.assertIn('repeatlast=0',s.layout(k,6))
 def test_each_spoken_row_and_neutral_intro(self):
  rows=[('Saturday',40,'Partly Sunny'),('Saturday Night',27,'Partly Cloudy'),('Sunday',48,'Sunny'),('Sunday Night',32,'Clear')]
  buf=io.BytesIO()
  Image.new('RGB',(1000,656),'#334455').save(buf,format='PNG')
  for kind,left in [('desk',800),('wall',1372)]:
   for active in [None,0,1,2,3]:
    im=s.board(Image.new('RGB',(1920,1080)),kind,'Ava Hart','Boston',rows,buf.getvalue(),(.5,.5),active=active)
    observed=[i for i in range(4) if im.getpixel((left+10,353+i*143+72))==(35,92,128)]
    self.assertEqual(observed,[] if active is None else [active])
 def test_misleading_map_prevented(self):
  with self.assertRaises(AssertionError):
   s.board(Image.new('RGB',(1920,1080)),'wall','Ava','Outside projection',[('Today',32,'Clear')],b'',(-1,0))
if __name__=='__main__':unittest.main()
