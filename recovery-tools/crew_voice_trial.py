"""Trial only: voice one real desk script with a new presenter's Chatterbox voice and time it."""
import importlib, json, pathlib, sys, time
import numpy as np, soundfile as sf
sys.path.insert(0, str(pathlib.Path(__file__).parent))
m = importlib.import_module("crew-hourly")
edition, host, index, out = pathlib.Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), pathlib.Path(sys.argv[4])
out.mkdir(parents=True, exist_ok=True)
j = json.loads(edition.read_text())
sentences, _ = m.forecast_highlights(j, index)
name = next(d[1] for d in m.ALL_DESKS if d[0] == host)
texts = [f"I'm {name} with Stevens Weather Center."] + sentences
speak = m.chatterbox_speaker(host, out)
t = time.monotonic()
voiced = speak(texts, 1.0)
took = time.monotonic() - t
pause = np.zeros(round(24000 * m.SENTENCE_PAUSE), dtype=np.float32)
audio = np.concatenate([x for v in voiced for x in (v, pause)])
sf.write(str(out / f"{host}-desk{index}-real-forecast.wav"), audio, 24000)
secs = len(audio) / 24000
(out / f"{host}-desk{index}.json").write_text(json.dumps(dict(host=host, desk=index, lines=len(texts), audioSeconds=round(secs, 1), voiceSeconds=round(took, 1), perAudioSecond=round(took / secs, 2))))
print(f"::warning::{host} desk {index}: {secs:.1f}s audio voiced in {took:.1f}s")
