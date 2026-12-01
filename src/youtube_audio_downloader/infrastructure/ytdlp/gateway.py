"""Adaptador do yt-dlp para consulta de metadados e fonte de preview (§19 YouTubeGateway)."""

import logging
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qs, urlparse

import yt_dlp
from yt_dlp.utils import DownloadError, ExtractorError

from youtube_audio_downloader.domain.errors import (
    AppError,
    AuthenticationError,
    ContentUnavailableError,
    DependencyError,
    InvalidInputError,
    NetworkError,
    PreviewError,
)
from youtube_audio_downloader.domain.models import PreviewSource, Video
from youtube_audio_downloader.infrastructure.logging_setup import redact
from youtube_audio_downloader.infrastructure.ytdlp.options import base_options

log = logging.getLogger("yad.gateway")

PREVIEW_FORMAT = (
    "best[ext=mp4][vcodec!=none][acodec!=none][height<=720]"
    "/best[vcodec!=none][acodec!=none]/best"
)


def video_from_info(info: dict[str, Any]) -> Video:
    vid = str(info.get("id") or "")
    url = (
        info.get("webpage_url") or info.get("original_url")
        or (f"https://www.youtube.com/watch?v={vid}" if vid else "")
    )
    thumb = info.get("thumbnail")
    if not thumb:
        thumbs = [t for t in info.get("thumbnails") or [] if t.get("url")]
        thumb = thumbs[-1]["url"] if thumbs else None
    duration = info.get("duration")
    return Video(
        id=vid,
        title=info.get("title") or "(sem título)",
        webpage_url=url,
        channel=info.get("channel") or info.get("uploader"),
        duration_seconds=int(duration) if isinstance(duration, (int, float)) else None,
        thumbnail_url=thumb,
        availability=info.get("availability"),
    )


def translate_error(exc: Exception) -> AppError:
    detail = redact(str(exc))
    msg = detail.lower()
    if "unsupported url" in msg or "is not a valid url" in msg:
        return InvalidInputError("URL não suportada.", detail)
    if "sign in" in msg or "cookies" in msg or "login required" in msg:
        return AuthenticationError(detail=detail)
    if any(k in msg for k in ("private video", "video unavailable", "has been removed",
                              "not available", "blocked", "copyright", "members-only")):
        return ContentUnavailableError(detail=detail)
    if "ffmpeg" in msg or "ffprobe" in msg or "javascript runtime" in msg or "ejs" in msg:
        return DependencyError(detail=detail)
    if any(k in msg for k in ("http error 429", "timed out", "unable to download webpage",
                              "getaddrinfo", "connection", "http error 5")):
        return NetworkError(detail=detail)
    return AppError(detail=detail)


def _expiry(url: str) -> datetime | None:
    try:
        expire = parse_qs(urlparse(url).query).get("expire", [None])[0]
        return datetime.fromtimestamp(int(expire), UTC) if expire else None
    except (ValueError, OverflowError):
        return None


class YtDlpGateway:
    def __init__(self, js_runtime: str | None):
        self._js_runtime = js_runtime

    def _extract(self, url: str, extra: dict[str, Any] | None = None) -> dict[str, Any]:
        opts = base_options(self._js_runtime)
        opts.update(extra or {})
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
        except (DownloadError, ExtractorError) as exc:
            err = translate_error(exc)
            log.warning("extract falhou (%s): %s", type(err).__name__, err.detail)
            raise err from exc
        if not info:
            raise ContentUnavailableError()
        return ydl.sanitize_info(info)

    def get_video(self, url: str) -> Video:
        return video_from_info(self._extract(url))

    def get_preview_source(self, url: str) -> PreviewSource:
        info = self._extract(url, {"format": PREVIEW_FORMAT})
        media_url = info.get("url")
        if not media_url:
            raise PreviewError("Nenhum formato reproduzível encontrado para o preview.")
        return PreviewSource(
            video_id=str(info.get("id") or ""),
            selected_format=str(info.get("format_id") or ""),
            media_url=media_url,
            headers={k: str(v) for k, v in (info.get("http_headers") or {}).items()},
            expires_at=_expiry(media_url),
        )
