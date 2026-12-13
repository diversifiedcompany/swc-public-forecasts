"""SWC broadcast wardrobe v1. Calendar is the assigned Central production day.
Keep the original artwork and all prior video immutable. Render jacket colors
only in the measured fabric regions of the approved, digest-pinned crops.
"""
from datetime import date, datetime
from zoneinfo import ZoneInfo
from hashlib import sha256
from pathlib import Path
import json, io
CT = ZoneInfo("America/Chicago")
START = date(2026,12,14)
# Template color is the target fabric midtone. Keep the original lighting.
PALETTES = {
    "ava-hart": ("864052","195f65","584773","35445e"),
    "grant-mercer": ("24466c","51413b","314e4b","433555"),
    "elena-frost": ("28566c","5d416b","205949","343c62"),
    "noah-skye": ("3d364c","344e6d","55443b","2d4547"),
    "lila-stone": ("246454","803c56","305671","644079"),
    "tyler-gale": ("495459","3a4e69","4f3d47","224a48"),
    "marina-cross": ("614472","8b4249","303e6d","555841"),
}
# Pixel coordinates on the two independently checked portrait crops.
SHAPES = {
"ava-hart":[[(150,347),(185,286),(192,347)],[(271,347),(289,240),(327,264),(396,270),(429,280),(437,305),(437,347)]],
"elena-frost":[[(20,347),(37,281),(94,268),(161,292),(182,250),(200,347)],[(276,347),(285,226),(321,259),(417,272),(437,301),(437,347)]],
"grant-mercer":[[(0,347),(7,270),(64,250),(88,248),(163,210),(185,347)],[(261,347),(287,203),(315,227),(370,251),(436,273),(436,347)]],
"noah-skye":[[(0,347),(16,272),(94,249),(166,215),(184,347)],[(278,347),(291,211),(307,225),(436,263),(436,347)]],
"lila-stone":[[(24,347),(37,293),(129,270),(183,237),(173,347)],[(242,347),(289,231),(340,264),(436,290),(436,347)]],
"tyler-gale":[[(0,347),(6,309),(150,245),(168,229),(201,347)],[(288,347),(294,226),(314,240),(437,277),(437,347)]],
"marina-cross":[[(27,347),(49,270),(66,271),(79,347)],[(184,347),(194,257),(224,347)],[(285,347),(297,236),(331,257),(418,273),(437,320),(437,347)]],
"ava-hart.studio":[[(125,323),(161,266),(168,323)],[(245,323),(262,218),(298,248),(362,254),(383,262),(383,323)]],
"elena-frost.studio":[[(8,323),(21,265),(75,251),(142,283),(162,229),(175,323)],[(250,323),(258,216),(292,244),(383,253),(383,323)]],
}
PINS = {
    "ava-hart": "23f7faa38e92efc1a377fea4644445fd40fcf58cf7c8c50f6eaa4a13058ea786",
    "ava-hart.studio": "729903dcdeb3c1de8c577ee167629f2ba44fa0947c35366122a5896756596402",
    "elena-frost": "c007bd380c7d50af756a1762eef44708491f5b4b8fe0897d313c050ee7af167e",
    "elena-frost.studio": "e03f079d7b1d053ea76f5f70c698d483837e0824f3b31d1d8fee336273bc8784",
    "grant-mercer": "5cc384325aaa6ba76d5d91b1242a26332586c8ac7fc641edd1cb7e7c6a8fb39e",
    "lila-stone": "a40db2535c1507d394f866681e99a32ddcf7aafa9d9eb7633092735d650fffd4",
    "marina-cross": "00fcf217bfa3e53a500d6191e3b092bfe9768596d6c360e874428c7490daf9c2",
    "noah-skye": "87ba36586c3efe6df2320fe1a1ea92e12de157d3422916bc9eb20adb60fc3da1",
    "tyler-gale": "2bec41b43cb2d442ab7a754e751299bf79b5d5b5a2d7f2e50c570cfd04e83e27"
}
def day(stamp):
    if isinstance(stamp,datetime):
        if stamp.tzinfo is None: raise ValueError("timezone required")
        return stamp.astimezone(CT).date()
    if isinstance(stamp,date): return stamp
    return datetime.strptime(stamp[:8],"%Y%m%d").date()

def select(host, stamp):
    d=day(stamp)
    elapsed=(d-START).days
    slot=0 if elapsed<0 else (elapsed*(1+list(PALETTES).index(host)%4))%5+1
    color=(PALETTES[host]+("original",))[slot-1] if slot else "original"
    return dict(date=d.isoformat(),host=host,outfit=host+"-v1-"+color)

def dress(image,host,record,crop):
    from PIL import Image,ImageDraw,ImageFilter
    import numpy as np
    color=record["outfit"].split("-")[-1]
    if color=="original":return image
    mask=Image.new("L",image.size)
    for polygon in SHAPES[crop]: ImageDraw.Draw(mask).polygon(polygon,fill=255)
    # A soft fabric edge plus chroma exclusion keeps skin, hair and collars intact.
    rgb=np.asarray(image.convert("RGB"),dtype=np.float32)
    r,g,b=rgb.transpose(2,0,1)
    lum=(r*0.30+g*0.59+b*0.11)
    if host=="elena-frost":
        chroma=np.clip((r-g-3)/12,0,1)*np.clip((b-g+1)/9,0,1)
    else:
        chroma=np.clip((b-r+3)/8,0,1)
    alpha=(np.asarray(mask.filter(ImageFilter.GaussianBlur(1.15)))/255*chroma*
           np.clip((177-lum)/42,0,1)*np.clip((lum-5)/10,0,1))[:,:,None]
    middle={"ava-hart":34,"grant-mercer":58,"elena-frost":39,"noah-skye":81,
            "lila-stone":55,"tyler-gale":44,"marina-cross":67}[host]
    fabric=lum[:,:,None]*np.array(list(bytes.fromhex(color)))/middle
    return Image.fromarray(np.uint8(np.clip(rgb+(fabric-rgb)*alpha,0,255)))

def portrait(raw,host,stamp,studio=False):
    crop=host+(".studio" if studio else "")
    digest=sha256(raw).hexdigest()
    record=dict(select(host,stamp),sourceSha256=digest,asset=crop,selectorSha256=sha256(Path(__file__).read_bytes()).hexdigest())
    if digest!=PINS.get(crop) or day(stamp)<START:
        record.update(outfit=host+"-v1-original",portraitSha256=digest,fallback=digest!=PINS.get(crop))
        return raw,record
    try:
        from PIL import Image
        if record["outfit"].endswith("-original"): result=raw
        else:
            out=io.BytesIO()
            dress(Image.open(io.BytesIO(raw)),host,record,crop).save(out,format="PNG")
            result=out.getvalue()
    except (ImportError,ValueError,OSError,KeyError):
        result=raw
        record.update(outfit=host+"-v1-original",fallback=True)
    return result,dict(record,portraitSha256=sha256(result).hexdigest())

def prepare(stamp):
    records=[]
    for host in ("ava-hart","elena-frost"):
        raw=Path(host+".jpeg").read_bytes()
        img,rec=portrait(raw,host,stamp,True)
        Path(host+"-selected.png").write_bytes(img)
        records.append(rec)
    Path("wardrobe.json").write_text(json.dumps(records,sort_keys=True))
    return records
