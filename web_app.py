"""Local Web Studio backend for Bangla CosyVoice3 TTS (Kaggle + Cloudflare Tunnel).

Uses only the Python standard library — no extra pip packages required locally.
Run: python web_app.py
"""

from __future__ import annotations

import argparse
import io
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import wave
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from local_tts_client import (
    CHANNELS,
    SAMPLE_RATE,
    SAMPLE_WIDTH,
    _http_json,
    _normalize_base_url,
    health_check,
    list_voices,
    split_script_into_chunks,
    synthesize_chunk_pcm,
)

BASE_DIR = Path(__file__).resolve().parent
UI_HTML_PATH = BASE_DIR / "web_ui.html"
LOGO_SVG_PATH = BASE_DIR / "logo.svg"
OUTPUT_DIR = BASE_DIR / "outputs"
SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9_.-]+\.wav$")

JOBS_LOCK = threading.Lock()
JOBS: dict[str, dict] = {}
JOB_CANCELS: dict[str, threading.Event] = {}


def _pcm_to_wav_bytes(pcm: bytes) -> bytes:
    if len(pcm) % 2 != 0:
        pcm = pcm[:-1]
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(SAMPLE_WIDTH)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm)
    return buf.getvalue()


def _run_synthesis_job(job_id: str, params: dict) -> None:
    t0 = time.perf_counter()
    with JOBS_LOCK:
        cancel_ev = JOB_CANCELS.get(job_id)

    try:
        base_url = _normalize_base_url(params["url"])
        text = params["text"]
        voice = params.get("voice") or "Bangla_Female_1"
        style_prompt = params.get("style_prompt") or None
        speed = float(params.get("speed") or 1.0)
        seed = params.get("seed")
        pause_ms = max(0, int(params.get("pause_ms") if params.get("pause_ms") is not None else 250))
        max_chars = int(params.get("max_chars") or 380)

        chunks = split_script_into_chunks(text, max_chars=max_chars)
        if not chunks:
            raise ValueError("Input script is empty.")

        with JOBS_LOCK:
            JOBS[job_id]["total_chunks"] = len(chunks)
            JOBS[job_id]["status"] = "running"

        silence = b"\x00\x00" * int(SAMPLE_RATE * (pause_ms / 1000.0))
        pcm_parts: list[bytes] = []

        for idx, chunk in enumerate(chunks, start=1):
            if cancel_ev and cancel_ev.is_set():
                with JOBS_LOCK:
                    JOBS[job_id]["status"] = "cancelled"
                return

            with JOBS_LOCK:
                JOBS[job_id]["current_chunk"] = idx
                JOBS[job_id]["message"] = f"Synthesizing chunk {idx}/{len(chunks)}..."

            pcm = synthesize_chunk_pcm(
                base_url=base_url,
                text=chunk,
                voice=voice,
                speed=speed,
                seed=int(seed) if seed not in (None, "") else None,
                style_prompt=style_prompt,
            )
            pcm_parts.append(pcm)
            if idx < len(chunks) and silence:
                pcm_parts.append(silence)

        full_pcm = b"".join(pcm_parts)
        wav_bytes = _pcm_to_wav_bytes(full_pcm)

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        raw_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(params.get("filename") or "").strip())
        if not raw_name:
            raw_name = f"cosyvoice3_{voice}_{int(time.time())}"
        if not raw_name.lower().endswith(".wav"):
            raw_name += ".wav"

        out_path = OUTPUT_DIR / raw_name
        out_path.write_bytes(wav_bytes)
        audio_duration = len(full_pcm) / (SAMPLE_RATE * SAMPLE_WIDTH * CHANNELS)
        elapsed = time.perf_counter() - t0

        with JOBS_LOCK:
            JOBS[job_id].update(
                {
                    "status": "done",
                    "filename": raw_name,
                    "audio_url": f"/outputs/{urllib.parse.quote(raw_name)}",
                    "duration_s": round(audio_duration, 2),
                    "elapsed_s": round(elapsed, 2),
                    "message": f"Done in {elapsed:.1f}s ({audio_duration:.1f}s audio)",
                }
            )
    except Exception as exc:
        with JOBS_LOCK:
            JOBS[job_id].update({"status": "error", "error": str(exc), "message": str(exc)})


class StudioHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        pass

    def _send_json(self, status: int, data: dict) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/" or path == "/index.html":
            if not UI_HTML_PATH.exists():
                self.send_error(HTTPStatus.NOT_FOUND, "web_ui.html not found")
                return
            html = UI_HTML_PATH.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return

        if path == "/logo.svg":
            if not LOGO_SVG_PATH.exists():
                self.send_error(HTTPStatus.NOT_FOUND, "logo.svg not found")
                return
            svg = LOGO_SVG_PATH.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "image/svg+xml; charset=utf-8")
            self.send_header("Content-Length", str(len(svg)))
            self.end_headers()
            self.wfile.write(svg)
            return

        if path == "/api/health":
            url = (qs.get("url") or [""])[0]
            if not url:
                self._send_json(400, {"error": "url query param required"})
                return
            status, data = health_check(url)
            self._send_json(200 if status == 200 else 502, {"http_status": status, "data": data})
            return

        if path == "/api/voices":
            url = (qs.get("url") or [""])[0]
            if not url:
                self._send_json(400, {"error": "url query param required"})
                return
            status, data = list_voices(url)
            self._send_json(200 if status == 200 else 502, {"http_status": status, "data": data})
            return

        if path == "/api/voice-sample":
            url = (qs.get("url") or [""])[0]
            voice_id = (qs.get("voice_id") or [""])[0]
            if not url or not voice_id:
                self.send_error(HTTPStatus.BAD_REQUEST, "url and voice_id required")
                return
            try:
                base = _normalize_base_url(url)
                target = f"{base}/v1/voices/{urllib.parse.quote(voice_id)}/sample"
                with urllib.request.urlopen(target, timeout=30) as resp:
                    wav_data = resp.read()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(len(wav_data)))
                self.end_headers()
                self.wfile.write(wav_data)
            except Exception as exc:
                self.send_error(HTTPStatus.BAD_GATEWAY, str(exc))
            return

        if path == "/api/job":
            job_id = (qs.get("id") or [""])[0]
            with JOBS_LOCK:
                job = JOBS.get(job_id)
            if not job:
                self._send_json(404, {"error": "Job not found"})
                return
            self._send_json(200, job)
            return

        if path == "/api/outputs":
            OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
            files = []
            for p in sorted(OUTPUT_DIR.glob("*.wav"), key=lambda x: x.stat().st_mtime, reverse=True):
                st = p.stat()
                files.append(
                    {
                        "name": p.name,
                        "size_kb": round(st.st_size / 1024, 1),
                        "mtime": int(st.st_mtime),
                        "url": f"/outputs/{urllib.parse.quote(p.name)}",
                    }
                )
            self._send_json(200, {"files": files})
            return

        if path.startswith("/outputs/"):
            fname = urllib.parse.unquote(path[len("/outputs/") :])
            if not SAFE_FILENAME_RE.match(fname):
                self.send_error(HTTPStatus.BAD_REQUEST, "Invalid filename")
                return
            fpath = OUTPUT_DIR / fname
            if not fpath.is_file():
                self.send_error(HTTPStatus.NOT_FOUND, "File not found")
                return
            data = fpath.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self) -> None:
        path = urllib.parse.urlparse(self.path).path

        if path == "/api/synthesize":
            body = self._read_json()
            if not body.get("url") or not body.get("text"):
                self._send_json(400, {"error": "url and text are required"})
                return
            job_id = uuid.uuid4().hex[:12]
            cancel_ev = threading.Event()
            with JOBS_LOCK:
                JOB_CANCELS[job_id] = cancel_ev
                JOBS[job_id] = {
                    "id": job_id,
                    "status": "queued",
                    "current_chunk": 0,
                    "total_chunks": 0,
                    "message": "Queued...",
                }
            t = threading.Thread(target=_run_synthesis_job, args=(job_id, body), daemon=True)
            t.start()
            self._send_json(200, {"job_id": job_id})
            return

        if path == "/api/cancel":
            body = self._read_json()
            job_id = body.get("job_id") or ""
            with JOBS_LOCK:
                ev = JOB_CANCELS.get(job_id)
            if ev:
                ev.set()
            self._send_json(200, {"status": "cancelling"})
            return

        if path == "/api/clone-voice":
            body = self._read_json()
            url = body.get("url") or ""
            if not url:
                self._send_json(400, {"error": "url is required"})
                return
            base = _normalize_base_url(url)
            payload = {
                "voice_id": body.get("voice_id"),
                "display_name": body.get("display_name"),
                "gender": body.get("gender", "custom"),
                "description": body.get("description", ""),
                "filename": body.get("filename", "sample.wav"),
                "audio_base64": body.get("audio_base64", ""),
            }
            status, data = _http_json("POST", f"{base}/v1/voices", payload=payload, timeout=120)
            self._send_json(200 if status in (200, 201) else 502, {"http_status": status, "data": data})
            return

        if path == "/api/delete-voice":
            body = self._read_json()
            url = body.get("url") or ""
            voice_id = body.get("voice_id") or ""
            if not url or not voice_id:
                self._send_json(400, {"error": "url and voice_id are required"})
                return
            base = _normalize_base_url(url)
            status, data = _http_json("DELETE", f"{base}/v1/voices/{urllib.parse.quote(voice_id)}", timeout=30)
            self._send_json(200 if status == 200 else 502, {"http_status": status, "data": data})
            return

        if path == "/api/delete-output":
            body = self._read_json()
            fname = body.get("filename") or ""
            if not SAFE_FILENAME_RE.match(fname):
                self._send_json(400, {"error": "Invalid filename"})
                return
            fpath = OUTPUT_DIR / fname
            if fpath.is_file():
                fpath.unlink()
            self._send_json(200, {"status": "deleted"})
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not found")


def main() -> int:
    parser = argparse.ArgumentParser(description="Bangla CosyVoice3 Local Web Studio")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host")
    parser.add_argument("--port", type=int, default=7860, help="Bind port")
    parser.add_argument("--no-browser", action="store_true", help="Do not open browser automatically")
    args = parser.parse_args()

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((args.host, args.port), StudioHandler)
    url = f"http://{args.host}:{args.port}"
    print(f"Bangla CosyVoice3 Studio running at {url}")
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
