"""Construção de opções do yt-dlp. Único lugar que traduz AudioProfile → FFmpeg (§10.4)."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dlprip.domain.models import AudioProfile, BitrateMode
from dlprip.infrastructure.diagnostics import DependencyReport
from dlprip.infrastructure.logging_setup import YtDlpLogger

OUTPUT_TEMPLATE = "%(title)s [%(id)s].%(ext)s"


@dataclass(frozen=True, slots=True)
class ToolPaths:
    """Ferramentas externas detectadas pelo diagnóstico."""

    js_runtime: str | None = None
    ffmpeg: str | None = None
    ffprobe: str | None = None
    js_runtime_path: str | None = None  # sem ele o yt-dlp procuraria só no PATH

    @classmethod
    def from_report(cls, report: DependencyReport | None) -> "ToolPaths":
        if report is None:
            return cls()

        def path(name: str) -> str | None:
            item = report.get(name)
            return item.path if item and item.available else None

        return cls(js_runtime=report.js_runtime, ffmpeg=path("ffmpeg"), ffprobe=path("ffprobe"),
                   js_runtime_path=path("runtime JS") if report.js_runtime else None)


def base_options(tools: ToolPaths) -> dict[str, Any]:
    """Opções novas a cada operação; nunca compartilhar instâncias entre jobs (§9.4)."""
    opts: dict[str, Any] = {
        "quiet": True,
        "noprogress": True,
        "no_warnings": False,
        "logger": YtDlpLogger(),
        "noplaylist": True,
        "extract_flat": "in_playlist",  # coleções não são resolvidas item a item ao consultar
        "socket_timeout": 20,
        "color": {"stdout": "no_color", "stderr": "no_color"},  # sem códigos ANSI no log
    }
    if tools.js_runtime:
        config = {"path": tools.js_runtime_path} if tools.js_runtime_path else {}
        opts["js_runtimes"] = {tools.js_runtime: config}
    if tools.ffmpeg:
        opts["ffmpeg_location"] = str(Path(tools.ffmpeg).parent)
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


def download_options(
    tools: ToolPaths,
    profile: AudioProfile,
    output_dir: str | Path,
    temp_dir: str | Path | None = None,
    outtmpl: str = OUTPUT_TEMPLATE,
) -> dict[str, Any]:
    opts = base_options(tools)
    paths = {"home": str(output_dir)}
    if temp_dir is not None:
        paths["temp"] = str(temp_dir)  # intermediários ficam fora da pasta do usuário
    opts.update({
        "format": "bestaudio/best",
        "paths": paths,
        "outtmpl": {"default": outtmpl},
        "restrictfilenames": False,
        "windowsfilenames": True,
        "overwrites": False,
        "continuedl": False,
        "postprocessors": audio_postprocessors(profile),
    })
    return opts
