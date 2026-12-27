"""Voice SWC lines with Chatterbox Turbo (MIT), CPU, fixed seed per line.
Usage: voice_chatterbox.py REFERENCE.wav LINES.json OUTDIR -> OUTDIR/line-000.wav ... (24 kHz mono float)."""
import json, os, sys, time, pathlib
import torch, torchaudio, soundfile as sf
from chatterbox.tts_turbo import ChatterboxTurboTTS
ref, lines, out = sys.argv[1], json.loads(pathlib.Path(sys.argv[2]).read_text()), pathlib.Path(sys.argv[3])
assert isinstance(lines, list) and all(isinstance(x, str) and x.strip() for x in lines)
torch.set_num_threads(max(2, min(4, os.cpu_count() or 2)))
started = time.monotonic()
model = ChatterboxTurboTTS.from_pretrained(device="cpu")
print("Chatterbox loaded in", round(time.monotonic() - started, 1), "s", flush=True)
for n, text in enumerate(lines):
    torch.manual_seed(20261227)
    t = time.monotonic()
    wav = model.generate(text, audio_prompt_path=ref).detach().cpu()
    if wav.dim() == 2:
        wav = wav.mean(0)
    if model.sr != 24000:
        wav = torchaudio.functional.resample(wav, model.sr, 24000)
    sf.write(str(out / f"line-{n:03d}.wav"), wav.numpy().astype("float32"), 24000, subtype="FLOAT")
    print(f"line {n}: {wav.shape[-1]/24000:.2f}s audio in {time.monotonic()-t:.1f}s", flush=True)
