"""Translate a short English line to Hindi locally with Helsinki-NLP OPUS-MT."""

from functools import lru_cache
from pathlib import Path

import torch
from transformers import MarianMTModel, MarianTokenizer


MODEL_ID = "Helsinki-NLP/opus-mt-en-hi"
MODEL_URL = "https://huggingface.co/" + MODEL_ID
MODEL_DIR = Path(__file__).resolve().parent / "english-model"


@lru_cache(maxsize=1)
def _load_model():
    tokenizer = MarianTokenizer.from_pretrained(MODEL_DIR, local_files_only=True)
    model = MarianMTModel.from_pretrained(MODEL_DIR, local_files_only=True).eval()
    return tokenizer, model


@torch.inference_mode()
def to_hindi(text: str) -> str:
    text = text.strip()
    if not text or len(text) > 280:
        raise ValueError("Enter 1–280 characters of English.")
    tokenizer, model = _load_model()
    inputs = tokenizer(text, return_tensors="pt")
    if inputs.input_ids.shape[1] > 128:
        raise ValueError("Try a shorter English sentence.")
    output = model.generate(**inputs, num_beams=4, max_length=150, do_sample=False)
    return tokenizer.decode(output[0], skip_special_tokens=True).strip()
