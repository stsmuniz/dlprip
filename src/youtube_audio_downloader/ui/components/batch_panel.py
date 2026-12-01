"""Progresso agregado de um lote (RF-016, §12.3)."""

from collections.abc import Awaitable, Callable

import flet as ft

from youtube_audio_downloader.domain.jobs import STATUS_LABELS, DownloadBatch, JobStatus, batch_progress
from youtube_audio_downloader.ui import format as fmt
from youtube_audio_downloader.ui.context import UiContext

BatchAction = Callable[[DownloadBatch], Awaitable[None]]


class BatchPanel:
    def __init__(self, ctx: UiContext, on_cancel: BatchAction, on_open: BatchAction,
                 show_title: bool = True):
        self._ctx = ctx
        self._batch: DownloadBatch | None = None
        p = ctx.palette

        def wrap(action: BatchAction):
            async def handler(_e):
                if self._batch is not None:
                    await action(self._batch)
            return handler

        self._title = ft.Text("", weight=ft.FontWeight.W_600, color=p.text, max_lines=1,
                              overflow=ft.TextOverflow.ELLIPSIS, visible=show_title)
        self._summary = ft.Text("", size=13, color=p.text, weight=ft.FontWeight.W_500)
        self._bar = ft.ProgressBar(value=0, bar_height=8, border_radius=4, color=p.accent,
                                   bgcolor=p.surface_high)
        self._current = ft.Text("", size=12, color=p.muted, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
        self._cancel = ft.TextButton("Cancelar lote", icon=ft.Icons.CANCEL_OUTLINED, on_click=wrap(on_cancel),
                                     tooltip="Cancela os itens pendentes e o atual; concluídos são mantidos")
        self._open = ft.TextButton("Abrir pasta", icon=ft.Icons.FOLDER_OPEN, on_click=wrap(on_open))
        self.control = ft.Column(
            [
                self._title,
                ft.Row([self._summary, ft.Container(expand=True), self._cancel, self._open],
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                self._bar,
                self._current,
            ],
            spacing=6, visible=False,
        )

    def set_batch(self, batch: DownloadBatch | None, jobs) -> None:
        self._batch = batch
        self.control.visible = batch is not None
        if batch is None:
            return
        p = self._ctx.palette
        prog = batch_progress(jobs)
        self._title.value = f"Lote: {batch.title}"
        parts = [f"{prog.completed} de {prog.total} concluídos"]
        if prog.failed:
            parts.append(f"{prog.failed} com falha")
        if prog.cancelled:
            parts.append(f"{prog.cancelled} cancelados")
        self._summary.value = " · ".join(parts)
        self._bar.value = prog.fraction
        if not prog.is_done:
            self._bar.color = p.accent
        elif prog.failed:
            self._bar.color = p.warning
        elif prog.completed:
            self._bar.color = p.success
        else:  # todos cancelados
            self._bar.color = p.muted
        if prog.active is not None:
            job = prog.active
            phase = STATUS_LABELS[job.status]
            if job.status == JobStatus.DOWNLOADING and job.progress is not None:
                phase += f" {fmt.percent(job.progress)}"
            elif job.phase_detail:
                phase = job.phase_detail
            self._current.value = f"Agora: {job.video.title} — {phase}"
        elif prog.is_done and prog.completed == 0:
            self._current.value = "Lote encerrado sem arquivos salvos."
        elif prog.is_done:
            self._current.value = f"Lote finalizado. Arquivos em {batch.output_dir}"
        else:
            self._current.value = f"{prog.pending} aguardando na fila"
        self._cancel.visible = not prog.is_done
        self._open.visible = prog.completed > 0
