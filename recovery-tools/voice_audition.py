"""Private-use voice audition: free open models only, generic practice text, no names.
Stage "design": Qwen3-TTS VoiceDesign (Apache-2.0) creates a voice from a written description.
Stage "clone": Chatterbox Turbo (MIT) reads the same text in that designed voice.
Each stage records render seconds per audio second, to judge the hourly render budget."""
import json, sys, time, pathlib
VOICES = {
 "01": ("US female news weather presenter, early 30s, bright warm mid-range voice, upbeat and friendly, natural broadcast delivery, moderate pace", "evening"),
 "02": ("US male news weather presenter, early 40s, relaxed warm baritone, calm and reassuring, natural broadcast delivery, moderate pace", "evening"),
 "03": ("US female news weather presenter, late 30s, low measured voice, precise and thoughtful, natural broadcast delivery, moderate pace", "evening"),
 "04": ("US male news weather presenter, early 30s, clear energetic tenor, lively storyteller, natural broadcast delivery, slightly quick pace", "evening"),
 "05": ("Male news weather presenter, 40s, steady friendly voice with a light neutral international accent, natural broadcast delivery, moderate pace", "evening"),
 "06": ("US female news weather presenter, late 30s, firm steady composed voice, serious and plain-spoken, natural broadcast delivery, moderate pace", "severe"),
 "07": ("US female news weather presenter, early 30s, soft relaxed voice with a light Southern lilt, warm and exact, natural broadcast delivery, moderate pace", "evening"),
 "08": ("US male news weather presenter, late 20s, warm soft-spoken voice, easygoing and gentle, natural broadcast delivery, unhurried pace", "overnight"),
 "09": ("US female news weather presenter, early 30s, crisp friendly voice, cheerful and organized, natural broadcast delivery, moderate pace", "overnight"),
 "10": ("US male news weather presenter, 50s, deep slow resonant voice, thoughtful and unhurried, natural broadcast delivery", "overnight"),
 "11": ("US female news weather presenter, late 20s, clear quick bright voice, sharp and curious, natural broadcast delivery", "overnight"),
 "12": ("Female news weather presenter, early 30s, light warm voice with a soft neutral international accent, precise, natural broadcast delivery, moderate pace", "overnight"),
 "13": ("US male news weather presenter, 50s, grave steady low voice, calm veteran, never alarmist, natural broadcast delivery, moderate pace", "severe"),
 "14": ("US male news weather presenter, 40s, weathered warm baritone, calm and practical, natural broadcast delivery, moderate pace", "overnight"),
}
TEXT = {
 "evening": "Good evening from Stevens Weather Center. This is a practice forecast, not current weather. In Chicago tonight, expect cloudy skies with a low near twenty eight degrees. Winds from the northwest at ten to fifteen miles per hour will make it feel closer to twenty. Light snow is possible after midnight, with less than an inch expected.",
 "overnight": "You're watching Stevens Weather Center overnight. This is a practice forecast, not current weather. In Indianapolis, skies stay mostly clear through sunrise, with a low near twenty two degrees. By the morning commute, expect light winds and a few patches of frost on untreated surfaces.",
 "severe": "This is a practice severe weather message from Stevens Weather Center, not an active warning. If a tornado warning is issued for your location, move to a basement or an interior room on the lowest floor, away from windows, and stay there until the warning expires.",
}
def design(key, out):
    import torch, soundfile as sf
    from qwen_tts import Qwen3TTSModel
    torch.set_num_threads(4)
    desc, kind = VOICES[key]
    m = Qwen3TTSModel.from_pretrained("Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign", device_map="cpu", dtype=torch.float32)
    t = time.monotonic()
    wavs, sr = m.generate_voice_design(text=TEXT[kind], language="English", instruct=desc)
    took = time.monotonic() - t
    sf.write(out / f"voice-{key}-qwen3.wav", wavs[0], sr)
    secs = len(wavs[0]) / sr
    (out / f"voice-{key}-qwen3.json").write_text(json.dumps(dict(model="Qwen3-TTS-12Hz-1.7B-VoiceDesign", license="Apache-2.0", audioSeconds=round(secs, 2), renderSeconds=round(took, 1), secondsPerAudioSecond=round(took / secs, 2))))
def clone(key, out):
    import torch, torchaudio
    from chatterbox.tts_turbo import ChatterboxTurboTTS
    torch.set_num_threads(4)
    _, kind = VOICES[key]
    m = ChatterboxTurboTTS.from_pretrained(device="cpu")
    t = time.monotonic()
    wav = m.generate(TEXT[kind], audio_prompt_path=str(out / f"voice-{key}-qwen3.wav"))
    took = time.monotonic() - t
    torchaudio.save(str(out / f"voice-{key}-chatterbox.wav"), wav.cpu(), m.sr)
    secs = wav.shape[-1] / m.sr
    (out / f"voice-{key}-chatterbox.json").write_text(json.dumps(dict(model="Chatterbox Turbo", license="MIT", audioSeconds=round(secs, 2), renderSeconds=round(took, 1), secondsPerAudioSecond=round(took / secs, 2))))
if __name__ == "__main__":
    stage, key, out = sys.argv[1], sys.argv[2], pathlib.Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    {"design": design, "clone": clone}[stage](key, out)
