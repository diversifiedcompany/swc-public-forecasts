"""Viewer-side check of the live streams, as a player sees them (29 Dec 2026). Read-only: only fetches public playlists and
segments. Records, for each new segment, when it first appeared, its length, and how long it took to download."""
import json, re, subprocess as sp, sys, time, urllib.request
from urllib.parse import urljoin

def get(url, t=15):
    a = time.time()
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'SWC viewer check'}), timeout=t) as r:
        b = r.read()
    return b, time.time() - a

def media_playlist(url):
    b, _ = get(url); s = b.decode('utf-8', 'replace')
    if '#EXT-X-STREAM-INF' in s:
        best = None
        for m in re.finditer(r'#EXT-X-STREAM-INF:([^\n]*)\n([^\n]+)', s):
            bw = int(re.search(r'BANDWIDTH=(\d+)', m[1])[1]) if 'BANDWIDTH' in m[1] else 0
            if best is None or bw > best[0]: best = (bw, urljoin(url, m[2].strip()), m[1])
        return best[1], best[2]
    return url, ''

def watch(name, url, seconds, out, every=1.0):
    url, variant = media_playlist(url)
    seen = {}; polls = []; segs = []; start = time.time(); errors = []
    while time.time() - start < seconds:
        t0 = time.time()
        try:
            b, dt = get(url); s = b.decode('utf-8', 'replace')
            seq = int(re.search(r'#EXT-X-MEDIA-SEQUENCE:(\d+)', s)[1]) if 'MEDIA-SEQUENCE' in s else None
            items = re.findall(r'#EXTINF:([\d.]+)[^\n]*\n(?:#[^\n]*\n)*([^#\n][^\n]*)', s)
            polls.append([round(t0, 2), round(dt, 3), seq, len(items), s.count('DISCONTINUITY')])
            for i, (d, u) in enumerate(items):
                key = (seq + i) if seq is not None else u
                if key in seen: continue
                seen[key] = t0
                if len(seen) <= len(items) and len(polls) == 1: continue  # segments already listed at start
                full = urljoin(url, u.strip())
                try:
                    body, ddt = get(full, 20); size = len(body)
                except Exception as e:
                    body, ddt, size = b'', None, None; errors.append([round(time.time(), 1), 'segment', type(e).__name__])
                row = dict(k=key, seen=round(t0, 2), d=float(d), size=size, dl=None if ddt is None else round(ddt, 3))
                if body and len(segs) % 3 == 0:
                    try:
                        p = sp.run(['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0', '-show_entries',
                                    'stream=nb_read_frames,r_frame_rate,width,height:format=duration', '-of', 'json', '-'],
                                   input=body, capture_output=True, timeout=30)
                        row['probe'] = json.loads(p.stdout or b'{}')
                    except Exception as e:
                        row['probe'] = {'error': type(e).__name__}
                segs.append(row)
        except Exception as e:
            errors.append([round(t0, 1), 'playlist', type(e).__name__])
        if len(polls) % 60 == 0:
            json.dump(dict(name=name, variant=variant, polls=polls, segs=segs, errors=errors), open(out, 'w'))
        time.sleep(max(0, every - (time.time() - t0)))
    json.dump(dict(name=name, variant=variant, polls=polls, segs=segs, errors=errors), open(out, 'w'))

if __name__ == '__main__':
    watch(sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4])
