"""Validação do arquivo final com ffprobe (RNF-010, RF-012)."""

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from youtube_audio_downloader.domain.errors import ConversionError, DependencyError

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@dataclass(frozen=True, slots=True)
class AudioProbe:
    codec: str
    stream_bitrate: int | None
    format_bitrate: int | None
    duration_seconds: float | None
    sample_rate: int | None
    channels: int | None


def _int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def parse_probe(data: dict) -> AudioProbe:
    audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    if audio is None:
        raise ConversionError("O arquivo gerado não contém faixa de áudio.")
    fmt = data.get("format", {})
    duration = fmt.get("duration") or audio.get("duration")
    return AudioProbe(
        codec=audio.get("codec_name", ""),
        stream_bitrate=_int(audio.get("bit_rate")),
        format_bitrate=_int(fmt.get("bit_rate")),
        duration_seconds=float(duration) if duration else None,
        sample_rate=_int(audio.get("sample_rate")),
        channels=_int(audio.get("channels")),
    )


def probe_audio(path: Path, ffprobe: str | None = None) -> AudioProbe:
    exe = ffprobe or shutil.which("ffprobe")
    if not exe:
        raise DependencyError("ffprobe não encontrado; não é possível validar o arquivo.")
    if not path.is_file() or path.stat().st_size == 0:
        raise ConversionError("O arquivo final não existe ou está vazio.")
    result = subprocess.run(
        [exe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True, text=True, timeout=60, creationflags=_NO_WINDOW,
        encoding="utf-8", errors="replace",
    )
    if result.returncode != 0:
        raise ConversionError("O arquivo final é inválido.", detail=result.stderr[-500:])
    return parse_probe(json.loads(result.stdout or "{}"))
