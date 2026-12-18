"""Build caption boundaries from the same 24 kHz samples sent to the presenters."""
from functools import lru_cache

def pages(line):
    words = line.split()
    @lru_cache(None)
    def split(start):
        if start == len(words):
            return 0, []
        choices = []
        for end in range(start+1,len(words)+1):
            part = words[start:end]
            phrase = ' '.join(part)
            if len(phrase)>104 and len(part)>1:
                break
            rows = [phrase]
            if len(phrase)>52 and len(part)>1:
                pairs = [(' '.join(part[:i]),' '.join(part[i:])) for i in range(1,len(part))]
                rows = list(min(pairs,key=lambda pair:max(map(len,pair))))
                if max(map(len,rows))>52:
                    continue
            rest,tail=split(end)
            # Prefer clause boundaries. Avoid a tiny last page after a full one.
            penalty = 0 if end==len(words) or phrase.rstrip('”"’').endswith(('.','?','!',',',':',';')) else 650
            cost=2600 + (80-len(phrase))**2 + penalty + rest
            choices.append((cost,[rows]+tail))
        return min(choices,key=lambda x:x[0])
    return split(0)[1]

def voice_turn(line, synth):
    import numpy as np
    parts, cues = [], []
    samples=0
    for rows in pages(line):
        w,sr=synth(' '.join(rows))
        if sr!=24000 or w.ndim!=1 or not np.isfinite(w).all() or np.max(np.abs(w))<=.02:
            raise ValueError('Invalid caption audio')
        active=np.flatnonzero(abs(w)>.005)
        clip=w[max(0,active[0]-1440):active[-1]+3000]
        cues.append([samples, rows])
        parts.append(clip)
        samples+=len(clip)
    wave=np.concatenate(parts)
    if not .25<len(wave)/24000<25:
        raise ValueError('Invalid turn duration')
    return np.pad(wave,(0,(-len(wave))%960+3840)), cues

def current(cues, source_frame):
    # One 25 fps source frame is 960 samples. The renderer already reverses
    # the programme tempo change and removes the exact 85-frame introduction.
    return next(rows for start,rows in reversed(cues) if start<=source_frame*960)
