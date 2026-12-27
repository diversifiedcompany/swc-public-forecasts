"""One Central production date, one outfit per host across SWC renderers."""
from datetime import datetime,date
from zoneinfo import ZoneInfo
from pathlib import Path
from hashlib import sha256
import io,json

CT=ZoneInfo("America/Chicago")
FIRST=date(2026,12,18)
GROUPS={"a":("ava-hart","elena-frost","lila-stone"),
        "b":("grant-mercer","noah-skye","tyler-gale","marina-cross")}
PINS={
 "a0":"8ca7c49e512f9834df4bc55692a0cda4236ae2afe0ce5179216f6258ac501c68",
 "a1":"d8540e61d8b56d7d2fa0c9f58f0a9485e8b8bee08a58a289d2a2f4554d4d8fd9",
 "b0":"8284347962464bf33b04b7665eee9f4e5d1ca71ecc07d178ac742f818aa5df84",
 "b1":"c2617c613c33ca25f5188ff1992ab4756df4d18aafa9eb984b1e49574afe7652"}
def day(value):
    if isinstance(value,datetime):
        if value.tzinfo is None:raise ValueError("missing production timezone")
        return value.astimezone(CT).date()
    if isinstance(value,date):return value
    if len(value)>=8 and value[:8].isdigit():return datetime.strptime(value[:8],"%Y%m%d").date()
    return day(datetime.fromisoformat(value.replace("Z","+00:00")))

PINS.update({k: v for k,v in {'holiday-a0': '5b85e88fc79bb44cf458fafc8089345942f7816bef0b637d7971697f3cfae9fd', 'holiday-a1': 'c2c76e90840a6e883ad0a8134ded55daefe4635b6203ed6686377cfb3c6d6139', 'holiday-b0': 'a1c8723f18a9288b203c2c72831f78a18f3d41839114e063ea8108b6d6d04322', 'holiday-b1': '9630c9d31ab6f88a2d509c02e197e0936df285cbf5a7f0fcb7ccab86220a6921'}.items()})
def festive(when):
    return date(2026,12,19)<=day(when)<date(2027,1,1)

# Evening and Overnight crews (owner, Dec 27 2026): one full-length studio photo
# per outfit, pinned by SHA-256 in crew/manifest.json; outfit changes daily.
# These presenters have no holiday wardrobe.
def _solo():
    m=Path(__file__).with_name("crew")/"manifest.json"
    return json.loads(m.read_text()) if m.is_file() else {}
SOLO=_solo()
def solo_shot(host,when,framing):
    from PIL import Image
    d=day(when);files=SOLO[host];slot=(d-FIRST).days%len(files);name,pin=files[slot]
    raw=(Path(__file__).with_name("crew")/name).read_bytes()
    digest=sha256(raw).hexdigest()
    if digest!=pin:raise ValueError("SWC studio source mismatch")
    with Image.open(io.BytesIO(raw)) as source:
        top={"full":1,"half":.51,"close":.28}[framing]
        picture=source.crop((0,0,source.width-source.width%2,2*round(source.height*top/2))).convert("RGB")
    out=io.BytesIO();picture.save(out,format="PNG");data=out.getvalue()
    return data,dict(host=host,date=d.isoformat(),outfit=host+"-studio-"+str(slot+1),framing=framing,asset=name,
        sourceSha256=digest,portraitSha256=sha256(data).hexdigest(),selectorSha256=sha256(Path(__file__).read_bytes()).hexdigest())

def shot(host,when,framing,seasonal=True):
    from PIL import Image
    if host in SOLO:return solo_shot(host,when,framing)
    d=day(when)
    group=next(k for k,v in GROUPS.items() if host in v)
    slot=(d-FIRST).days%2
    key=("holiday-" if seasonal and festive(d) else "")+group+str(slot)
    raw=Path(__file__).with_name(key+".jpg").read_bytes()
    digest=sha256(raw).hexdigest()
    if digest!=PINS[key]:raise ValueError("SWC studio source mismatch")
    with Image.open(io.BytesIO(raw)) as source:
        index=GROUPS[group].index(host)
        width=source.width//len(GROUPS[group])
        top={"full":1,"half":.51,"close":.28}[framing]
        left=index*width
        picture=source.crop((left,0,left+width,2*round(source.height*top/2))).convert("RGB")
    out=io.BytesIO()
    picture.save(out,format="PNG")
    data=out.getvalue()
    return data,dict(host=host,date=d.isoformat(),outfit=host+("-holiday-" if key.startswith("holiday-") else "-studio-")+str(slot+1),
        framing=framing,asset=key,sourceSha256=digest,portraitSha256=sha256(data).hexdigest(),
        selectorSha256=sha256(Path(__file__).read_bytes()).hexdigest())

def animate(host,when,framing,portrait,video,render,seasonal=True):
    """Use the neural renderer's original-aspect paste-back and check the face region."""
    import cv2,numpy as np
    from PIL import Image
    for crop in (framing,"close"):
        try:
            if crop in ('wall','desk'):
                import studio_scene
                data,record=studio_scene.shot(host,when,crop,seasonal=seasonal)
            else:data,record=shot(host,when,crop,seasonal=seasonal)
            portrait.write_bytes(data)
            with Image.open(io.BytesIO(data)) as source:w,h=source.size
            video.unlink(missing_ok=True)
            render()
            cap=cv2.VideoCapture(str(video))
            try:
                n=changes=0
                prev=None
                while True:
                    ok,b=cap.read()
                    if not ok:break
                    height,width=b.shape[:2]
                    if abs(width/height-w/h)>.03:raise ValueError("camera framing")
                    upper=b[:int(height*{"wall":.20,"desk":.40,"full":.21,"half":.41,"close":.74}[crop]),width//4:width*3//4]
                    face=cv2.resize(cv2.cvtColor(upper,cv2.COLOR_BGR2GRAY),(96,96)).astype(np.float32)
                    if prev is not None and np.mean(np.abs(face-prev))>.15:changes+=1
                    n+=1;prev=face
            finally:cap.release()
            if n<30 or changes<max(12,n//8):raise ValueError("no presenter motion")
            record["faceMotionPairs"]=changes
            print("SWC presenter",json.dumps(record,sort_keys=True),flush=True)
            return record
        except Exception as exc:
            if crop=="close":raise
            print("SWC switching to matching close-up",host,type(exc).__name__,flush=True)
