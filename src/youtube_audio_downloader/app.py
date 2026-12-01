"""Raiz de composição e ponto de entrada Flet."""

import logging

import flet as ft

from youtube_audio_downloader.application.services import AppServices, SettingsService
from youtube_audio_downloader.config.defaults import (
    APP_NAME,
    APP_VERSION,
    config_dir,
    log_dir,
    temp_dir,
)
from youtube_audio_downloader.infrastructure.diagnostics import DependencyDiagnostics
from youtube_audio_downloader.infrastructure.logging_setup import configure_logging
from youtube_audio_downloader.infrastructure.settings_repository import JsonSettingsRepository
from youtube_audio_downloader.infrastructure.ytdlp.downloader import YtDlpAudioDownloader
from youtube_audio_downloader.infrastructure.ytdlp.gateway import YtDlpGateway
from youtube_audio_downloader.ui.shell import AppShell

log = logging.getLogger("yad.app")


def build_services() -> AppServices:
    return AppServices(
        SettingsService(JsonSettingsRepository(config_dir())),
        DependencyDiagnostics(),
        gateway_factory=lambda tools, cookies: YtDlpGateway(tools, cookies),
        downloader_factory=lambda tools, cookies: YtDlpAudioDownloader(tools, temp_dir(), cookies=cookies),
    )


async def main(page: ft.Page) -> None:
    configure_logging(log_dir())
    log.info("%s %s iniciando; configurações em %s", APP_NAME, APP_VERSION, config_dir())

    page.title = APP_NAME
    page.window.width = 1100
    page.window.height = 780
    page.window.min_width = 720
    page.window.min_height = 560

    shell = AppShell(page, build_services())
    page.update()
    await shell.startup()


def run() -> None:
    ft.run(main)
