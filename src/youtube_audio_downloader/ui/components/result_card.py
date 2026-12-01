"""Cartão de resultado de pesquisa (RF-006): miniatura + play, título, canal, duração e ações."""

from collections.abc import Awaitable, Callable

import flet as ft

from youtube_audio_downloader.domain.jobs import STATUS_LABELS, DownloadJob, JobStatus
from youtube_audio_downloader.domain.models import Video
from youtube_audio_downloader.ui import format as fmt
from youtube_audio_downloader.ui.components.preview_player import PreviewPlayer
from youtube_audio_downloader.ui.components.preview_surface import PreviewSurface
from youtube_audio_downloader.ui.context import UiContext

VideoAction = Callable[[Video], Awaitable[None]]

# 1 coluna em janelas estreitas, 2 em médias, 3 no tamanho padrão e 4 em telas largas (§8.4)
CARD_COLUMNS = {"xs": 12, "sm": 6, "lg": 4, "xxl": 3}


class ResultCard:
    def __init__(self, ctx: UiContext, player: PreviewPlayer, video: Video,
                 on_open: VideoAction, on_download: VideoAction):
        self.video = video
        self._ctx = ctx
        p = ctx.palette

        async def open_detail(_e):
            await on_open(video)

        async def download(_e):
            await on_download(video)

        async def preview(_e):
            await self.surface.play()

        def preview_error(message: str):
            async def open_browser(_e):
                await ft.UrlLauncher().launch_url(video.webpage_url)

            ctx.toast(message, error=True, action="Abrir no navegador", on_action=open_browser)

        self.surface = PreviewSurface(ctx, player, video, preview_error,
                                      border_radius=10, play_icon_size=34)

        meta_parts = [video.channel or "Canal desconhecido"]
        if video.is_live:
            meta_parts.append("AO VIVO")
        elif video.duration_seconds is not None:
            meta_parts.append(fmt.duration(video.duration_seconds))
        if video.view_count is not None:
            meta_parts.append(fmt.views(video.view_count))

        self._status = ft.Text("", size=12, max_lines=1)
        self.download_btn = ft.FilledTonalButton(
            "Baixar", icon=ft.Icons.DOWNLOAD, on_click=download, disabled=video.is_live,
            tooltip="Transmissões ao vivo não podem ser baixadas" if video.is_live else "Baixar áudio",
        )
        self.control = ft.Container(
            ft.Column(
                [
                    self.surface.control,
                    ft.Container(  # altura fixa de 2 linhas: cartões da mesma linha ficam alinhados
                        ft.Text(video.title, weight=ft.FontWeight.W_600, color=p.text, max_lines=2,
                                overflow=ft.TextOverflow.ELLIPSIS, tooltip=video.title),
                        on_click=open_detail, ink=True, border_radius=6,
                        height=42, alignment=ft.Alignment.TOP_LEFT,
                    ),
                    ft.Text(" · ".join(meta_parts), size=12, color=p.muted, max_lines=1,
                            overflow=ft.TextOverflow.ELLIPSIS),
                    ft.Container(self._status, height=16),  # espaço reservado: altura uniforme
                    ft.Row(
                        [
                            ft.TextButton("Preview", icon=ft.Icons.PLAY_CIRCLE_OUTLINE, on_click=preview,
                                          tooltip="Reproduzir sem baixar"),
                            ft.IconButton(ft.Icons.INFO_OUTLINE, on_click=open_detail,
                                          tooltip="Ver detalhes", icon_color=p.muted),
                            ft.Container(expand=True),
                            self.download_btn,
                        ],
                        spacing=0,
                    ),
                ],
                spacing=8,
            ),
            bgcolor=p.surface, border_radius=12, padding=10, border=ft.Border.all(1, p.outline),
            col=CARD_COLUMNS,
        )

    def set_job(self, job: DownloadJob | None) -> None:
        p = self._ctx.palette
        if job is None:
            self._status.value = ""
            return
        text = STATUS_LABELS[job.status]
        if job.status == JobStatus.DOWNLOADING and job.progress is not None:
            text += f" {fmt.percent(job.progress)}"
        self._status.value = text
        self._status.color = {
            JobStatus.COMPLETED: p.success, JobStatus.FAILED: p.error, JobStatus.CANCELLED: p.muted,
        }.get(job.status, p.accent)
        self.download_btn.disabled = self.video.is_live or not job.is_terminal
