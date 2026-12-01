"""Painel de estado/progresso de um job (RF-015..017)."""

from collections.abc import Awaitable, Callable

import flet as ft

from youtube_audio_downloader.domain.jobs import STATUS_LABELS, DownloadJob, JobStatus
from youtube_audio_downloader.ui import format as fmt
from youtube_audio_downloader.ui.context import UiContext

JobAction = Callable[[DownloadJob], Awaitable[None]]


class JobPanel:
    def __init__(self, ctx: UiContext, on_cancel: JobAction, on_open: JobAction, on_retry: JobAction,
                 show_title: bool = False):
        self._ctx = ctx
        self._job: DownloadJob | None = None
        p = ctx.palette

        def wrap(action: JobAction):
            async def handler(_e):
                if self._job is not None:
                    await action(self._job)
            return handler

        self._title = ft.Text("", weight=ft.FontWeight.W_600, color=p.text, max_lines=2,
                              overflow=ft.TextOverflow.ELLIPSIS, visible=show_title)
        self._status = ft.Text("", size=12, weight=ft.FontWeight.BOLD)
        self._bar = ft.ProgressBar(value=0, bar_height=6, border_radius=3,
                                   color=p.accent, bgcolor=p.surface_high)
        self._detail = ft.Text("", size=12, color=p.muted, selectable=True)
        self._cancel = ft.TextButton("Cancelar", icon=ft.Icons.CLOSE, on_click=wrap(on_cancel),
                                     tooltip="Cancelar este download")
        self._open = ft.TextButton("Abrir pasta", icon=ft.Icons.FOLDER_OPEN, on_click=wrap(on_open),
                                   tooltip="Mostrar o arquivo no Explorador")
        self._retry = ft.TextButton("Tentar novamente", icon=ft.Icons.REFRESH, on_click=wrap(on_retry))
        self.control = ft.Column(
            [
                self._title,
                ft.Row([self._status, ft.Container(expand=True), self._cancel, self._open, self._retry],
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                self._bar,
                self._detail,
            ],
            spacing=6,
            visible=False,
        )

    def set_job(self, job: DownloadJob | None) -> None:
        self._job = job
        self.control.visible = job is not None
        if job is None:
            return
        p = self._ctx.palette
        self._title.value = job.video.title
        self._status.value = STATUS_LABELS[job.status].upper()
        self._status.color = {
            JobStatus.COMPLETED: p.success, JobStatus.FAILED: p.error, JobStatus.CANCELLED: p.muted,
        }.get(job.status, p.accent)
        self._cancel.visible = not job.is_terminal
        self._open.visible = job.status == JobStatus.COMPLETED
        self._retry.visible = job.status in (JobStatus.FAILED, JobStatus.CANCELLED)
        self._bar.visible = not job.is_terminal or job.status == JobStatus.COMPLETED
        self._bar.color = p.success if job.status == JobStatus.COMPLETED else p.accent

        match job.status:
            case JobStatus.PENDING:
                self._bar.value = 0
                detail = "Aguardando a vez na fila."
            case JobStatus.DOWNLOADING:
                self._bar.value = job.progress  # None → indeterminado
                parts = [fmt.percent(job.progress), fmt.speed(job.speed_bps)]
                if job.eta_seconds is not None:
                    parts.append(f"restam {fmt.duration(job.eta_seconds)}")
                detail = "Baixando o áudio · " + " · ".join(x for x in parts if x)
            case JobStatus.INSPECTING | JobStatus.POSTPROCESSING:
                self._bar.value = None
                detail = job.phase_detail or STATUS_LABELS[job.status]
            case JobStatus.COMPLETED:
                self._bar.value = 1
                name = job.output_path.name if job.output_path else ""
                detail = f"Salvo em {job.output_dir} · {name}"
            case JobStatus.FAILED:
                detail = job.error or "Falha no download."
            case _:
                detail = "Download cancelado. Nenhum arquivo parcial foi mantido."
        self._detail.value = detail
        self._detail.color = p.error if job.status == JobStatus.FAILED else p.muted
