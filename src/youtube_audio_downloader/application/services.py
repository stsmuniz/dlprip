"""Casos de uso consumidos pela UI. Não conhece controles Flet (§9.1)."""

import asyncio
import dataclasses
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from youtube_audio_downloader.application.download_queue import AudioDownloader, DownloadQueue
from youtube_audio_downloader.application.search import SearchSession
from youtube_audio_downloader.domain.errors import DependencyError, InvalidInputError
from youtube_audio_downloader.domain.jobs import DownloadBatch, DownloadJob
from youtube_audio_downloader.domain.models import (
    AppSettings,
    AudioProfile,
    CookieConfig,
    Playlist,
    PreviewSource,
    Video,
    unavailable_reason,
)
from youtube_audio_downloader.infrastructure.cookies import CookieCheck, check_cookies
from youtube_audio_downloader.infrastructure.diagnostics import DependencyDiagnostics, DependencyReport
from youtube_audio_downloader.infrastructure.filesystem import (
    FolderCheck,
    open_in_file_manager,
    validate_output_dir,
)
from youtube_audio_downloader.infrastructure.ytdlp.options import ToolPaths

log = logging.getLogger("yad.services")


class SettingsRepository(Protocol):
    def load(self) -> AppSettings: ...
    def save(self, settings: AppSettings) -> None: ...


class YouTubeGateway(Protocol):
    def search(self, query: str, limit: int) -> list[Video]: ...
    def get_video(self, url: str) -> Video: ...
    def get_playlist(self, url: str) -> Playlist: ...
    def get_preview_source(self, url: str) -> PreviewSource: ...


class SettingsService:
    def __init__(self, repository: SettingsRepository):
        self._repo = repository
        self._current = repository.load()

    @property
    def current(self) -> AppSettings:
        return self._current

    def save(self, settings: AppSettings) -> AppSettings:
        normalized = AppSettings.from_dict(settings.to_dict())
        self._repo.save(normalized)
        self._current = normalized
        return normalized

    def updated(self, **changes) -> AppSettings:
        """Cria uma cópia alterada, sem salvar."""
        return dataclasses.replace(self._current, **changes)


class AppServices:
    """Raiz de composição dos serviços; operações bloqueantes expostas como async (RNF-001)."""

    def __init__(
        self,
        settings: SettingsService,
        diagnostics: DependencyDiagnostics,
        gateway_factory: Callable[[ToolPaths, CookieConfig | None], YouTubeGateway],
        downloader_factory: Callable[[ToolPaths, CookieConfig | None], AudioDownloader],
    ):
        self.settings = settings
        self._diagnostics = diagnostics
        self._gateway_factory = gateway_factory
        self.last_report: DependencyReport | None = None
        self.queue = DownloadQueue(lambda: downloader_factory(self.tools, self.cookies))

    @property
    def tools(self) -> ToolPaths:
        return ToolPaths.from_report(self.last_report)

    @property
    def cookies(self) -> CookieConfig | None:
        """Fonte de cookies consentida nas configurações (referência, nunca conteúdo)."""
        return CookieConfig.from_settings(self.settings.current)

    def _gateway(self) -> YouTubeGateway:
        return self._gateway_factory(self.tools, self.cookies)

    async def test_cookies(self, cfg: CookieConfig) -> CookieCheck:
        return await asyncio.to_thread(check_cookies, cfg)

    async def run_diagnostics(self) -> DependencyReport:
        self.last_report = await asyncio.to_thread(self._diagnostics.inspect)
        return self.last_report

    async def _ensure_report(self) -> DependencyReport:
        return self.last_report or await self.run_diagnostics()

    async def check_folder(self, path: str | Path) -> FolderCheck:
        return await asyncio.to_thread(validate_output_dir, path)

    async def save_settings(self, settings: AppSettings) -> AppSettings:
        return await asyncio.to_thread(self.settings.save, settings)

    # --- pesquisa --------------------------------------------------------------------
    async def search(self, query: str, limit: int) -> list[Video]:
        await self._ensure_report()
        return await asyncio.to_thread(self._gateway().search, query, limit)

    def new_search(self, query: str) -> SearchSession:
        return SearchSession(self.search, query, self.settings.current.initial_search_limit)

    # --- vídeo -----------------------------------------------------------------------
    async def inspect_video(self, url: str) -> Video:
        await self._ensure_report()
        return await asyncio.to_thread(self._gateway().get_video, url)

    async def preview_source(self, url: str) -> PreviewSource:
        """URL de mídia buscada no momento da reprodução; nunca armazenada (§11.1)."""
        await self._ensure_report()
        return await asyncio.to_thread(self._gateway().get_preview_source, url)

    async def _preflight(self, output_dir: str | Path) -> Path:
        report = await self.run_diagnostics()
        missing = [i.name for i in report.items if i.required and not i.available]
        if missing:
            raise DependencyError(
                "Dependências ausentes: " + ", ".join(missing) + ". Abra o diagnóstico nas configurações."
            )
        return (await self.check_folder(output_dir)).path  # revalida: a pasta pode ter mudado

    async def start_download(self, video: Video, output_dir: str | Path, profile: AudioProfile) -> DownloadJob:
        return self.queue.enqueue(video, await self._preflight(output_dir), profile)

    # --- playlist ------------------------------------------------------------------
    async def get_playlist(self, url: str) -> Playlist:
        await self._ensure_report()
        return await asyncio.to_thread(self._gateway().get_playlist, url)

    async def start_batch(self, title: str, videos: list[Video], output_dir: str | Path,
                          profile: AudioProfile) -> DownloadBatch:
        """Uma pasta por lote; ignora indisponíveis e repetidos (mesmo vídeo duas vezes)."""
        folder = await self._preflight(output_dir)
        seen: set[str] = set()
        selected = []
        for video in videos:
            if unavailable_reason(video) or video.key in seen:
                continue
            seen.add(video.key)
            selected.append(video)
        if not selected:
            raise InvalidInputError("Nenhum item disponível foi selecionado.")
        return self.queue.enqueue_batch(title, selected, folder, profile)

    async def open_folder(self, path: Path) -> None:
        await asyncio.to_thread(open_in_file_manager, path)
