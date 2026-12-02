"""Run Ravindra Bisht's Hindi-to-Kumaoni checkpoint on short Hindi lines."""

import sys
from pathlib import Path

import torch
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer


MODEL_DIR = Path(__file__).resolve().parent / "model"
EXAMPLES = (
    "आज तो बहुत गर्मी है।",
    "आज तो बहुत ठंड है।",
    "पानी की बोतल कहाँ रखी है?",
    "चाय में चीनी डालना।",
    "चाय में चीनी मत डालना।",
    "दादी, वही गाना फिर से गाओ।",
)


class Translator:
    def __init__(self):
        torch.set_num_threads(min(6, torch.get_num_threads()))
        self.tokenizer = AutoTokenizer.from_pretrained(
            MODEL_DIR, src_lang="hin_Deva", local_files_only=True
        )
        self.target = self.tokenizer.convert_tokens_to_ids("kfy_Deva")
        if self.target in (None, self.tokenizer.unk_token_id):
            raise ValueError("The local tokenizer is missing the Kumaoni language tag.")
        self.model = AutoModelForSeq2SeqLM.from_pretrained(
            MODEL_DIR, local_files_only=True
        ).eval()

    @torch.inference_mode()
    def translate(self, line, *, short_input=False):
        inputs = self.tokenizer(line, return_tensors="pt")
        if short_input and inputs.input_ids.shape[1] > 128:
            raise ValueError("Try a shorter Hindi sentence.")
        output = self.model.generate(
            **inputs, forced_bos_token_id=self.target, num_beams=4, do_sample=False
        )
        return self.tokenizer.decode(output[0], skip_special_tokens=True)


def main():
    translator = Translator()
    for line in sys.argv[1:] or EXAMPLES:
        print(f"{line}\t{translator.translate(line)}", flush=True)


if __name__ == "__main__":
    main()
