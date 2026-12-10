"""Raiz de composição e ponto de entrada Flet."""

import asyncio
import logging
import sys
import threading

import flet as ft

from dlprip.application.services import AppServices, SettingsService
from dlprip.config.defaults import (
    APP_NAME,
    APP_VERSION,
    ASSETS_DIR,
    ICON_FILE,
    config_dir,
    legacy_config_dir,
    log_dir,
    system_music_dir,
    temp_dir,
)
from dlprip.infrastructure.catalog import CatalogReader
from dlprip.infrastructure.diagnostics import DependencyDiagnostics
from dlprip.infrastructure.filesystem import cleanup_stale_temp
from dlprip.infrastructure.logging_setup import configure_logging, ensure_std_streams
from dlprip.infrastructure.settings_repository import JsonSettingsRepository, migrate_legacy_settings
from dlprip.infrastructure.ytdlp.downloader import YtDlpAudioDownloader
from dlprip.infrastructure.ytdlp.gateway import YtDlpGateway
from dlprip.ui.shell import AppShell

log = logging.getLogger("dlprip.app")


def build_services() -> AppServices:
    return AppServices(
        SettingsService(JsonSettingsRepository(config_dir())),
        DependencyDiagnostics(),
        gateway_factory=lambda tools, cookies: YtDlpGateway(tools, cookies),
        downloader_factory=lambda tools, cookies: YtDlpAudioDownloader(tools, temp_dir(), cookies=cookies),
        fallback_output_dir=system_music_dir,
        catalog_reader=CatalogReader(),
    )


def install_exception_hooks(on_error=None) -> None:
    """Erros não tratados vão para o log (sanitizado) em vez de sumir ou derrubar a janela."""

    def report(exc_type, exc, tb, where: str):
        log.error("erro não tratado (%s)", where, exc_info=(exc_type, exc, tb))
        if on_error is not None:
            try:
                on_error()
            except Exception:  # noqa: BLE001 - o aviso é best-effort
                pass

    sys.excepthook = lambda t, e, tb: report(t, e, tb, "principal")
    threading.excepthook = lambda a: report(a.exc_type, a.exc_value, a.exc_traceback, "thread")
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return

    def loop_handler(_loop, context):
        exc = context.get("exception")
        if exc is None:
            log.error("erro no event loop: %s", context.get("message"))
        else:
            report(type(exc), exc, exc.__traceback__, "event loop")

    loop.set_exception_handler(loop_handler)


async def main(page: ft.Page) -> None:
    ensure_std_streams()
    configure_logging(log_dir())
    log.info("%s %s iniciando; configurações em %s", APP_NAME, APP_VERSION, config_dir())
    migrate_legacy_settings(legacy_config_dir(), config_dir())
    removed = cleanup_stale_temp(temp_dir())
    if removed:
        log.info("%d pastas temporárias órfãs removidas", removed)

    page.title = APP_NAME
    page.window.icon = str(ASSETS_DIR / ICON_FILE)
    page.window.width = 1100
    page.window.height = 780
    page.window.min_width = 720
    page.window.min_height = 560

    shell = AppShell(page, build_services())

    def notify_unexpected():
        shell.ctx.toast("Ocorreu um erro inesperado. Os detalhes foram registrados no log.", error=True)

    install_exception_hooks(notify_unexpected)
    page.on_error = lambda e: log.error("erro reportado pela interface: %s", e.data)
    page.update()
    await shell.startup()


def run() -> None:
    ensure_std_streams()
    ft.run(main, assets_dir=str(ASSETS_DIR))
