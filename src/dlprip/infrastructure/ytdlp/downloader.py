"""Download + conversão de áudio com validação do arquivo final (§19 AudioDownloader)."""

import errno
import logging
import shutil
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yt_dlp
from yt_dlp.cookies import CookieLoadError
from yt_dlp.utils import DownloadCancelled, DownloadError, PostProcessingError, sanitize_filename

from dlprip.domain.errors import (
    AppError,
    AuthenticationError,
    ConversionError,
    FileSystemError,
    JobCancelledError,
)
from dlprip.domain.jobs import CancelToken, JobStatus, ProgressEvent
from dlprip.domain.models import AudioProfile, CookieConfig
from dlprip.infrastructure.cookies import (
    COOKIE_LOAD_DETAIL,
    COOKIES_REJECTED_MESSAGE,
    NEEDS_LOGIN_MESSAGE,
    cookie_options,
    translate_cookie_error,
)
from dlprip.infrastructure.ffprobe import AudioProbe, probe_audio
from dlprip.infrastructure.filesystem import validate_output_dir
from dlprip.infrastructure.logging_setup import redact
from dlprip.infrastructure.ytdlp.gateway import ensure_single_media, translate_error
from dlprip.infrastructure.ytdlp.options import ToolPaths, download_options

log = logging.getLogger("dlprip.downloader")

ProgressCallback = Callable[[ProgressEvent], None]
PROGRESS_INTERVAL = 0.25  # s — limita a frequência de eventos para a UI (§15)
MAX_NAME_ATTEMPTS = 999
MAX_STEM_LENGTH = 180
_FORBIDDEN_CHARS = frozenset('<>:"/|?*' + chr(92) + "".join(map(chr, range(32))))


@dataclass(frozen=True, slots=True)
class DownloadResult:
    output_path: Path
    probe: AudioProbe


def safe_stem(name: str | None) -> str | None:
    """Nome de arquivo válido no Windows a partir de um texto livre; None se não sobrar nada."""
    if not name:
        return None
    stem = sanitize_filename(" ".join(name.split()), restricted=False)
    stem = "".join("_" if ch in _FORBIDDEN_CHARS else ch for ch in stem)
    stem = stem[:MAX_STEM_LENGTH].rstrip(" .")
    return stem or None


def unique_stem(output_dir: Path, stem: str, ext: str) -> str:
    """Evita sobrescrever arquivos existentes: acrescenta sufixo incremental (RNF-010)."""
    if not (output_dir / f"{stem}.{ext}").exists():
        return stem
    for n in range(2, MAX_NAME_ATTEMPTS + 1):
        candidate = f"{stem} ({n})"
        if not (output_dir / f"{candidate}.{ext}").exists():
            return candidate
    raise FileSystemError("Já existem arquivos demais com este nome na pasta.")


def validate_output(probe: AudioProbe, profile: AudioProfile, expected_seconds: float | None) -> None:
    if profile.output_format != "best" and probe.codec != profile.output_format:
        raise ConversionError(
            f"O arquivo final não está em {profile.output_format.upper()} (codec: {probe.codec})."
        )
    if not probe.duration_seconds or probe.duration_seconds <= 0:
        raise ConversionError("O arquivo final não tem duração válida.")
    if expected_seconds:
        tolerance = max(3.0, expected_seconds * 0.02)
        if abs(probe.duration_seconds - expected_seconds) > tolerance:
            raise ConversionError(
                "A duração do arquivo final não confere com a do vídeo; o arquivo pode estar incompleto.",
                detail=f"esperado={expected_seconds:.1f}s obtido={probe.duration_seconds:.1f}s",
            )


