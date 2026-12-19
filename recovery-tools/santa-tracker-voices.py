"""Prepare original SWC storybook tracker narration; no live data or broadcast changes."""
import hashlib,json,pathlib,subprocess,sys
import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro
HOSTS=[
 ("ava-hart","Ava Hart","af_heart","en-us",1.05),
 ("grant-mercer","Grant Mercer","am_michael","en-us",1.06),
 ("elena-frost","Elena Frost","af_bella","en-us",1.05),
 ("noah-skye","Noah Skye","bm_george","en-gb",1.04),
 ("lila-stone","Lila Stone","bf_emma","en-gb",1.05),
 ("tyler-gale","Tyler Gale","am_fenrir","en-us",1.02),
 ("marina-cross","Marina Cross","af_kore","en-us",1.05),
]
JOURNEY=[
 "Welcome to the Stevens Weather Center holiday tracker. I'm {name}.",
 "Our illustrated map follows a fictional Christmas journey around the world, with the glowing marker showing the current chapter of our story.",
 "The golden trail traces the regions already visited in this animation. This is holiday entertainment from our own newsroom, not an actual radar observation or a location supplied by NORAD.",
 "For the official Santa tracker, visit NORAD Santa dot org. Their map and countdown are also available through the Santa tracker page on Stevens Weather Center's website.",
 "Wherever you are celebrating, keep an eye on your local weather, especially if you're traveling. From all of us at Stevens Weather Center, happy holidays!"
]
RECAP=[
 "I'm {name}, with a Christmas Day update from the Stevens Weather Center holiday tracker.",
 "Our illustrated storybook journey has reached its final chapter. The map celebrates the imagined trip across the Pacific, Asia, Africa, Europe, and the Americas, before returning to the North Pole.",
 "This is our own fictional holiday animation. It is not a live location report or NORAD tracking data. For the official NORAD experience, visit NORAD Santa dot org.",
 "We hope you've had a wonderful Christmas. If you're traveling home or visiting friends and family, please check your real local forecast and follow any official weather warnings.",
 "Thank you for spending part of your holiday with Stevens Weather Center."
]
def main():
 models=pathlib.Path(sys.argv[1]);out=pathlib.Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=False)
 tts=Kokoro(str(models/"kokoro-v1.0.onnx"),str(models/"voices-v1.0.bin"))
 receipts=[]
 for slug,name,voice,lang,preferred in HOSTS:
  for kind,lines in (("journey",JOURNEY),("recap",RECAP)):
   script=[line.format(name=name) for line in lines]
   speed=preferred
   for _ in range(3):
    chunks=[]
    for line in script:
     y,rate=tts.create(line,voice=voice,lang=lang,speed=speed)
     y=np.asarray(y,dtype=np.float32)
     assert rate==24000 and np.isfinite(y).all() and np.max(np.abs(y))>.02
     chunks.extend([y,np.zeros(round(rate*.28),dtype=np.float32)])
    audio=np.concatenate(chunks)
    seconds=len(audio)/rate
    if 40<=seconds<=57:break
    speed=max(.88,min(1.16,speed*seconds/51))
   assert 40<=seconds<=57,(slug,kind,seconds)
   wav=out/(slug+"-"+kind+".wav");dst=out/(slug+"-"+kind+".opus")
   sf.write(wav,audio,rate)
   subprocess.run(["ffmpeg","-nostdin","-v","error","-xerror","-y","-i",str(wav),"-ar","48000","-ac","1","-c:a","libopus","-b:a","48k",str(dst)],check=True)
   subprocess.run(["ffmpeg","-nostdin","-v","error","-xerror","-i",str(dst),"-f","null","-"],check=True)
   wav.unlink()
   receipts.append(dict(host=slug,name=name,voice=voice,kind=kind,seconds=round(seconds,3),file=dst.name,sha256=hashlib.sha256(dst.read_bytes()).hexdigest(),text=" ".join(script)))
 (out/"receipt.json").write_text(json.dumps(dict(schema=1,source="Original SWC fictional holiday narration",clips=receipts),indent=2)+"\n")
if __name__=="__main__":main()
