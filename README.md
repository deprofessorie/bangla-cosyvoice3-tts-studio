# Bangla CosyVoice3 TTS Studio (Kaggle T4 + Local Web UI)

A self-contained Bengali / Bangla & multilingual zero-shot voice-cloning TTS server + local studio built around **[kawshikbuet17/bengali-cosyvoice3-tts](https://huggingface.co/kawshikbuet17/bengali-cosyvoice3-tts)** (`Fun-CosyVoice3-0.5B-2512`).

## What's Included
- **`kaggle_cosyvoice3_server.ipynb`** — Kaggle T4 notebook that installs `CosyVoice`, downloads `kawshikbuet17/bengali-cosyvoice3-tts`, loads **6 built-in demo voice models**, and exposes a FastAPI server over a Cloudflare Tunnel (`trycloudflare.com`).
- **`web_app.py` + `web_ui.html` + `start_web_ui.bat`** — Zero-dependency local Python web studio (`http://127.0.0.1:7860`) to preview demo voices, clone custom voices (1–30s audio), add style/emotion instructions, and generate long Bengali scripts into 24 kHz WAVs.
- **`local_tts_client.py`** — Zero-dependency CLI & Python client for scripting and batch synthesis.

## Built-in Demo Voice Models
When Step 3 of the Kaggle notebook runs, it automatically prepares 6 ready-to-use 16 kHz demo voices:
- `Bangla_Female_1` (Bangladeshi female)
- `Bangla_Female_2` (Bangladeshi female 2)
- `Bangla_Male_1` (Bangladeshi male)
- `Bangla_Narrator` (Bangladeshi narration voice)
- `Bangla_Storyteller` (Bangladeshi storyteller voice)
- `Multilingual_Default` (CosyVoice cross-lingual prompt)

## Quick Start

### 1. Start the Kaggle Server
1. Upload `kaggle_cosyvoice3_server.ipynb` to Kaggle.
2. In **Notebook Options**, enable **Accelerator -> `GPU T4 x2`** (or `GPU T4`) and **Internet -> `On`**.
3. Run **Step 1 -> Step 6**.
4. Copy the `PUBLIC API URL` (`https://....trycloudflare.com`) printed in Step 6.

### 2. Launch the Local Web Studio
Double-click `start_web_ui.bat` (or run `python web_app.py`), paste your `PUBLIC API URL`, and click **Connect**.

### 3. CLI Usage (`local_tts_client.py`)
```bash
# Check server health & list demo voices
python local_tts_client.py --url https://xxxx.trycloudflare.com --health
python local_tts_client.py --url https://xxxx.trycloudflare.com --list-voices

# Register a custom cloned voice (1-30s WAV/MP3/FLAC)
python local_tts_client.py --url https://xxxx.trycloudflare.com --clone-voice My_Voice --ref-audio sample.wav

# Synthesize Bengali text
python local_tts_client.py --url https://xxxx.trycloudflare.com --voice Bangla_Female_1 --text "হ্যালো বন্ধুরা, কেমন আছেন?" --out hello.wav
```
