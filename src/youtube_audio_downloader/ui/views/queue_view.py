"""Fila: jobs avulsos e lotes de playlist com progresso agregado (§8.2, RF-015/016/017)."""

from collections.abc import Awaitable, Callable

import flet as ft

from youtube_audio_downloader.domain.jobs import STATUS_LABELS, DownloadBatch, DownloadJob, JobStatus
from youtube_audio_downloader.ui import format as fmt
from youtube_audio_downloader.ui.components.batch_panel import BatchPanel
from youtube_audio_downloader.ui.components.job_panel import JobPanel
from youtube_audio_downloader.ui.context import UiContext
from youtube_audio_downloader.ui.updates import CoalescedUpdate
from youtube_audio_downloader.ui.views.simple import empty_state

JobAction = Callable[[DownloadJob], Awaitable[None]]


class BatchItemRow:
    """Linha compacta de um item dentro do cartão do lote."""

    def __init__(self, ctx: UiContext, on_cancel: JobAction, on_open: JobAction, on_retry: JobAction):
        self._ctx = ctx
        self._job: DownloadJob | None = None
        p = ctx.palette

        def wrap(action: JobAction):
            async def handler(_e):
                if self._job is not None:
                    await action(self._job)
            return handler

        self._icon = ft.Icon(ft.Icons.SCHEDULE, size=16)
        self._title = ft.Text("", size=13, color=p.text, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS,
                              expand=True)
        self._status = ft.Text("", size=12, width=150, text_align=ft.TextAlign.RIGHT, max_lines=1,
                               overflow=ft.TextOverflow.ELLIPSIS)
        self._cancel = ft.IconButton(ft.Icons.CLOSE, icon_size=16, tooltip="Cancelar item",
                                     on_click=wrap(on_cancel))
        self._retry = ft.IconButton(ft.Icons.REFRESH, icon_size=16, tooltip="Tentar novamente",
                                    on_click=wrap(on_retry))
        self._open = ft.IconButton(ft.Icons.FOLDER_OPEN, icon_size=16, tooltip="Mostrar arquivo",
                                   on_click=wrap(on_open))
        self.control = ft.Row([self._icon, self._title, self._status, self._cancel, self._retry, self._open],
                              spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER, height=32)

    def set_job(self, job: DownloadJob) -> None:
        p = self._ctx.palette
        self._job = job
        icon, color = {
            JobStatus.COMPLETED: (ft.Icons.CHECK_CIRCLE, p.success),
            JobStatus.FAILED: (ft.Icons.ERROR, p.error),
            JobStatus.CANCELLED: (ft.Icons.CANCEL, p.muted),
            JobStatus.PENDING: (ft.Icons.SCHEDULE, p.muted),
        }.get(job.status, (ft.Icons.DOWNLOADING, p.accent))
        self._icon.icon, self._icon.color = icon, color
        self._title.value = job.video.title
        text = STATUS_LABELS[job.status]
        if job.status == JobStatus.DOWNLOADING and job.progress is not None:
            text += f" {fmt.percent(job.progress)}"
        elif job.status == JobStatus.FAILED and job.error:
            text = job.error
        self._status.value, self._status.color = text, color
        self._status.tooltip = job.error if job.status == JobStatus.FAILED else None
        self._cancel.visible = not job.is_terminal
        self._retry.visible = job.status in (JobStatus.FAILED, JobStatus.CANCELLED)
        self._open.visible = job.status == JobStatus.COMPLETED


