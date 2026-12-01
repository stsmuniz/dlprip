"""Construção de opções do yt-dlp. Único lugar que traduz AudioProfile → FFmpeg (§10.4)."""

from typing import Any

from youtube_audio_downloader.domain.models import AudioProfile, BitrateMode
from youtube_audio_downloader.infrastructure.logging_setup import YtDlpLogger

OUTPUT_TEMPLATE = "%(title)s [%(id)s].%(ext)s"


def base_options(js_runtime: str | None) -> dict[str, Any]:
    """Opções novas a cada operação; nunca compartilhar instâncias entre jobs (§9.4)."""
    opts: dict[str, Any] = {
        "quiet": True,
        "noprogress": True,
        "no_warnings": False,
        "logger": YtDlpLogger(),
        "noplaylist": True,
        "socket_timeout": 20,
    }
    if js_runtime:
        opts["js_runtimes"] = {js_runtime: {}}
    return opts


def audio_postprocessors(profile: AudioProfile) -> list[dict[str, Any]]:
    match profile.bitrate_mode:
        case BitrateMode.CBR:
            if not profile.bitrate_kbps:
                raise ValueError(f"Perfil {profile.id} CBR sem bitrate")
            quality = str(profile.bitrate_kbps)  # >10 → yt-dlp usa -b:a <N>k
        case BitrateMode.VBR:
            if profile.vbr_quality is None or not 0 <= profile.vbr_quality <= 10:
                raise ValueError(f"Perfil {profile.id} VBR com qualidade inválida")
            quality = str(profile.vbr_quality)  # 0..10 → yt-dlp usa -q:a
        case BitrateMode.ORIGINAL:
            return [{"key": "FFmpegExtractAudio", "preferredcodec": "best"}]
    return [{
        "key": "FFmpegExtractAudio",
        "preferredcodec": profile.output_format,
        "preferredquality": quality,
    }]


def download_options(js_runtime: str | None, profile: AudioProfile, output_dir: str) -> dict[str, Any]:
    opts = base_options(js_runtime)
    opts.update({
        "format": "bestaudio/best",
        "paths": {"home": output_dir},
        "outtmpl": {"default": OUTPUT_TEMPLATE},
        "restrictfilenames": False,
        "windowsfilenames": True,
        "overwrites": False,
        "postprocessors": audio_postprocessors(profile),
    })
    return opts
