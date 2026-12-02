from functools import lru_cache
from pathlib import Path
import re
import subprocess

import numpy as np


FORMATS = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "mov", "audio/wav": "wav"}
RATE = 16000
MAX_SECONDS = 20


@lru_cache(maxsize=1)
def recognizer():
    import whisper

    path = Path.home() / ".cache/whisper/small.pt"
    return whisper.load_model(str(path), device="cpu")


def transcribe(recording, media_type, language):
    # Limit decoding to the formats emitted by MediaRecorder, using memory pipes.
    try:
        decoded = subprocess.run([
            "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
            "-max_alloc", "16777216", "-threads", "1", "-protocol_whitelist", "pipe",
            "-f", FORMATS[media_type], "-i", "pipe:0", "-map", "0:a:0",
            "-t", str(MAX_SECONDS + 2), "-ac", "1", "-ar", str(RATE),
            "-f", "s16le", "pipe:1",
        ], input=recording, capture_output=True, timeout=8)
    except subprocess.TimeoutExpired as exc:
        raise ValueError("The recording could not be decoded. Try recording again.") from exc
    if decoded.returncode:
        raise ValueError("The recording could not be decoded. Try recording again.")
    samples = np.frombuffer(decoded.stdout, dtype="<i2").astype(np.float32) / 32768
    if len(samples) > RATE * (MAX_SECONDS + 1):
        raise ValueError("Please record one line of up to 20 seconds.")
    if len(samples) < RATE // 3 or np.max(np.abs(samples)) < 0.003:
        raise ValueError("I couldn’t hear a voice. Move closer to the microphone and try again.")
    result = recognizer().transcribe(
        samples, language=language, task="transcribe", fp16=False, temperature=0,
        condition_on_previous_text=False, verbose=None,
    )
    transcript = result["text"].strip()
    script = r"[A-Za-z]" if language == "en" else r"[\u0904-\u0939\u0958-\u0961]"
    if not re.search(script, transcript):
        raise ValueError("I couldn’t make out a line in the selected language. Please try again.")
    return transcript
