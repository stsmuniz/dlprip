"""Detalhe do vídeo: metadados, preview, saída e progresso (§8.2, RF-003/004/010/012)."""

import logging
from collections.abc import Awaitable, Callable
from pathlib import Path

import flet as ft

from youtube_audio_downloader.domain.errors import AppError, FileSystemError, MultipleItemsError
from youtube_audio_downloader.domain.input import ClassifiedInput, playlist_url
from youtube_audio_downloader.domain.jobs import DownloadJob
from youtube_audio_downloader.domain.models import PROFILES, Video
from youtube_audio_downloader.ui import format as fmt
from youtube_audio_downloader.ui.components.folder_field import FolderField
from youtube_audio_downloader.ui.components.job_panel import JobPanel
from youtube_audio_downloader.ui.components.preview_player import PreviewPlayer
from youtube_audio_downloader.ui.components.preview_surface import PreviewSurface
from youtube_audio_downloader.ui.context import UiContext
from youtube_audio_downloader.ui.dialogs import confirm_download

log = logging.getLogger("yad.ui.detail")


def source_label(extractor: str | None) -> str:
    if not extractor:
        return "Origem desconhecida"
    if extractor.lower() == "generic":
        return "Link direto / página genérica"
    return extractor


class VideoDetailView:
    def __init__(self, ctx: UiContext, target: ClassifiedInput, player: PreviewPlayer,
                 on_back: Callable[[], Awaitable[None]] | None = None,
                 on_open_playlist: Callable[[str], Awaitable[None]] | None = None):
        self._ctx = ctx
        self.on_back = on_back
        self._on_open_playlist = on_open_playlist
        self._target = target
        self._player = player
        self._video: Video | None = None
        self._folder_ok = False
        self._unsubscribe = None
        self.control = ft.Container(expand=True, padding=ft.Padding.symmetric(horizontal=32, vertical=24))
        self._show_loading()

    # --- ciclo de vida -------------------------------------------------------------
    async def load(self) -> None:
        self._show_loading()
        self._safe_update()
        try:
            video = await self._ctx.services.inspect_video(self._target.value)
        except MultipleItemsError:
            if self._on_open_playlist is not None:  # coleção em outro site: abre como playlist
                await self._on_open_playlist(self._target.value)
                return
            self._show_error(MultipleItemsError.default_message)
        except AppError as exc:
            log.info("metadados indisponíveis: %s", type(exc).__name__)
            self._show_error(exc.user_message)
        else:
            self._video = video
            self._render(video)
            await self._validate_prefilled_folder()
        self._safe_update()

    def dispose(self) -> None:
        if self._unsubscribe:
            self._unsubscribe()
            self._unsubscribe = None

    def _safe_update(self) -> None:
        try:
            self.control.update()
        except RuntimeError:  # view já removida da página
            pass

    # --- estados -------------------------------------------------------------------
    def _frame(self, inner: ft.Control) -> ft.Control:
        """Acrescenta "Voltar aos resultados" quando o detalhe foi aberto a partir da pesquisa."""
        if self.on_back is None:
            return inner

        async def back(_e):
            await self.on_back()

        return ft.Column(
            [ft.TextButton("Voltar aos resultados", icon=ft.Icons.ARROW_BACK, on_click=back), inner],
            expand=True, spacing=8,
        )

    def _show_loading(self) -> None:
        p = self._ctx.palette
        self.control.content = self._frame(ft.Column(
            [ft.ProgressRing(), ft.Text("Consultando informações do vídeo...", color=p.muted)],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            alignment=ft.MainAxisAlignment.CENTER, expand=True,
        ))

    def _show_error(self, message: str) -> None:
        p = self._ctx.palette

        async def retry(_e):
            await self.load()

        self.control.content = self._frame(ft.Column(
            [
                ft.Icon(ft.Icons.ERROR_OUTLINE, size=48, color=p.error),
                ft.Text("Não foi possível abrir este vídeo", size=18, weight=ft.FontWeight.W_600, color=p.text),
                ft.Text(message, color=p.muted, text_align=ft.TextAlign.CENTER, width=520),
                ft.OutlinedButton("Tentar novamente", icon=ft.Icons.REFRESH, on_click=retry),
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            alignment=ft.MainAxisAlignment.CENTER, expand=True, spacing=10,
        ))

    def _render(self, video: Video) -> None:
        ctx, p = self._ctx, self._ctx.palette
        settings = ctx.services.settings.current

        # mídia: miniatura + play; só reproduz após clique (PreviewSurface)
        self._surface = PreviewSurface(ctx, self._player, video, self._show_preview_error)
        self._preview_msg = ft.Text("", size=12, color=p.error, visible=False)
        preview_btn = ft.OutlinedButton("Preview", icon=ft.Icons.PLAY_CIRCLE_OUTLINE,
                                        on_click=self._preview, tooltip="Reproduzir sem baixar")
        browser_btn = ft.TextButton("Abrir no navegador", icon=ft.Icons.OPEN_IN_NEW,
                                    on_click=self._open_browser)

        meta = [
            ft.Text(video.title, size=22, weight=ft.FontWeight.BOLD, color=p.text, selectable=True),
            ft.Row([ft.Icon(ft.Icons.PERSON_OUTLINE, size=18, color=p.muted),
                    ft.Text(video.channel or "Canal desconhecido", color=p.muted)]),
            ft.Row([ft.Icon(ft.Icons.SCHEDULE, size=18, color=p.muted),
                    ft.Text(fmt.duration(video.duration_seconds), color=p.muted)]),
            ft.Row([ft.Icon(ft.Icons.PUBLIC, size=18, color=p.muted),
                    ft.Text(source_label(video.extractor), color=p.muted)]),
            ft.Row([ft.Icon(ft.Icons.LINK, size=18, color=p.muted),
                    ft.Text(video.webpage_url, size=12, color=p.muted, selectable=True, expand=True)]),
        ]
        if self._target.playlist_id:
            async def open_playlist(_e):
                await self._on_open_playlist(playlist_url(self._target.playlist_id))

            meta.append(ft.Row([
                ft.Text("Este link também faz parte de uma playlist. Aqui será baixado só este vídeo.",
                        size=12, color=p.warning, expand=True),
                ft.TextButton("Abrir a playlist", icon=ft.Icons.PLAYLIST_PLAY, on_click=open_playlist,
                              visible=self._on_open_playlist is not None),
            ]))

        # saída
        self._profile = ft.RadioGroup(
            value=settings.audio_profile,
            content=ft.Column([
                ft.Radio(value=prof.id, label=prof.label, tooltip=prof.description)
                for prof in PROFILES.values()
            ], spacing=0),
        )
        self._folder = FolderField(
            ctx, "Pasta de destino", settings.default_output_dir,
            on_change=self._on_folder_change, allow_clear=False,
            helper="Obrigatória. A pasta padrão só pré-preenche esta escolha.",
        )
        self._download_btn = ft.FilledButton(
            "Baixar áudio", icon=ft.Icons.DOWNLOAD, on_click=self._ask_download, disabled=True,
            tooltip="Escolha uma pasta válida para habilitar",
        )
        self._job_panel = JobPanel(ctx, self._cancel_job, self._open_job, self._retry_job)

        output_card = ft.Container(
            ft.Column([
                ft.Text("Salvar áudio", size=16, weight=ft.FontWeight.W_600, color=p.text),
                self._profile,
                self._folder.control,
                ft.Row([self._download_btn]),
                self._job_panel.control,
            ], spacing=12),
            bgcolor=p.surface, border_radius=12, padding=18, border=ft.Border.all(1, p.outline),
        )

        # saída e progresso ficam na coluna da direita, visíveis sem rolagem em janelas comuns
        self.control.content = self._frame(ft.Column(
            [
                ft.ResponsiveRow(
                    [
                        ft.Column([self._surface.control, ft.Row([preview_btn, browser_btn]), self._preview_msg],
                                  col={"xs": 12, "md": 6}, spacing=8),
                        ft.Column([*meta, output_card], col={"xs": 12, "md": 6}, spacing=10),
                    ],
                    spacing=24, run_spacing=16,
                ),
            ],
            scroll=ft.ScrollMode.AUTO, expand=True,
        ))

        self._job_panel.set_job(ctx.services.queue.latest_for(video.key))
        self._refresh_download_button()
        self._unsubscribe = ctx.services.queue.add_listener(self._on_job)

    # --- preview -------------------------------------------------------------------
    async def _preview(self, _e) -> None:
        self._preview_msg.visible = False
        await self._surface.play()

    def _show_preview_error(self, message: str) -> None:
        self._preview_msg.value = f"{message} Use “Abrir no navegador”."
        self._preview_msg.visible = True
        self._safe_update()

    async def _open_browser(self, _e) -> None:
        await self._player.stop()
        await ft.UrlLauncher().launch_url(self._video.webpage_url)

    # --- pasta e download ------------------------------------------------------------
    async def _validate_prefilled_folder(self) -> None:
        if not self._folder.value:
            return
        try:
            await self._ctx.services.check_folder(self._folder.value)
        except FileSystemError as exc:
            self._folder.show_error(f"Pasta padrão indisponível: {exc.user_message}")
            self._set_folder_ok(False)
        else:
            self._set_folder_ok(True)

    def _on_folder_change(self, value: str | None) -> None:
        self._set_folder_ok(bool(value))

    def _set_folder_ok(self, ok: bool) -> None:
        self._folder_ok = ok
        self._refresh_download_button()

    def _refresh_download_button(self) -> None:
        job = self._ctx.services.queue.latest_for(self._video.key) if self._video else None
        busy = job is not None and not job.is_terminal
        self._download_btn.disabled = busy or not self._folder_ok
        if busy:
            self._download_btn.tooltip = "Este vídeo já está sendo baixado"
        elif not self._folder_ok:
            self._download_btn.tooltip = "Escolha uma pasta válida para habilitar"
        else:
            self._download_btn.tooltip = None

    async def _ask_download(self, _e) -> None:
        if not self._folder_ok or not self._folder.value:
            return
        profile = PROFILES[self._profile.value]
        confirm_download(self._ctx, self._video, profile, self._folder.value,
                         lambda: self._start(profile))

    async def _start(self, profile) -> None:
        try:
            job = await self._ctx.services.start_download(self._video, Path(self._folder.value), profile)
        except AppError as exc:
            self._ctx.toast(exc.user_message, error=True)
            return
        self._job_panel.set_job(job)
        self._refresh_download_button()
        self._safe_update()

    def _on_job(self, job: DownloadJob) -> None:
        if self._video and job.video.key == self._video.key:
            self._job_panel.set_job(job)
            self._refresh_download_button()
            self._safe_update()

    async def _cancel_job(self, job: DownloadJob) -> None:
        self._ctx.services.queue.cancel(job.id)

    async def _open_job(self, job: DownloadJob) -> None:
        await self._ctx.services.open_folder(job.output_path or job.output_dir)

    async def _retry_job(self, job: DownloadJob) -> None:
        self._ctx.services.queue.retry(job.id)
