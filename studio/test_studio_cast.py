from studio_cast import *
from PIL import Image
import unittest
class StudioTests(unittest.TestCase):
    def test_same_outfit_each_day(self):
        for hosts in GROUPS.values():
            for host in hosts:
                values=[]
                for i,v in enumerate(("20261218-07","2026-12-19T05:59:59Z","2026-12-19T06:00:00Z","20261219-22")):
                    for framing in ("full","half","close"):
                        data,r=shot(host,v,framing)
                        self.assertEqual(r["date"],"2026-12-"+str(18+i//2))
                        values.append(r["outfit"])
                        with Image.open(io.BytesIO(data)) as pic:
                            self.assertFalse(pic.width%2 or pic.height%2)
                            self.assertEqual(pic.height>1000,framing=="full")
                self.assertEqual(len(set(values[:6])),1)
                self.assertEqual(len(set(values[6:])),1)
                self.assertNotEqual(values[0],values[6])
    def test_distinct_standing_pose_references(self):
        for slot in (0,1):
            poses=set()
            hashes=set()
            for host in POSE_HOSTS:
                date="202612"+str(18+slot)+"-12"
                full, f=shot(host,date,"full")
                half, h=shot(host,date,"half")
                close, c=shot(host,date,"close")
                self.assertEqual(f["poseSha256"],POSE_PIN)
                self.assertEqual(f["poseVariant"],slot+1)
                self.assertEqual(f["outfit"],h["outfit"])
                self.assertEqual(f["outfit"],c["outfit"])
                self.assertEqual(f["pose"],h["pose"])
                self.assertNotIn("pose",c)
                self.assertNotEqual(f["portraitSha256"],h["portraitSha256"])
                self.assertIn("not evidence",f["poseType"])
                poses.add(f["pose"])
                hashes.add(f["portraitSha256"])
            self.assertEqual(len(poses),7)
            self.assertEqual(len(hashes),7)
    def test_local_midnight(self):
        self.assertEqual(day("2027-07-01T04:59:00Z"),date(2027,6,30))
        self.assertRaises(ValueError,day,datetime(2026,12,18))
if __name__=="__main__":unittest.main()