class YtDlpAudioDownloader:
    def __init__(
        self,
        tools: ToolPaths,
        temp_root: Path,
        ydl_factory: Callable[[dict[str, Any]], Any] = yt_dlp.YoutubeDL,
        probe: Callable[[Path, str | None], AudioProbe] = probe_audio,
        cookies: CookieConfig | None = None,
    ):
        self._tools = tools
        self._cookies = cookies
        self._temp_root = temp_root
        self._ydl_factory = ydl_factory
        self._probe = probe

    def download(
        self,
        video_url: str,
        output_dir: Path,
        profile: AudioProfile,
        progress_callback: ProgressCallback,
        cancel_token: CancelToken,
        file_stem: str | None = None,
    ) -> DownloadResult:
        """Baixa sem cookies; repete com cookies apenas se o conteúdo exigir login (§13).

        `file_stem` substitui o nome padrão (título do site), ex.: "Artista - Título".
        """
        try:
            return self._download_once(video_url, output_dir, profile, progress_callback,
                                       cancel_token, None, file_stem)
        except AuthenticationError as first:
            if self._cookies is None:
                raise AuthenticationError(NEEDS_LOGIN_MESSAGE, first.detail) from first
            cancel_token.raise_if_cancelled()
            log.info("conteúdo exige autenticação; repetindo com %s", self._cookies.describe())
            try:
                return self._download_once(video_url, output_dir, profile, progress_callback,
                                           cancel_token, self._cookies, file_stem)
            except AuthenticationError as second:
                if second.detail.startswith(COOKIE_LOAD_DETAIL):
                    raise
                raise AuthenticationError(COOKIES_REJECTED_MESSAGE, second.detail) from second

    def _options(self, profile, output_dir, work_dir, cookies, **kw) -> dict[str, Any]:
        opts = download_options(self._tools, profile, output_dir, work_dir, **kw)
        if cookies is not None:
            opts.update(cookie_options(cookies))  # StringIO novo por instância do yt-dlp
        return opts

    def _download_once(
        self,
        video_url: str,
        output_dir: Path,
        profile: AudioProfile,
        progress_callback: ProgressCallback,
        cancel_token: CancelToken,
        cookies: CookieConfig | None,
        file_stem: str | None = None,
    ) -> DownloadResult:
        validate_output_dir(output_dir)
        cancel_token.raise_if_cancelled()
        progress_callback(ProgressEvent(JobStatus.INSPECTING, detail="Consultando formatos"))

        work_dir = self._temp_root / uuid.uuid4().hex
        final_path: Path | None = None
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
            work_dir.mkdir(parents=True, exist_ok=True)

            hooks = _Hooks(progress_callback, cancel_token)
            opts = self._options(profile, output_dir, work_dir, cookies)
            with self._ydl_factory(opts) as ydl:
                info = ydl.extract_info(video_url, download=False)
                if not info:
                    raise AppError("Não foi possível obter as informações do vídeo.")
                info = ensure_single_media(info)  # nunca baixar uma coleção inteira por engano
                if info.get("_type") in ("url", "url_transparent"):
                    info = ensure_single_media(
                        ydl.extract_info(info.get("url") or video_url, download=False))
                cancel_token.raise_if_cancelled()
                default_name = safe_stem(file_stem) or Path(ydl.prepare_filename(info)).stem

            ext = profile.output_format if profile.output_format != "best" else "%(ext)s"
            stem = unique_stem(output_dir, default_name, ext) if ext != "%(ext)s" else default_name
            opts = self._options(profile, output_dir, work_dir, cookies,
                                 outtmpl=stem.replace("%", "%%") + ".%(ext)s")
            opts["progress_hooks"] = [hooks.on_download]
            opts["postprocessor_hooks"] = [hooks.on_postprocess]
            with self._ydl_factory(opts) as ydl:
                result = ydl.process_ie_result(info, download=True)

            downloads = (result or {}).get("requested_downloads") or []
            if not downloads or not downloads[0].get("filepath"):
                raise ConversionError("O download terminou sem gerar arquivo.")
            final_path = Path(downloads[0]["filepath"])
            cancel_token.raise_if_cancelled()

            progress_callback(ProgressEvent(JobStatus.POSTPROCESSING, detail="Validando arquivo"))
            probe = self._probe(final_path, self._tools.ffprobe)
            validate_output(probe, profile, info.get("duration"))
            log.info("download concluído id=%s perfil=%s arquivo=%s",
                     info.get("id"), profile.id, final_path.name)
            return DownloadResult(final_path, probe)

        except (DownloadCancelled, JobCancelledError) as exc:
            _discard(final_path)
            raise JobCancelledError() from exc
        except CookieLoadError as exc:
            _discard(final_path)
            raise translate_cookie_error(exc, cookies) from None
        except PostProcessingError as exc:
            _discard(final_path)
            raise ConversionError(detail=redact(str(exc))) from exc
        except DownloadError as exc:
            _discard(final_path)
            cause = (getattr(exc, "exc_info", None) or (None, None, None))[1]
            if isinstance(cause, DownloadCancelled):
                raise JobCancelledError() from exc
            raise translate_error(exc) from exc
        except OSError as exc:
            _discard(final_path)
            if exc.errno == errno.ENOSPC:
                raise FileSystemError("Disco cheio. Libere espaço ou escolha outra pasta.") from exc
            raise FileSystemError(detail=redact(repr(exc))) from exc
        except AppError:
            _discard(final_path)  # arquivo inválido nunca é apresentado como final (T-09)
            raise
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)


def _discard(path: Path | None) -> None:
    if path is not None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            log.warning("não foi possível remover arquivo inválido/cancelado: %s", path.name)


class _Hooks:
    """Traduz hooks do yt-dlp em ProgressEvent; checa cancelamento a cada chamada."""

    def __init__(self, callback: ProgressCallback, token: CancelToken):
        self._cb = callback
        self._token = token
        self._last = 0.0

    def _check_cancel(self) -> None:
        if self._token.cancelled:
            raise DownloadCancelled("cancelado pelo usuário")

    def on_download(self, d: dict[str, Any]) -> None:
        self._check_cancel()
        status = d.get("status")
        if status == "downloading":
            now = time.monotonic()
            if now - self._last < PROGRESS_INTERVAL:
                return
            self._last = now
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            done = d.get("downloaded_bytes") or 0
            self._cb(ProgressEvent(
                JobStatus.DOWNLOADING,
                fraction=min(done / total, 1.0) if total else None,
                speed_bps=d.get("speed"),
                eta_seconds=int(d["eta"]) if d.get("eta") is not None else None,
            ))
        elif status == "finished":
            self._cb(ProgressEvent(JobStatus.DOWNLOADING, fraction=1.0))

    def on_postprocess(self, d: dict[str, Any]) -> None:
        self._check_cancel()
        if d.get("status") == "started" and d.get("postprocessor") == "ExtractAudio":
            self._cb(ProgressEvent(JobStatus.POSTPROCESSING, detail="Convertendo áudio"))
