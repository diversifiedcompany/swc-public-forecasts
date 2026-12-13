"""Run off-air with a directory of the seven approved site portraits."""
import sys,io,json
from pathlib import Path
from datetime import datetime,timedelta
import numpy as np
from PIL import Image
import wardrobe as w
def exercise(directory):
    start=w.START
    assert w.day(datetime.fromisoformat('2026-12-14T05:59:59+00:00'))==start-timedelta(days=1)
    assert w.day(datetime.fromisoformat('2026-12-14T06:00:00+00:00'))==start
    rows=[]
    for k,h in enumerate(w.PALETTES):
        raw=(directory/(h+'.jpg')).read_bytes()
        source=np.asarray(Image.open(io.BytesIO(raw)))
        assert w.portrait(raw,h,'20261213')[0]==raw
        assert w.portrait(b'not pinned',h,start)[0]==b'not pinned'
        prior=source
        for delta in range(6):
            d=start+timedelta(days=delta)
            out,r=w.portrait(raw,h,d)
            assert (out,r)==w.portrait(raw,h,d.strftime('%Y%m%d'))
            assert not r.get('fallback')
            frame=np.asarray(Image.open(io.BytesIO(out)))
            assert np.array_equal(frame[:190],source[:190])
            assert np.array_equal(frame[190:225,175:258],source[190:225,175:258])
            assert np.count_nonzero(np.max(np.abs(frame.astype(int)-prior),axis=2)>14)>1200,(h,d)
            prior=frame
            if h in ('ava-hart','elena-frost'):
                alt=(Path(__file__).parent/(h+'.jpeg')).read_bytes()
                studio,s=w.portrait(alt,h,d,True)
                assert s['outfit']==r['outfit'] and not s.get('fallback')
            rows.append(r)
    return rows
if __name__=='__main__':
    print(json.dumps(exercise(Path(sys.argv[1]))))
