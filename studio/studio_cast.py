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

# Distinct relaxed standing poses for the same 14 daily outfits.
# Explicit cell boundaries avoid clipping an outstretched hand in a neighboring cell.
POSE_PIN="996a3ba9d0978c362aa4b7dd89d40f1bd6b1bb13bf75b495261825cf040a4861"
POSE_HOSTS=GROUPS["a"]+GROUPS["b"]
POSE_EDGES=((0,250,426,649,868,1105,1320,1536),
            (0,216,440,651,872,1102,1320,1536))
POSE_NAMES=("map-open-palm","relaxed-side-stance","weight-shift","open-hands",
            "angled-map-gesture","alert-gesture","step-and-open-palm")
def standing_pose(host,slot,framing):
    from PIL import Image,ImageOps
    raw=Path(__file__).with_name("standing-poses.jpg").read_bytes()
    if sha256(raw).hexdigest()!=POSE_PIN:raise ValueError("standing pose identity")
    index=POSE_HOSTS.index(host)
    edges=POSE_EDGES[slot]
    with Image.open(io.BytesIO(raw)) as sheet:
        if sheet.size!=(1536,1024):raise ValueError("standing pose dimensions")
        pic=sheet.crop((edges[index],512*slot,edges[index+1],512*(slot+1))).convert("RGB")
        # Keep feet and hand gestures in the full shot; use the same outfit for medium and close.
        if framing=="half":pic=pic.crop((0,0,pic.width,282))
        h=1254 if framing=="full" else 690
        w=2*round(pic.width*h/pic.height/2)
        pic=pic.resize((w,h),Image.Resampling.LANCZOS)
    return pic,dict(pose=POSE_NAMES[index],poseVariant=slot+1,
                    poseSource="standing-poses.jpg",poseSha256=POSE_PIN,
                    poseType="still-reference; not evidence of articulated motion")

def shot(host,when,framing):
    from PIL import Image
    d=day(when)
    group=next(k for k,v in GROUPS.items() if host in v)
    slot=(d-FIRST).days%2
    key=group+str(slot)
    raw=Path(__file__).with_name(key+".jpg").read_bytes()
    digest=sha256(raw).hexdigest()
    if digest!=PINS[key]:raise ValueError("SWC studio source mismatch")
    with Image.open(io.BytesIO(raw)) as source:
        index=GROUPS[group].index(host)
        width=source.width//len(GROUPS[group])
        top={"full":1,"half":.51,"close":.28}[framing]
        left=index*width
        picture=source.crop((left,0,left+width,2*round(source.height*top/2))).convert("RGB")
    pose={}
    if framing in ("full","half"):
        picture,pose=standing_pose(host,slot,framing)
    out=io.BytesIO()
    picture.save(out,format="PNG")
    data=out.getvalue()
    return data,dict(host=host,date=d.isoformat(),outfit=host+"-studio-"+str(slot+1),
        framing=framing,asset=key,sourceSha256=digest,portraitSha256=sha256(data).hexdigest(),
        selectorSha256=sha256(Path(__file__).read_bytes()).hexdigest(),**pose)

def animate(host,when,framing,portrait,video,render):
    """Use the neural renderer's original-aspect paste-back and check the face region."""
    import cv2,numpy as np
    from PIL import Image
    for crop in (framing,"close"):
        try:
            if crop in ('wall','desk'):
                import studio_scene
                data,record=studio_scene.shot(host,when,crop)
            else:data,record=shot(host,when,crop)
            portrait.write_bytes(data)
            with Image.open(io.BytesIO(data)) as source:w,h=source.size
            video.unlink(missing_ok=True)
            render()
            cap=cv2.VideoCapture(str(video))
            try:
                n=changes=upper_changes=lower_changes=0
                prev=prev_upper=prev_lower=None
                while True:
                    ok,b=cap.read()
                    if not ok:break
                    height,width=b.shape[:2]
                    if abs(width/height-w/h)>.03:raise ValueError("camera framing")
                    upper=b[:int(height*{"wall":.20,"desk":.40,"full":.21,"half":.41,"close":.74}[crop]),width//4:width*3//4]
                    face=cv2.resize(cv2.cvtColor(upper,cv2.COLOR_BGR2GRAY),(96,96)).astype(np.float32)
                    if prev is not None and np.mean(np.abs(face-prev))>.15:changes+=1
                    # Track visible region changes separately; these are pixel differences,
                    # not a claim that the renderer moves joints or performs a walk cycle.
                    if crop in ("full","wall","half","desk"):
                        top=.25 if crop in ("full","wall") else .45
                        bottom=.57 if crop in ("full","wall") else .95
                        body=b[int(height*top):int(height*bottom),:]
                        upper_body=cv2.resize(cv2.cvtColor(body,cv2.COLOR_BGR2GRAY),(96,96)).astype(np.float32)
                        if prev_upper is not None and np.mean(np.abs(upper_body-prev_upper))>.15:upper_changes+=1
                        prev_upper=upper_body
                    if crop in ("full","wall"):
                        legs=b[int(height*.58):int(height*.98),:]
                        lower_body=cv2.resize(cv2.cvtColor(legs,cv2.COLOR_BGR2GRAY),(96,96)).astype(np.float32)
                        if prev_lower is not None and np.mean(np.abs(lower_body-prev_lower))>.15:lower_changes+=1
                        prev_lower=lower_body
                    n+=1;prev=face
            finally:cap.release()
            if n<30 or changes<max(12,n//8):raise ValueError("no presenter motion")
            record["faceMotionPairs"]=changes
            record["upperBodyPixelChangePairs"]=upper_changes
            record["lowerBodyPixelChangePairs"]=lower_changes
            record["decodedFramePairs"]=n-1
            record["articulatedMotionVerified"]=False
            print("SWC presenter",json.dumps(record,sort_keys=True),flush=True)
            return record
        except Exception as exc:
            if crop=="close":raise
            print("SWC switching to matching close-up",host,type(exc).__name__,flush=True)
