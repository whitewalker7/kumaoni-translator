"""Offline Devanagari read-aloud with Meta's Hindi MMS voice."""

import io
import re
import textwrap
import unicodedata
import wave
from functools import lru_cache
from pathlib import Path

import torch
from transformers import VitsModel, VitsTokenizer


VOICE_LABEL = "Hindi voice · approximate Kumaoni pronunciation"
VOICE_URL = "https://huggingface.co/facebook/mms-tts-hin"
VOICE_DIR = Path(__file__).resolve().parent / "voice-model"


@lru_cache(maxsize=1)
def _load_voice():
    tokenizer = VitsTokenizer.from_pretrained(VOICE_DIR, local_files_only=True)
    model = VitsModel.from_pretrained(VOICE_DIR, local_files_only=True).eval()
    return tokenizer, model


@torch.inference_mode()
def synthesize(text: str) -> bytes:
    text = unicodedata.normalize("NFC", text).strip()
    if not re.search(r"[अ-हक़-य़]", text):
        raise ValueError("Enter a line in Devanagari to hear it.")
    if len(text) > 1600:
        raise ValueError("Use a shorter line for spoken playback.")

    tokenizer, model = _load_voice()
    sample_rate = model.config.sampling_rate
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setparams((1, 2, sample_rate, 0, "NONE", "not compressed"))
        for sentence in re.split(r"[।॥.!?\n]+", text):
            for phrase in textwrap.wrap(sentence, width=120):
                inputs = tokenizer(phrase, return_tensors="pt")
                if inputs.input_ids.shape[-1] < 3:
                    continue
                waveform = model(**inputs).waveform[0]
                pcm = waveform.clamp(-1, 1).mul(32767).to(torch.int16)
                if wav.getnframes():
                    wav.writeframes(b"\0\0" * (sample_rate // 6))
                wav.writeframes(pcm.numpy().astype("<i2", copy=False).tobytes())
        if not wav.getnframes():
            raise ValueError("The voice could not read this text.")
    return buffer.getvalue()
