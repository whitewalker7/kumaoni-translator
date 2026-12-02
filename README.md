# Kumaoni translator · पहाड़ की बोली

Speak or type a short line in Hindi or English to get a Kumaoni translation in Devanagari. [Try the translator](https://kumaoni.xyz/)

For example, Hindi **आज तो बहुत गर्मी है।** becomes **आज तो भौत गर्मि छ।** with Ravindra Bisht’s model. It follows Almora spelling conventions. [Six sample translations](trial-results.txt)

English input goes through Hindi first. Select **Edit in Hindi** to adjust the intermediate line and translate it again. **Speak** accepts up to 20 seconds of dictation. **Listen** reads the result using a synthetic Hindi voice, so Kumaoni pronunciation is approximate.

## Run locally

The app uses Python 3.12 and FFmpeg. From the repository root on Linux, create a virtual environment and install the CPU dependencies.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.8.0
python -m pip install -r requirements.txt
```

Download the model files once. The following commands use the revisions selected for the demo.

```sh
hf download Ravindra10/nllb-hindi-kumaoni config.json generation_config.json model.safetensors tokenizer.json tokenizer_config.json README.md \
  --revision 1a08b4c21ff3073aa4ee716305a82b17f7d77b28 --local-dir model
hf download Helsinki-NLP/opus-mt-en-hi config.json generation_config.json pytorch_model.bin source.spm target.spm tokenizer_config.json vocab.json README.md \
  --revision 75d7f7c9232b2891c7d65fe4ef635616c72be867 --local-dir english-model
hf download facebook/mms-tts-hin config.json model.safetensors special_tokens_map.json tokenizer_config.json vocab.json README.md \
  --revision 1d83b223ec78e30b944f7d96bd117eb3d7023303 --local-dir voice-model
python -c 'from pathlib import Path; import whisper; whisper.load_model("small", device="cpu", download_root=str(Path.home() / ".cache/whisper"))'
```

Start the app and open [localhost:8792](http://localhost:8792/). For microphone input on a phone, serve the app over HTTPS and allow microphone access in the browser.

```sh
HF_HUB_OFFLINE=1 uvicorn server:app --host 127.0.0.1 --port 8792 --no-proxy-headers
```

## Credits

| Component | Source | License |
| --- | --- | --- |
| Hindi to Kumaoni | [Ravindra Bisht’s NLLB checkpoint](https://huggingface.co/Ravindra10/nllb-hindi-kumaoni) | CC BY-NC 4.0 |
| English to Hindi | [Helsinki-NLP OPUS-MT](https://huggingface.co/Helsinki-NLP/opus-mt-en-hi) | Apache 2.0 |
| Dictation | [OpenAI Whisper](https://github.com/openai/whisper) | MIT |
| Read-aloud | [Meta MMS Hindi](https://huggingface.co/facebook/mms-tts-hin) | CC BY-NC 4.0 |

The header and share image use Gaurav Agrawal’s Kausani panorama, cropped and resized. The share image adds a title. [Original photograph](https://commons.wikimedia.org/wiki/File:Panoramic_view_of_the_Himalayas_from_Kausani,_Uttarakhand.jpg) · [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/)
