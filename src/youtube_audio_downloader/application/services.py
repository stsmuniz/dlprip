"""Casos de uso consumidos pela UI. Não conhece controles Flet (§9.1)."""

import asyncio
import dataclasses
from pathlib import Path
from typing import Protocol

from youtube_audio_downloader.domain.models import AppSettings
from youtube_audio_downloader.infrastructure.diagnostics import DependencyDiagnostics, DependencyReport
from youtube_audio_downloader.infrastructure.filesystem import FolderCheck, validate_output_dir


class SettingsRepository(Protocol):
    def load(self) -> AppSettings: ...
    def save(self, settings: AppSettings) -> None: ...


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

    def __init__(self, settings: SettingsService, diagnostics: DependencyDiagnostics):
        self.settings = settings
        self._diagnostics = diagnostics
        self.last_report: DependencyReport | None = None

    async def run_diagnostics(self) -> DependencyReport:
        self.last_report = await asyncio.to_thread(self._diagnostics.inspect)
        return self.last_report

    async def check_folder(self, path: str | Path) -> FolderCheck:
        return await asyncio.to_thread(validate_output_dir, path)

    async def save_settings(self, settings: AppSettings) -> AppSettings:
        return await asyncio.to_thread(self.settings.save, settings)