class QueueView:
    def __init__(self, ctx: UiContext):
        self._ctx = ctx
        self._panels: dict[str, JobPanel] = {}
        self._batch_panels: dict[str, BatchPanel] = {}
        self._item_rows: dict[str, BatchItemRow] = {}
        self._list = ft.Column(spacing=12, scroll=ft.ScrollMode.AUTO, expand=True)
        self.control = ft.Container(expand=True, padding=ft.Padding.symmetric(horizontal=32, vertical=20))
        self._rebuild_later = CoalescedUpdate(self._rebuild_and_update)
        self._refresh = CoalescedUpdate(lambda: self.control.update())
        self._rebuild()
        self._unsubscribe = ctx.services.queue.add_listener(self._on_job)

    def dispose(self) -> None:
        self._unsubscribe()

    # --- construção ------------------------------------------------------------------
    def _card(self, content: ft.Control) -> ft.Control:
        p = self._ctx.palette
        return ft.Container(content, bgcolor=p.surface, border_radius=12, padding=16,
                            border=ft.Border.all(1, p.outline))

    def _rebuild(self) -> None:
        ctx, p = self._ctx, self._ctx.palette
        queue = ctx.services.queue
        if not queue.jobs:
            self.control.content = empty_state(
                ctx, ft.Icons.QUEUE_MUSIC, "Nenhum download na fila",
                "Os downloads iniciados aparecerão aqui com estado e progresso.",
            )
            return
        self._panels.clear()
        self._batch_panels.clear()
        self._item_rows.clear()

        # unidades: jobs avulsos e lotes, do mais recente para o mais antigo
        units: list[tuple] = []
        for batch in queue.batches.values():
            units.append((batch.created_at, "batch", batch))
        for job in queue.jobs:
            if job.batch_id is None:
                units.append((job.created_at, "job", job))
        units.sort(key=lambda u: u[0], reverse=True)

        cards = []
        for _, kind, obj in units:
            if kind == "job":
                panel = JobPanel(ctx, self._cancel, self._open, self._retry, show_title=True)
                panel.set_job(obj)
                self._panels[obj.id] = panel
                cards.append(self._card(panel.control))
            else:
                cards.append(self._batch_card(obj))
        self._list.controls = cards
        self._summary = ft.Text("", size=13, color=p.muted)
        self._update_summary()
        self.control.content = ft.Column([
            ft.Text("Fila de downloads", size=24, weight=ft.FontWeight.BOLD, color=p.text),
            self._summary,
            self._list,
        ], spacing=12, expand=True)

    def _batch_card(self, batch: DownloadBatch) -> ft.Control:
        queue = self._ctx.services.queue
        jobs = queue.batch_jobs(batch.id)
        panel = BatchPanel(self._ctx, self._cancel_batch, self._open_batch)
        panel.set_batch(batch, jobs)
        self._batch_panels[batch.id] = panel
        rows = []
        for job in jobs:
            row = BatchItemRow(self._ctx, self._cancel, self._open, self._retry)
            row.set_job(job)
            self._item_rows[job.id] = row
            rows.append(row.control)
        details = ft.ExpansionTile(
            title=ft.Text(f"Itens do lote ({len(jobs)})", size=13),
            controls=rows, dense=True, maintain_state=True,
            tile_padding=ft.Padding.symmetric(horizontal=0),
        )
        return self._card(ft.Column([panel.control, details], spacing=4))

    def _rebuild_and_update(self) -> None:
        self._rebuild()
        self.control.update()

    def _update_summary(self) -> None:
        queue = self._ctx.services.queue
        self._summary.value = (f"{queue.active_count} em andamento · {len(queue.jobs)} no total "
                               "· um download por vez")

    # --- eventos ---------------------------------------------------------------------
    def _on_job(self, job: DownloadJob) -> None:
        queue = self._ctx.services.queue
        if job.batch_id:
            row = self._item_rows.get(job.id)
            panel = self._batch_panels.get(job.batch_id)
            if row is None or panel is None:  # item/lote novo (ou retry): reconstrói uma vez
                self._rebuild_later.request()
                return
            row.set_job(job)
            panel.set_batch(queue.batches[job.batch_id], queue.batch_jobs(job.batch_id))
        else:
            panel = self._panels.get(job.id)
            if panel is None:
                self._rebuild_later.request()
                return
            panel.set_job(job)
        self._update_summary()
        self._refresh.request()

    async def _cancel(self, job: DownloadJob) -> None:
        self._ctx.services.queue.cancel(job.id)

    async def _open(self, job: DownloadJob) -> None:
        await self._ctx.services.open_folder(job.output_path or job.output_dir)

    async def _retry(self, job: DownloadJob) -> None:
        self._ctx.services.queue.retry(job.id)

    async def _cancel_batch(self, batch: DownloadBatch) -> None:
        self._ctx.services.queue.cancel_batch(batch.id)

    async def _open_batch(self, batch: DownloadBatch) -> None:
        await self._ctx.services.open_folder(batch.output_dir)
