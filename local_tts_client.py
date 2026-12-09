"""Local client for Bangla CosyVoice3 TTS Server running via Cloudflare Tunnel.

Uses only the Python standard library so it works out of the box on Windows/macOS/Linux.
Supports health checks, listing demo/cloned voices, zero-shot voice cloning,
style/emotion instructions, and long-script chunked synthesis into 24 kHz mono WAV.
"""

from __future__ import annotations

import argparse
import array
import base64
import json
import math
import re
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request
import wave
from pathlib import Path
from typing import Iterator

SAMPLE_RATE = 24000
SAMPLE_WIDTH = 2  # int16 little-endian
CHANNELS = 1

_ORIG_GETADDRINFO = socket.getaddrinfo
_DOH_CACHE: dict[str, str] = {}


def _doh_resolve(host: str) -> str | None:
    if host in _DOH_CACHE:
        return _DOH_CACHE[host]
    for doh_url in (
        f"https://1.1.1.1/dns-query?name={urllib.parse.quote(host)}&type=A",
        f"https://8.8.8.8/resolve?name={urllib.parse.quote(host)}&type=A",
    ):
        try:
            req = urllib.request.Request(doh_url, headers={"Accept": "application/dns-json"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            for ans in data.get("Answer", []):
                if ans.get("type") == 1 and ans.get("data"):
                    ip = ans["data"]
                    _DOH_CACHE[host] = ip
                    return ip
        except Exception:
            continue
    return None


def _getaddrinfo_with_doh(host, port, family=0, type=0, proto=0, flags=0):
    try:
        return _ORIG_GETADDRINFO(host, port, family, type, proto, flags)
    except socket.gaierror:
        if isinstance(host, str) and host not in ("127.0.0.1", "localhost"):
            ip = _doh_resolve(host)
            if ip:
                return _ORIG_GETADDRINFO(ip, port, socket.AF_INET, type, proto, flags)
        raise


socket.getaddrinfo = _getaddrinfo_with_doh


def _normalize_base_url(url: str) -> str:
    url = (url or "").strip().rstrip("/")
    if not url:
        raise ValueError("Server URL is required.")
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url


def _http_json(
    method: str,
    url: str,
    payload: dict | None = None,
    timeout: int = 30,
    api_key: str | None = None,
) -> tuple[int, dict | str]:
    headers = {"Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(raw)
            except json.JSONDecodeError:
                return resp.status, raw
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, raw
    except urllib.error.URLError as exc:
        return 0, str(exc.reason)


def clean_pcm_chunk(
    pcm: bytes,
    sample_rate: int = SAMPLE_RATE,
    fade_in_ms: float = 8.0,
    fade_out_ms: float = 12.0,
) -> bytes:
    """Apply gentle cosine fade-in/fade-out on 16-bit mono PCM to avoid chunk clicks."""
    usable_len = len(pcm) & ~1
    if usable_len < 4:
        return pcm[:usable_len]

    samples = array.array("h")
    samples.frombytes(pcm[:usable_len])
    if sys.byteorder != "little":
        samples.byteswap()

    n = len(samples)
    fade_in = min(int(sample_rate * (fade_in_ms / 1000.0)), n // 4) if fade_in_ms > 0 else 0
    fade_out = min(int(sample_rate * (fade_out_ms / 1000.0)), n // 4) if fade_out_ms > 0 else 0

    for k in range(fade_in):
        gain = 0.5 * (1.0 - math.cos(math.pi * k / max(1, fade_in - 1)))
        samples[k] = int(round(samples[k] * gain))
    for k in range(fade_out):
        gain = 0.5 * (1.0 + math.cos(math.pi * k / max(1, fade_out - 1)))
        idx = n - fade_out + k
        samples[idx] = int(round(samples[idx] * gain))

    if sys.byteorder != "little":
        samples.byteswap()
    return samples.tobytes()


def split_script_into_chunks(text: str, max_chars: int = 380) -> list[str]:
    """Split long Bengali/English scripts at natural sentence boundaries."""
    text = re.sub(r"\r\n?", "\n", (text or "").strip())
    if not text:
        return []

    paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    sentence_re = re.compile(r"(?<=[।.!?])\s+|\n+")
    chunks: list[str] = []

    for para in paragraphs:
        sentences = [s.strip() for s in sentence_re.split(para) if s.strip()]
        current = ""
        for sent in sentences:
            if len(sent) > max_chars:
                if current:
                    chunks.append(current)
                    current = ""
                words = sent.split()
                buf = ""
                for w in words:
                    if len(buf) + len(w) + 1 <= max_chars:
                        buf = f"{buf} {w}".strip()
                    else:
                        if buf:
                            chunks.append(buf)
                        buf = w
                if buf:
                    current = buf
            elif not current:
                current = sent
            elif len(current) + 1 + len(sent) <= max_chars:
                current = f"{current} {sent}"
            else:
                chunks.append(current)
                current = sent
        if current:
            chunks.append(current)

    return chunks


def health_check(base_url: str, api_key: str | None = None) -> tuple[int, dict | str]:
    base = _normalize_base_url(base_url)
    return _http_json("GET", f"{base}/health", timeout=20, api_key=api_key)


def list_voices(base_url: str, api_key: str | None = None) -> tuple[int, dict | str]:
    base = _normalize_base_url(base_url)
    return _http_json("GET", f"{base}/v1/voices", timeout=30, api_key=api_key)


def clone_voice(
    base_url: str,
    voice_id: str,
    audio_path: str | Path,
    display_name: str = "",
    gender: str = "custom",
    description: str = "",
    api_key: str | None = None,
) -> tuple[int, dict | str]:
    base = _normalize_base_url(base_url)
    p = Path(audio_path)
    if not p.is_file():
        raise FileNotFoundError(f"Reference audio not found: {p}")
    audio_b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    payload = {
        "voice_id": voice_id,
        "display_name": display_name or voice_id,
        "gender": gender,
        "description": description or f"Cloned from {p.name}",
        "filename": p.name,
        "audio_base64": audio_b64,
    }
    return _http_json("POST", f"{base}/v1/voices", payload=payload, timeout=120, api_key=api_key)


def iter_chunk_pcm_frames(
    base_url: str,
    text: str,
    voice: str = "Bangla_Female_1",
    speed: float = 1.0,
    seed: int | None = None,
    style_prompt: str | None = None,
    api_key: str | None = None,
    timeout: int = 300,
) -> Iterator[bytes]:
    """Stream sample-aligned 16-bit PCM frames from POST /v1/audio/speech."""
    base = _normalize_base_url(base_url)
    payload: dict = {
        "input": text,
        "voice": voice,
        "speed": float(speed),
        "response_format": "pcm",
    }
    if seed is not None:
        payload["seed"] = int(seed)
    if style_prompt and style_prompt.strip():
        payload["style_prompt"] = style_prompt.strip()

    headers = {"Content-Type": "application/json", "Accept": "audio/pcm"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    req = urllib.request.Request(
        f"{base}/v1/audio/speech",
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    carry = b""
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        while True:
            block = resp.read(8192)
            if not block:
                break
            data = carry + block
            even = len(data) & ~1
            if even:
                yield data[:even]
            carry = data[even:]


def synthesize_chunk_pcm(
    base_url: str,
    text: str,
    voice: str = "Bangla_Female_1",
    speed: float = 1.0,
    seed: int | None = None,
    style_prompt: str | None = None,
    api_key: str | None = None,
) -> bytes:
    frames = list(
        iter_chunk_pcm_frames(
            base_url=base_url,
            text=text,
            voice=voice,
            speed=speed,
            seed=seed,
            style_prompt=style_prompt,
            api_key=api_key,
        )
    )
    return clean_pcm_chunk(b"".join(frames))


def synthesize_script(
    base_url: str,
    text: str,
    out_path: str | Path,
    voice: str = "Bangla_Female_1",
    speed: float = 1.0,
    seed: int | None = None,
    style_prompt: str | None = None,
    pause_ms: int = 250,
    max_chars: int = 380,
    api_key: str | None = None,
) -> Path:
    chunks = split_script_into_chunks(text, max_chars=max_chars)
    if not chunks:
        raise ValueError("Input text is empty.")

    silence = b"\x00\x00" * int(SAMPLE_RATE * (max(0, pause_ms) / 1000.0))
    pcm_parts: list[bytes] = []
    for idx, chunk in enumerate(chunks, start=1):
        print(f"  [{idx}/{len(chunks)}] Synthesizing ({len(chunk)} chars)...")
        pcm = synthesize_chunk_pcm(
            base_url=base_url,
            text=chunk,
            voice=voice,
            speed=speed,
            seed=seed,
            style_prompt=style_prompt,
            api_key=api_key,
        )
        pcm_parts.append(pcm)
        if idx < len(chunks) and silence:
            pcm_parts.append(silence)

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(SAMPLE_WIDTH)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(b"".join(pcm_parts))
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Bangla CosyVoice3 TTS CLI Client")
    parser.add_argument("--url", required=True, help="Kaggle Cloudflare Tunnel URL")
    parser.add_argument("--health", action="store_true", help="Check server health")
    parser.add_argument("--list-voices", action="store_true", help="List available voices")
    parser.add_argument("--clone-voice", metavar="VOICE_ID", help="Register a cloned voice ID")
    parser.add_argument("--ref-audio", help="Reference audio path for --clone-voice (1-30s)")
    parser.add_argument("--text", help="Text to synthesize")
    parser.add_argument("--file", help="Path to UTF-8 text file to synthesize")
    parser.add_argument("--voice", default="Bangla_Female_1", help="Voice ID")
    parser.add_argument("--style", default="", help="Optional CosyVoice3 style instruction")
    parser.add_argument("--speed", type=float, default=1.0, help="Speech speed (0.5-2.0)")
    parser.add_argument("--seed", type=int, default=None, help="Random seed")
    parser.add_argument("--pause-ms", type=int, default=250, help="Pause between chunks in ms")
    parser.add_argument("--out", default="output.wav", help="Output WAV file path")
    args = parser.parse_args()

    if args.health:
        status, data = health_check(args.url)
        print(f"HTTP {status}: {json.dumps(data, indent=2, ensure_ascii=False)}")
        return 0 if status == 200 else 1

    if args.list_voices:
        status, data = list_voices(args.url)
        if status != 200:
            print(f"Error HTTP {status}: {data}", file=sys.stderr)
            return 1
        for v in data.get("voices", []):
            print(f"- {v['id']} [{v.get('type','demo')}, {v.get('gender','')}, {v.get('duration_s','?')}s]: {v.get('description','')}")
        return 0

    if args.clone_voice:
        if not args.ref_audio:
            print("--ref-audio is required with --clone-voice", file=sys.stderr)
            return 1
        status, data = clone_voice(args.url, args.clone_voice, args.ref_audio)
        print(f"HTTP {status}: {json.dumps(data, indent=2, ensure_ascii=False)}")
        return 0 if status in (200, 201) else 1

    text = args.text
    if args.file:
        text = Path(args.file).read_text(encoding="utf-8")
    if not text:
        print("Provide --text or --file (or --health / --list-voices / --clone-voice).", file=sys.stderr)
        return 1

    out = synthesize_script(
        base_url=args.url,
        text=text,
        out_path=args.out,
        voice=args.voice,
        speed=args.speed,
        seed=args.seed,
        style_prompt=args.style or None,
        pause_ms=args.pause_ms,
    )
    print(f"Saved WAV to: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
