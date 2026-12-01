"""Spike M0 (§11): reproduzir preview com flet-video; fallback para o navegador.

Uso:
    uv run python spikes/spike_preview.py
"""

import asyncio
import logging
import sys
from pathlib import Path

import flet as ft
import flet_video as fv

from youtube_audio_downloader.domain.errors import AppError
from youtube_audio_downloader.infrastructure.diagnostics import DependencyDiagnostics
from youtube_audio_downloader.infrastructure.logging_setup import configure_logging
from youtube_audio_downloader.infrastructure.ytdlp.gateway import YtDlpGateway
from youtube_audio_downloader.infrastructure.ytdlp.options import ToolPaths

log = logging.getLogger("yad.spike.preview")


async def main(page: ft.Page):
    configure_logging(Path(__file__).parent / "logs", level=logging.INFO)
    page.title = "Spike — preview flet-video"
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = "#11151D"
    page.padding = 20

    report = await asyncio.to_thread(DependencyDiagnostics().inspect)
    gateway = YtDlpGateway(ToolPaths.from_report(report))

    url_field = ft.TextField(label="URL do vídeo (conteúdo autorizado)", expand=True, autofocus=True)
    status = ft.Text("Cole uma URL e clique em Carregar preview.", color="#9AA7B8", selectable=True)
    browser_btn = ft.OutlinedButton("Abrir no navegador", icon=ft.Icons.OPEN_IN_BROWSER, visible=False)
    events = ft.ListView(height=140, spacing=2)

    def event(msg: str, color: str = "#9AA7B8"):
        log.info(msg)
        events.controls.append(ft.Text(msg, size=12, color=color))
        page.update()

    video = fv.Video(
        expand=True,
        aspect_ratio=16 / 9,
        autoplay=True,
        fill_color="#000000",
        on_load=lambda e: event("on_load: player inicializado", "#2BAE84"),
        on_error=lambda e: (event(f"on_error: {e.data}", "#E05D65"), show_fallback()),
        on_complete=lambda e: event("on_complete"),
        on_track_change=lambda e: event(f"on_track_change: {e.data}"),
    )

    def show_fallback():
        browser_btn.visible = True
        page.update()

    async def open_browser(_):
        await ft.UrlLauncher().launch_url(url_field.value.strip())

    browser_btn.on_click = open_browser

    async def load(_):
        url = (url_field.value or "").strip()
        if not url:
            status.value = "Informe uma URL."
            page.update()
            return
        load_btn.disabled = True
        status.value = "Obtendo URL de mídia com yt-dlp..."
        page.update()
        try:
            source = await asyncio.to_thread(gateway.get_preview_source, url)
        except AppError as exc:
            status.value = f"Falha: {exc.user_message}"
            event(f"gateway: {exc.detail[:200]}", "#E05D65")
            show_fallback()
        else:
            status.value = (f"Formato {source.selected_format}; expira em "
                            f"{source.expires_at:%H:%M UTC}" if source.expires_at else
                            f"Formato {source.selected_format}")
            event(f"carregando mídia (headers: {sorted(source.headers)})")
            video.playlist = [fv.VideoMedia(source.media_url, http_headers=source.headers)]
            browser_btn.visible = True
        finally:
            load_btn.disabled = False
            page.update()

    load_btn = ft.FilledButton("Carregar preview", icon=ft.Icons.PLAY_ARROW, on_click=load)
    js = report.js_runtime or "nenhum"
    page.add(
        ft.Text(f"runtime JS: {js}", size=12, color="#9AA7B8"),
        ft.Row([url_field, load_btn]),
        ft.Row([status, browser_btn]),
        ft.Container(video, bgcolor="#000000", expand=True),
        ft.Text("Eventos do player:", size=12),
        events,
    )
    if len(sys.argv) > 1:  # URL opcional para carregar automaticamente
        url_field.value = sys.argv[1]
        await load(None)
        await asyncio.sleep(8)
        try:
            pos = await video.get_current_position()
            event(f"posição após 8s: {pos}", "#2BAE84")
        except Exception as exc:  # noqa: BLE001 - spike: registrar qualquer falha
            event(f"get_current_position falhou: {exc!r}", "#E05D65")


if __name__ == "__main__":
    ft.run(main)
