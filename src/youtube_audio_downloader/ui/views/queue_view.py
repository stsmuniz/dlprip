"""Fila: itens ativos e concluídos com estado e progresso (§8.2)."""

import flet as ft

from youtube_audio_downloader.domain.jobs import DownloadJob
from youtube_audio_downloader.ui.components.job_panel import JobPanel
from youtube_audio_downloader.ui.context import UiContext
from youtube_audio_downloader.ui.views.simple import empty_state


class QueueView:
    def __init__(self, ctx: UiContext):
        self._ctx = ctx
        self._panels: dict[str, JobPanel] = {}
        self._list = ft.Column(spacing=12, scroll=ft.ScrollMode.AUTO, expand=True)
        self.control = ft.Container(expand=True, padding=ft.Padding.symmetric(horizontal=32, vertical=20))
        self._rebuild()
        self._unsubscribe = ctx.services.queue.add_listener(self._on_job)

    def dispose(self) -> None:
        self._unsubscribe()

    def _rebuild(self) -> None:
        ctx, p = self._ctx, self._ctx.palette
        jobs = list(reversed(ctx.services.queue.jobs))
        if not jobs:
            self.control.content = empty_state(
                ctx, ft.Icons.QUEUE_MUSIC, "Nenhum download na fila",
                "Os downloads iniciados aparecerão aqui com estado e progresso.",
            )
            return
        self._panels.clear()
        cards = []
        for job in jobs:
            panel = JobPanel(ctx, self._cancel, self._open, self._retry, show_title=True)
            panel.set_job(job)
            self._panels[job.id] = panel
            cards.append(ft.Container(panel.control, bgcolor=p.surface, border_radius=12, padding=16,
                                      border=ft.Border.all(1, p.outline)))
        self._list.controls = cards
        self._summary = ft.Text("", size=13, color=p.muted)
        self._update_summary()
        self.control.content = ft.Column([
            ft.Text("Fila de downloads", size=24, weight=ft.FontWeight.BOLD, color=p.text),
            self._summary,
            self._list,
        ], spacing=12, expand=True)

    def _update_summary(self) -> None:
        queue = self._ctx.services.queue
        self._summary.value = (f"{queue.active_count} em andamento · {len(queue.jobs)} no total "
                               "· um download por vez")

    def _on_job(self, job: DownloadJob) -> None:
        panel = self._panels.get(job.id)
        if panel is None:
            self._rebuild()
        else:
            panel.set_job(job)
            self._update_summary()
        try:
            self.control.update()
        except RuntimeError:
            pass

    async def _cancel(self, job: DownloadJob) -> None:
        self._ctx.services.queue.cancel(job.id)

    async def _open(self, job: DownloadJob) -> None:
        await self._ctx.services.open_folder(job.output_path or job.output_dir)

    async def _retry(self, job: DownloadJob) -> None:
        self._ctx.services.queue.retry(job.id)
