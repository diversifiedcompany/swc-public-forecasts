"""Coordinate the CPU fallback and original-series batch with the GPU pin.

The first approved day must be the same full Central day as the hourly
and GPU rollout. None preserves the verified original portraits while
controller 696188d is mandatory. Preview tests call wardrobe directly.
"""
import json
from pathlib import Path
from hashlib import sha256
import wardrobe

FIRST_SHARED_DAY = None

def portrait(raw,host,stamp,studio=True):
    if FIRST_SHARED_DAY and wardrobe.day(stamp) >= FIRST_SHARED_DAY:
        return wardrobe.portrait(raw,host,stamp,studio)
    digest=sha256(raw).hexdigest()
    return raw,dict(host=host,date=wardrobe.day(stamp).isoformat(),
                    outfit=host+"-v1-original",asset=host+(".studio" if studio else ""),
                    sourceSha256=digest,portraitSha256=digest,
                    selectorSha256=sha256(Path(wardrobe.__file__).read_bytes()).hexdigest(),
                    release="original")

def prepare(stamp):
    if FIRST_SHARED_DAY and wardrobe.day(stamp) >= FIRST_SHARED_DAY:
        return wardrobe.prepare(stamp)
    records=[]
    for host in ("ava-hart","elena-frost"):
        image,record=portrait(Path(host+".jpeg").read_bytes(),host,stamp)
        Path(host+"-selected.png").write_bytes(image)
        records.append(record)
    Path("wardrobe.json").write_text(json.dumps(records,sort_keys=True))
    return records
