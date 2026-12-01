"""Adaptador do yt-dlp para consulta de metadados e fonte de preview (§19 YouTubeGateway)."""

import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qs, urlparse

import yt_dlp
from yt_dlp.networking import Request
from yt_dlp.networking.exceptions import HTTPError, RequestError
from yt_dlp.cookies import CookieLoadError
from yt_dlp.utils import DownloadError, ExtractorError

from youtube_audio_downloader.domain.errors import (
    AppError,
    AuthenticationError,
    ContentUnavailableError,
    DependencyError,
    InvalidInputError,
    MultipleItemsError,
    NetworkError,
    PreviewError,
)
from youtube_audio_downloader.domain.models import CookieConfig, Playlist, PreviewSource, Video
from youtube_audio_downloader.infrastructure.cookies import (
    COOKIE_LOAD_DETAIL,
    COOKIES_REJECTED_MESSAGE,
    NEEDS_LOGIN_MESSAGE,
    cookie_options,
    translate_cookie_error,
)
from youtube_audio_downloader.infrastructure.logging_setup import redact
from youtube_audio_downloader.infrastructure.ytdlp.options import ToolPaths, base_options

log = logging.getLogger("yad.gateway")

PREVIEW_FORMAT = (
    "best[ext=mp4][vcodec!=none][acodec!=none][height<=720]"
    "/best[vcodec!=none][acodec!=none]/best"
)

# O YouTube pode responder 403 por alguns segundos a uma URL de mídia recém-emitida.
# O download do yt-dlp tolera isso com retries; o player embutido não. Por isso o preview
# só é entregue depois que a URL responde 2xx.
PREVIEW_READY_TIMEOUT = 12.0
PREVIEW_READY_INTERVAL = 0.75
_RETRYABLE_STATUS = {403, 429, None}
PREVIEW_NOT_READY_MESSAGE = (
    "O site não liberou o vídeo para o player embutido a tempo. "
    "Tente novamente ou use “Abrir no navegador”."
)


PLAYLIST_LIMIT = 500  # §22: playlists grandes — listagem limitada
MULTIPLE_ITEMS_MESSAGE = "Este link contém vários itens (playlist ou coleção)."
LIVE_MESSAGE = "Transmissões ao vivo em andamento não são suportadas."


def pick_thumbnail(info: dict[str, Any], preferred_width: int | None = None) -> str | None:
    """Maior miniatura por padrão; com `preferred_width`, a menor que atinge essa largura."""
    thumbs = [t for t in info.get("thumbnails") or [] if t.get("url")]
    if preferred_width and thumbs:
        wide_enough = [t for t in thumbs if (t.get("width") or 0) >= preferred_width]
        if wide_enough:
            return min(wide_enough, key=lambda t: t.get("width") or 0)["url"]
    if info.get("thumbnail"):
        return info["thumbnail"]
    return thumbs[-1]["url"] if thumbs else None


def video_from_info(
    info: dict[str, Any],
    fallback_url: str | None = None,
    thumbnail_width: int | None = None,
) -> Video:
    vid = str(info.get("id") or "")
    extractor = info.get("extractor_key") or info.get("ie_key") or info.get("extractor")
    is_youtube = str(extractor or "").lower().startswith("youtube")
    flat_url = info.get("url") if info.get("_type") in ("url", "url_transparent") else None
    url = (
        info.get("webpage_url") or info.get("original_url") or flat_url or fallback_url
        or (f"https://www.youtube.com/watch?v={vid}" if vid and is_youtube else "")
    )
    duration = info.get("duration")
    views = info.get("view_count")
    return Video(
        id=vid,
        title=info.get("title") or "(sem título)",
        webpage_url=url,
        channel=info.get("channel") or info.get("uploader") or info.get("artist"),
        duration_seconds=int(duration) if isinstance(duration, (int, float)) else None,
        thumbnail_url=pick_thumbnail(info, thumbnail_width),
        availability=info.get("availability"),
        extractor=extractor,
        is_live=bool(info.get("is_live") or info.get("live_status") == "is_live"),
        view_count=int(views) if isinstance(views, (int, float)) else None,
    )


