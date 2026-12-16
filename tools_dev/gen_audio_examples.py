"""Writes small neutral WAV files for the audio audit example and tests. Run: python tools_dev/gen_audio_examples.py"""
import math, os, random, struct, wave

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples", "audio", "sounds")
RATE = 44100


def write(name, samples):
    with wave.open(os.path.join(OUT, name), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", max(-32768, min(32767, int(s * 32767)))) for s in samples))


def tone(freq, seconds, amp):
    n = int(RATE * seconds)
    return [amp * math.sin(2 * math.pi * freq * i / RATE) * min(1, i / 400, (n - i) / 400) for i in range(n)]


random.seed(7)
write("click_ui.wav", tone(1000, 0.4, 0.2))                       # about -20 LUFS: fine for UI
write("door_open.wav", [random.uniform(-0.25, 0.25) * min(1, (13230 - i) / 13230) for i in range(13230)])
write("alarm_too_loud.wav", [1.0 if math.sin(2 * math.pi * 440 * i / RATE) >= 0 else -1.0 for i in range(int(RATE * 0.6))])  # clips
write("whisper_too_quiet.wav", tone(500, 0.6, 0.002))
write("hum_unused.wav", tone(120, 0.5, 0.1))
print("wrote examples/audio/sounds/*.wav")
