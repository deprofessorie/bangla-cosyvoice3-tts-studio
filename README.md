<p align="center">
  <img src="logo.svg" alt="Bangla CosyVoice3 TTS Studio Logo" width="96" height="96" />
</p>

# Bangla CosyVoice3 TTS Studio

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/deprofessorie/bangla-cosyvoice3-tts-studio/blob/main/colab_cosyvoice3_server.ipynb)

A zero-shot **Bengali (Bangla) & multilingual voice-cloning Text-to-Speech (TTS)** studio powered by **[kawshikbuet17/bengali-cosyvoice3-tts](https://huggingface.co/kawshikbuet17/bengali-cosyvoice3-tts)** (`Fun-CosyVoice3-0.5B-2512`).

It pairs a **Google Colab or Kaggle GPU server notebook** (exposed via Cloudflare Tunnel) with a **zero-dependency local Python Web Studio & CLI client** that runs out of the box on Windows, macOS, and Linux.

---

## Features

- **High-Naturalness Bengali & Cross-Lingual TTS** — Uses `CosyVoice3` cross-lingual voice cloning (`inference_cross_lingual`) for natural Bangladeshi/Bengali prosody.
- **11 Built-in Demo Voice Models** — Automatically downloaded and normalized to 16 kHz mono WAV from ungated Hugging Face Bangla TTS repos.
- **Bangla + English Code-Mix Normalizer** — Separates glued Bengali/Latin tokens, expands common acronyms (`AI`, `API`, `GPU`, etc.), and buffers English words inside Bengali sentences so they are pronounced instead of skipped.
- **Zero-Shot Custom Voice Cloning** — Upload any 1–30 second reference clip (`.wav`, `.mp3`, `.flac`) from the Web UI or CLI to clone a new voice on the fly.
- **Style & Emotion Control** — Guide speaking style using CosyVoice3 `<|endofprompt|>` instructions (e.g., *Speak warmly. Speak with a smile.*).
- **Long-Script Chunking** — Automatically splits long Bengali/English scripts at natural boundaries (`।`, `.`, `!`, `?`, newlines) and stitches 24 kHz mono PCM into a clean `.wav` with smooth cosine edge fades.
- **Zero Local Dependencies** — `web_app.py` and `local_tts_client.py` use only the Python standard library.

---

## Architecture

```text
+-----------------------------------+        HTTPS (Cloudflare Tunnel)        +---------------------------------------+
| Local Machine (Python stdlib)     | <-------------------------------------> | Kaggle Notebook (GPU T4 / T4 x2)      |
|                                   |                                         |                                       |
| - web_app.py (127.0.0.1:7860)     |   GET  /health                          | - /tmp/cosy_server.py (FastAPI)       |
| - web_ui.html (Studio UI)         |   GET  /v1/voices                       | - kawshikbuet17/bengali-cosyvoice3-tts|
| - local_tts_client.py (CLI/lib)   |   GET  /v1/voices/{id}/sample           | - /tmp/demo_voices/ (6 built-in)      |
| - outputs/*.wav                   |   POST /v1/voices (clone audio)         | - /tmp/custom_voices/ (user cloned)   |
+-----------------------------------+   POST /v1/audio/speech (PCM/WAV)       +---------------------------------------+
```

---

## Repository Structure

| File | Purpose |
| :--- | :--- |
| `colab_cosyvoice3_server.ipynb` | 6-step Google Colab GPU notebook (`T4` / `L4` / `A100`) that installs `CosyVoice`, loads the model + 6 demo voices, and starts the FastAPI + Cloudflare Tunnel server. |
| `kaggle_cosyvoice3_server.ipynb` | 6-step Kaggle T4 notebook with the same FastAPI + Cloudflare Tunnel server. |
| `web_app.py` | Local HTTP server (`127.0.0.1:7860`) proxying requests to Kaggle, running chunked synthesis jobs, and managing `outputs/*.wav`. |
| `web_ui.html` | Single-page Studio UI for voice previewing, voice cloning, style presets, synthesis progress, and audio playback/download. |
| `local_tts_client.py` | Reusable Python module and CLI tool for health checks, voice listing/cloning, and batch script synthesis. |
| `start_web_ui.bat` | Windows one-click launcher for `web_app.py`. |

---

## Built-in Demo Voice Models

Step 3 automatically fetches and resamples **11 ready-to-use 16 kHz mono reference voices** from public Hugging Face repositories:

| Voice ID | Gender | Language | Description |
| :--- | :--- | :--- | :--- |
| `Bangla_Female_1` | Female | `bn` | Clear Bangladeshi female voice (BanglaBox) |
| `Bangla_Female_2` | Female | `bn` | Soft Bangladeshi female voice (BanglaBox F162) |
| `Bangla_Female_3` | Female | `bn` | Natural Bengali female voice 1 (Indic-TTS) |
| `Bangla_Female_4` | Female | `bn` | Natural Bengali female voice 2 (Indic-TTS) |
| `Bangla_Male_1` | Male | `bn` | Natural Bangladeshi male voice (BanglaBox) |
| `Bangla_Male_2` | Male | `bn` | Natural Bengali male voice 1 (Indic-TTS) |
| `Bangla_Male_3` | Male | `bn` | Natural Bengali male voice 2 (Indic-TTS) |
| `Bangla_Rakib` | Male | `bn` | Natural Bangladeshi male voice (BanglaTTS Rakib) |
| `Bangla_Storyteller` | Male | `bn` | Expressive Bangladeshi storyteller voice (XTTS ref) |
| `Bangla_Narrator` | Neutral | `bn` | Balanced Bangladeshi narration voice (BanglaBox merged) |
| `Multilingual_Default` | Female | `multi` | CosyVoice built-in cross-lingual reference prompt |

---

## Setup & Quick Start

### 1. Start the Cloud GPU Server (Google Colab or Kaggle)

#### Option A: Google Colab (1-Click — Recommended)
1. Click **[Open in Colab](https://colab.research.google.com/github/deprofessorie/bangla-cosyvoice3-tts-studio/blob/main/colab_cosyvoice3_server.ipynb)** (or upload `colab_cosyvoice3_server.ipynb` to [Google Colab](https://colab.research.google.com/)).
2. Go to **Runtime -> Change runtime type** and select **T4 GPU** (or **L4** / **A100** on Colab Pro).
3. **First run:** Run **Step 1** through **Step 5b** (saves the model, demo voices, and `cosy_venv.tar` to Google Drive once), then run **Step 6**.
4. **Every future session:** Connect GPU and run **ONLY Step 6** — it automatically restores from Google Drive (`MyDrive/Bangla_CosyVoice3_Cache`) in ~30 seconds and starts the server + tunnel.
5. Copy the **`PUBLIC API URL`** printed in **Step 6** and keep the cell running.

#### Option B: Kaggle Notebook
1. Upload `kaggle_cosyvoice3_server.ipynb` to [Kaggle](https://www.kaggle.com/).
2. In the right-hand **Notebook Options** panel:
   - Set **Accelerator** to **`GPU T4 x2`** (or **`GPU T4`**).
   - Set **Internet** to **`On`**.
3. Run **Step 1** through **Step 6** in order:
   - **Step 1:** Verifies GPU and disk space.
   - **Step 2:** Installs `ffmpeg`/`sox`, clones `FunAudioLLM/CosyVoice`, and sets up `/tmp/cosy_venv`.
   - **Step 3:** Downloads `kawshikbuet17/bengali-cosyvoice3-tts` and prepares the 6 demo voices.
   - **Step 4:** Runs a quick Bengali synthesis smoke test and displays an audio player.
   - **Step 5:** Downloads `cloudflared`.
   - **Step 6:** Starts FastAPI + Cloudflare Tunnel and prints your **`PUBLIC API URL`** (`https://xxxx.trycloudflare.com`).
4. Keep **Step 6** running while using the local studio or CLI.

### 2. Launch the Local Web Studio
- **Windows:** Double-click `start_web_ui.bat` (or run `python web_app.py`).
- **macOS / Linux:** Run `python3 web_app.py`.

Your browser will open `http://127.0.0.1:7860`:
1. Paste the **`PUBLIC API URL`** from Kaggle Step 6 and click **Connect**.
2. Click **Preview Sample** on any demo voice to hear it, or upload a 1–30s clip under **Clone a New Voice**.
3. Enter your Bengali/English text, optionally pick a **Style / Emotion** preset, and click **Generate Speech**.
4. Generated files are saved in `outputs/` and can be played or downloaded from the UI.

### 3. Run on Android (Wi-Fi or Standalone Termux)
- **Over Local Wi-Fi:** Run `python web_app.py --host 0.0.0.0 --port 7860` on your PC, then open `http://<YOUR_PC_IP>:7860` in Chrome on Android.
- **Standalone on Android (Termux):**
  ```bash
  pkg update && pkg install -y python git
  git clone https://github.com/deprofessorie/bangla-cosyvoice3-tts-studio.git
  cd bangla-cosyvoice3-tts-studio
  python web_app.py --no-browser
  ```
  Then open `http://127.0.0.1:7860` in your phone's browser.

---

## CLI Reference (`local_tts_client.py`)

Requires Python 3.10+ (stdlib only).

```bash
# 1. Check server health
python local_tts_client.py --url https://xxxx.trycloudflare.com --health

# 2. List all demo & cloned voices
python local_tts_client.py --url https://xxxx.trycloudflare.com --list-voices

# 3. Clone a custom voice (1-30s WAV/MP3/FLAC)
python local_tts_client.py \
  --url https://xxxx.trycloudflare.com \
  --clone-voice My_Voice \
  --ref-audio path/to/sample.wav

# 4. Synthesize Bengali text from CLI
python local_tts_client.py \
  --url https://xxxx.trycloudflare.com \
  --voice Bangla_Female_1 \
  --style "Speak warmly. Speak with a smile." \
  --speed 1.0 \
  --seed 42 \
  --text "হ্যালো বন্ধুরা! আজকের ভিডিওতে আমরা এআই নিয়ে শিখবো।" \
  --out hello.wav

# 5. Synthesize a long script from a UTF-8 text file
python local_tts_client.py \
  --url https://xxxx.trycloudflare.com \
  --voice Bangla_Narrator \
  --file script.txt \
  --pause-ms 300 \
  --out narration.wav
```

---

## Cloud Server HTTP API

The Colab/Kaggle FastAPI server exposes the following endpoints:

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Returns `status`, `model`, `sample_rate` (`24000`), and `voices_count`. |
| `GET` | `/v1/voices` | Lists all 11 demo and custom cloned voices with metadata. |
| `GET` | `/v1/voices/{voice_id}/sample` | Streams the 16 kHz reference `.wav` for a voice. |
| `POST` | `/v1/voices` | Registers a custom cloned voice from `audio_base64` (1–30s, auto-resampled to 16 kHz mono). |
| `DELETE` | `/v1/voices/{voice_id}` | Deletes a custom cloned voice (demo voices cannot be deleted). |
| `POST` | `/v1/audio/speech` | Synthesizes speech. Accepts `input`, `voice`, `speed` (`0.5–2.0`), `seed`, `style_prompt`, `normalize_mixed` (default `true`), and `response_format` (`pcm` or `wav`). |

### Example `curl` Request

```bash
curl -X POST "https://xxxx.trycloudflare.com/v1/audio/speech" \
  -H "Content-Type: application/json" \
  -d '{
    "input": "আপনার অনুরোধটি প্রক্রিয়াধীন আছে।",
    "voice": "Bangla_Female_1",
    "style_prompt": "Speak warmly.",
    "speed": 1.0,
    "response_format": "wav"
  }' --output output.wav
```

---

## Tips & Troubleshooting

- **Reference Audio Quality:** For best voice cloning, use a clean 5–15 second clip with minimal background noise and no music. Clips under 1s are rejected; clips over 30s are trimmed to 30s.
- **Bangla + English Mixed Text:** `normalize_mixed` (enabled by default) separates glued Bangla/Latin tokens, expands common acronyms (`AI`, `API`, `TTS`, `GPU`, etc.), and buffers English words so they are articulated instead of skipped.
- **Google Drive Quick Resume (Colab):** Run **Step 5b** once to cache the model, 11 demo voices, custom cloned voices, and `cosy_venv.tar` to `MyDrive/Bangla_CosyVoice3_Cache`. Future Colab sessions only need **Step 6**.
- **Tunnel & DNS Resilience:** Step 6 automatically falls back to **`bore.pub`** (`http://bore.pub:<port>`) if Cloudflare Quick Tunnel returns `429`, and `local_tts_client.py` includes a **DNS-over-HTTPS (`1.1.1.1` / `8.8.8.8`)** fallback for `.trycloudflare.com` subdomains.

---

## Attribution & License

- **TTS Model:** [kawshikbuet17/bengali-cosyvoice3-tts](https://huggingface.co/kawshikbuet17/bengali-cosyvoice3-tts) (Apache-2.0), fine-tuned from [FunAudioLLM/Fun-CosyVoice3-0.5B-2512](https://github.com/FunAudioLLM/CosyVoice).
- **Demo Reference Voices:** Sourced from [Banglabox/chatterbox-bangla-tts](https://huggingface.co/Banglabox/chatterbox-bangla-tts), [sulabhkatiyar/indic-tiny-tts-bengali](https://huggingface.co/sulabhkatiyar/indic-tiny-tts-bengali), [demoqqq/banglatts-rakib-advance](https://huggingface.co/demoqqq/banglatts-rakib-advance), [EMTIAZZ/bangladeshi-bangla-tts-xtts-v2-checkpoints](https://huggingface.co/EMTIAZZ/bangladeshi-bangla-tts-xtts-v2-checkpoints), and [FunAudioLLM/CosyVoice](https://github.com/FunAudioLLM/CosyVoice).
- **Responsible Use:** Only clone voices when you have permission from the speaker. Do not use generated audio for impersonation or deceptive purposes.