def ensure_single_media(info: dict[str, Any]) -> dict[str, Any]:
    """Recusa playlists/coleções e lives; devolve a entrada única quando houver só uma."""
    if info.get("_type") in ("playlist", "multi_video") or info.get("entries") is not None:
        entries = [e for e in info.get("entries") or [] if e]
        if len(entries) != 1:
            raise MultipleItemsError(MULTIPLE_ITEMS_MESSAGE)
        info = entries[0]
    if info.get("is_live") or info.get("live_status") == "is_live":
        raise InvalidInputError(LIVE_MESSAGE)
    return info


def translate_error(exc: Exception) -> AppError:
    detail = redact(str(exc))
    msg = detail.lower()
    if "unsupported url" in msg or "is not a valid url" in msg:
        return InvalidInputError(
            "Nenhuma mídia compatível foi encontrada neste link (site não suportado pelo yt-dlp).",
            detail,
        )
    if "drm" in msg:  # §5: sem bypass de DRM
        return ContentUnavailableError("Conteúdo protegido por DRM não é suportado.", detail)
    if "http error 404" in msg or "http error 410" in msg:
        return ContentUnavailableError("Link não encontrado (erro 404). Confira o endereço.", detail)
    if "http error 403" in msg:
        return ContentUnavailableError("O site negou o acesso a este conteúdo (erro 403).", detail)
    if "requested format is not available" in msg or "no video formats found" in msg:
        return ContentUnavailableError("Nenhum formato de mídia disponível para este link.", detail)
    if "sign in" in msg or "cookies" in msg or "login required" in msg:
        return AuthenticationError(detail=detail)
    if any(k in msg for k in ("private video", "unavailable", "has been removed", "does not exist",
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
    def __init__(
        self,
        tools: ToolPaths,
        cookies: CookieConfig | None = None,
        media_status: Callable[[str, dict[str, str]], int | None] | None = None,
        sleep: Callable[[float], None] = time.sleep,
        ready_timeout: float = PREVIEW_READY_TIMEOUT,
    ):
        self._tools = tools
        self._cookies = cookies
        self._media_status = media_status or self._http_status
        self._sleep = sleep
        self._ready_timeout = ready_timeout

    def _http_status(self, url: str, headers: dict[str, str]) -> int | None:
        """Pede só 2 bytes pela pilha de rede do yt-dlp. Nunca registra a URL."""
        try:
            with yt_dlp.YoutubeDL(base_options(self._tools)) as ydl:
                response = ydl.urlopen(Request(url, headers={**headers, "Range": "bytes=0-1"}))
                status = response.status
                response.close()
                return status
        except HTTPError as exc:
            return exc.status
        except RequestError:
            return None

    def _wait_until_playable(self, url: str, headers: dict[str, str]) -> None:
        if not url.lower().startswith(("http://", "https://")):
            return  # protocolos não-HTTP: deixa o player decidir
        start = time.monotonic()
        attempts = 0
        while True:
            attempts += 1
            status = self._media_status(url, headers)
            if status is not None and 200 <= status < 300:
                if attempts > 1:
                    log.info("mídia do preview liberada após %.1fs (%d tentativas)",
                             time.monotonic() - start, attempts)
                return
            if status not in _RETRYABLE_STATUS:
                raise PreviewError(f"O site recusou a mídia do preview (HTTP {status}).")
            if time.monotonic() - start >= self._ready_timeout:
                log.warning("mídia do preview não liberada em %.0fs (último status %s)",
                            self._ready_timeout, status)
                raise PreviewError(PREVIEW_NOT_READY_MESSAGE)
            self._sleep(PREVIEW_READY_INTERVAL)

    def _extract(self, url: str, extra: dict[str, Any] | None = None) -> dict[str, Any]:
        """Consulta sem cookies; repete com cookies apenas se o conteúdo exigir login (§13)."""
        try:
            return self._extract_once(url, extra, None)
        except AuthenticationError as first:
            if self._cookies is None:
                raise AuthenticationError(NEEDS_LOGIN_MESSAGE, first.detail) from first
            log.info("conteúdo exige autenticação; repetindo com %s", self._cookies.describe())
            try:
                return self._extract_once(url, extra, self._cookies)
            except AuthenticationError as second:
                if second.detail.startswith(COOKIE_LOAD_DETAIL):
                    raise
                raise AuthenticationError(COOKIES_REJECTED_MESSAGE, second.detail) from second

    def _extract_once(self, url: str, extra: dict[str, Any] | None,
                      cookies: CookieConfig | None) -> dict[str, Any]:
        opts = base_options(self._tools)
        opts.update(extra or {})
        if cookies is not None:
            opts.update(cookie_options(cookies))
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
        except CookieLoadError as exc:
            err = translate_cookie_error(exc, cookies)
            log.warning("cookies não carregados: %s", err.detail)
            raise err from None
        except (DownloadError, ExtractorError) as exc:
            err = translate_error(exc)
            log.warning("extract falhou (%s): %s", type(err).__name__, err.detail)
            raise err from exc
        if not info:
            raise ContentUnavailableError()
        return ydl.sanitize_info(info)

    def get_video(self, url: str) -> Video:
        info = ensure_single_media(self._extract(url))
        if info.get("_type") in ("url", "url_transparent"):  # entrada "flat" de coleção
            info = ensure_single_media(self._extract(info.get("url") or info.get("webpage_url") or url))
        return video_from_info(info, fallback_url=url)

    def search(self, query: str, limit: int) -> list[Video]:
        """Pesquisa no YouTube em modo flat (só os campos dos cartões, §10.1)."""
        terms = " ".join(query.split())
        if not terms:
            raise InvalidInputError("Digite termos de pesquisa.")
        info = self._extract(f"ytsearch{int(limit)}:{terms}", {"extract_flat": True, "noplaylist": False})
        entries = [e for e in info.get("entries") or [] if e and e.get("id")]
        return [video_from_info(e, thumbnail_width=360) for e in entries]

    def get_playlist(self, url: str, limit: int = PLAYLIST_LIMIT) -> Playlist:
        """Listagem leve (flat) da coleção; itens indisponíveis são mantidos e sinalizados."""
        info = self._extract(url, {"noplaylist": False, "extract_flat": "in_playlist",
                                   "playlistend": limit})
        if info.get("_type") not in ("playlist", "multi_video") and info.get("entries") is None:
            raise InvalidInputError("Este link não é uma playlist ou coleção.")
        raw = list(info.get("entries") or [])
        entries = tuple(
            video_from_info(e, thumbnail_width=160) if e
            else Video(id=f"indisponivel-{i}", title="(item indisponível)", webpage_url="",
                       availability="unavailable")
            for i, e in enumerate(raw)
        )
        count = info.get("playlist_count")
        return Playlist(
            id=str(info.get("id") or ""),
            title=info.get("title") or "(playlist sem título)",
            webpage_url=info.get("webpage_url") or url,
            entries=entries,
            entry_count=int(count) if isinstance(count, int) else None,
            channel=info.get("channel") or info.get("uploader"),
            thumbnail_url=pick_thumbnail(info, 320),
            truncated=len(raw) >= limit and (count is None or count > len(raw)),
        )

    def get_preview_source(self, url: str) -> PreviewSource:
        info = ensure_single_media(self._extract(url, {"format": PREVIEW_FORMAT}))
        media_url = info.get("url")
        if not media_url:
            raise PreviewError("Nenhum formato reproduzível encontrado para o preview.")
        headers = {k: str(v) for k, v in (info.get("http_headers") or {}).items()}
        self._wait_until_playable(media_url, headers)
        return PreviewSource(
            video_id=str(info.get("id") or ""),
            selected_format=str(info.get("format_id") or ""),
            media_url=media_url,
            headers=headers,
            expires_at=_expiry(media_url),
        )
