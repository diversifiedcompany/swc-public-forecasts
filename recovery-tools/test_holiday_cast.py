import unittest
from datetime import date
import studio_cast as cast
import studio_scene as scene
class HolidayCastTests(unittest.TestCase):
 def test_all_seven(self):
  for hosts in cast.GROUPS.values():
   for host in hosts:
    a=cast.shot(host,date(2026,12,19),'full')[1]
    b=cast.shot(host,date(2026,12,20),'full')[1]
    self.assertNotEqual(a['asset'],b['asset'])
    self.assertTrue(a['asset'].startswith('holiday-'))
    self.assertFalse(cast.shot(host,date(2027,1,1),'full')[1]['asset'].startswith('holiday-'))
    self.assertFalse(cast.shot(host,date(2026,12,19),'full',seasonal=False)[1]['asset'].startswith('holiday-'))
 def test_cameras(self):
  for host in scene.HOSTS:
   for kind in ('desk','wall'):
    for d in (date(2026,12,19),date(2026,12,20)):
     self.assertTrue(scene.shot(host,d,kind)[1]['studioSource'].startswith('holiday-'))
    self.assertFalse(scene.shot(host,date(2027,1,1),kind)[1]['studioSource'].startswith('holiday-'))
 def test_holiday_board_preserves_active_highlight(self):
  from PIL import Image
  from io import BytesIO
  m=BytesIO();Image.new('RGB',(1000,656),'#345678').save(m,format='PNG')
  items=[('Today',32,'Snow'),('Tonight',24,'Cloudy'),('Tomorrow',34,'Clear'),('Monday',36,'Rain')]
  image=Image.new('RGB',(1920,1080),'#081a2c')
  for kind in ('desk','wall'):
   normal=scene.board(image,kind,'Ava Hart','Chicago',items,m.getvalue(),(.5,.5),active=2,festive=False)
   holiday=scene.board(image,kind,'Ava Hart','Chicago',items,m.getvalue(),(.5,.5),active=2,festive=True)
   x=800 if kind=='desk' else 1372
   self.assertEqual(holiday.getpixel((x+8,353+2*143+30)),(35,92,128))
   self.assertEqual(normal.getpixel((x+8,353+2*143+30)),holiday.getpixel((x+8,353+2*143+30)))
   self.assertEqual(holiday.getpixel((10,162)),(173,38,57))
   self.assertEqual(holiday.getpixel((700,162)),(33,138,87))
   self.assertEqual(holiday.getpixel((100,1030)),image.getpixel((100,1030)))
if __name__=='__main__':unittest.main()
