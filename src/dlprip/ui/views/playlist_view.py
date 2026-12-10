"""Playlist: cabeçalho, seleção individual/em lote, preview de item e download da seleção.

RF-008/009, §8.2 (estado Playlist), §12.1. A seleção não depende do preview. Itens indisponíveis
aparecem sinalizados e não podem ser selecionados (T-04).
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path

import flet as ft

from dlprip.domain.errors import AppError
from dlprip.domain.jobs import STATUS_LABELS, DownloadBatch, DownloadJob, JobStatus
from dlprip.domain.models import AudioProfile, Playlist, Video, unavailable_reason
from dlprip.ui import format as fmt
from dlprip.ui.components.batch_panel import BatchPanel
from dlprip.ui.components.preview_player import PreviewPlayer
from dlprip.ui.components.preview_surface import PreviewSurface
from dlprip.ui.context import UiContext
from dlprip.domain.catalog import SERVICE_LABELS, CatalogCollection
from dlprip.ui.dialogs import CATALOG_NOTICES, download_with_options, notice_list
from dlprip.ui.updates import CoalescedUpdate
from dlprip.ui.views.simple import centered

log = logging.getLogger("dlprip.ui.playlist")


class PlaylistRow:
    def __init__(self, ctx: UiContext, index: int, video: Video,
                 on_toggle: Callable[[], None], on_preview: Callable[[Video], Awaitable[None]]):
        self.video = video
        self.reason = unavailable_reason(video)
        self._ctx = ctx
        p = ctx.palette

        async def preview(_e):
            await on_preview(video)

        self.checkbox = ft.Checkbox(
            value=False, disabled=bool(self.reason), on_change=lambda e: on_toggle(),
            tooltip=f"Indisponível: {self.reason}" if self.reason else "Selecionar para download",
        )
        thumb_img = (ft.Image(src=video.thumbnail_url, fit=ft.BoxFit.COVER, width=112, height=63,
                              error_content=ft.Icon(ft.Icons.IMAGE_NOT_SUPPORTED, color=p.muted))
                     if video.thumbnail_url else ft.Icon(ft.Icons.MUSIC_VIDEO, color=p.muted))
        layers = [ft.Container(thumb_img, alignment=ft.Alignment.CENTER, width=112, height=63)]
        if not self.reason:  # miniatura + play: só toca com clique (regra do produto)
            layers.append(ft.Container(
                ft.IconButton(ft.Icons.PLAY_ARROW_ROUNDED, icon_size=22, icon_color="#FFFFFF",
                              bgcolor="#80000000", on_click=preview, tooltip="Preview deste item"),
                alignment=ft.Alignment.CENTER, width=112, height=63,
            ))
        thumb = ft.Container(ft.Stack(layers, width=112, height=63), width=112, height=63,
                             border_radius=6, bgcolor="#000000", clip_behavior=ft.ClipBehavior.ANTI_ALIAS)

        meta = (f"Indisponível: {self.reason}" if self.reason
                else " · ".join(x for x in (video.channel, fmt.duration(video.duration_seconds)
                                            if video.duration_seconds is not None else None) if x))
        self._status = ft.Text("", size=12, width=120, text_align=ft.TextAlign.RIGHT, max_lines=1)
        self.control = ft.Container(
            ft.Row(
                [
                    self.checkbox,
                    ft.Text(str(index), size=12, color=p.muted, width=28, text_align=ft.TextAlign.RIGHT),
                    thumb,
                    ft.Column(
                        [
                            ft.Text(video.title, color=p.muted if self.reason else p.text,
                                    weight=ft.FontWeight.W_500, max_lines=1,
                                    overflow=ft.TextOverflow.ELLIPSIS, tooltip=video.title),
                            ft.Text(meta, size=12, color=p.warning if self.reason else p.muted,
                                    max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                        ],
                        spacing=2, expand=True,
                    ),
                    self._status,
                ],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.Padding.symmetric(horizontal=8, vertical=6),
            border=ft.Border.only(bottom=ft.BorderSide(1, p.outline)),
        )

    @property
    def selected(self) -> bool:
        return bool(self.checkbox.value) and not self.reason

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


class PlaylistView:
    def __init__(self, ctx: UiContext, url: str, player: PreviewPlayer,
                 on_show_queue: Callable[[], Awaitable[None]], catalog: bool = False):
        self._ctx = ctx
        self._url = url
        self._catalog = catalog  # Spotify/Deezer/Apple Music/TIDAL: faixas procuradas no YouTube
        self._load_task: asyncio.Task | None = None
        self._player = player
        self._on_show_queue = on_show_queue
        self.playlist: Playlist | None = None
        self.rows: list[PlaylistRow] = []
        self._rows_by_key: dict[str, list[PlaylistRow]] = {}
        self._batches: list[DownloadBatch] = []
        self._unsubscribe = None
        self.control = ft.Container(expand=True, padding=ft.Padding.symmetric(horizontal=32, vertical=20))
        self._refresh = CoalescedUpdate(self._flush)
        self._show_loading()

    # --- ciclo de vida -------------------------------------------------------------
    def dispose(self) -> None:
        if self._load_task is not None and not self._load_task.done():
            self._load_task.cancel()  # para de procurar faixas ao sair da tela
        if self._unsubscribe:
            self._unsubscribe()
            self._unsubscribe = None

    def _safe_update(self) -> None:
        try:
            self.control.update()
        except RuntimeError:
            pass

    def _flush(self) -> None:
        self.control.update()

    async def load(self) -> None:
        self._show_loading()
        self._safe_update()
        self._load_task = asyncio.current_task()
        try:
            if self._catalog:
                playlist = await self._ctx.services.get_catalog_playlist(
                    self._url, on_read=self._on_catalog_read, progress=self._on_search_progress)
            else:
                playlist = await self._ctx.services.get_playlist(self._url)
        except asyncio.CancelledError:
            return
        except AppError as exc:
            log.info("playlist indisponível: %s", type(exc).__name__)
            self._show_error(exc.user_message)
        else:
            self.playlist = playlist
            self._render(playlist)
        self._safe_update()

    # --- estados -------------------------------------------------------------------
    def _show_loading(self, message: str | None = None, fraction: float | None = None) -> None:
        """Bloco recriado a cada mudança: alterar o texto no lugar não chega à tela."""
        p = self._ctx.palette
        self.loading_message = message or ("Lendo a lista de faixas..." if self._catalog
                                           else "Consultando a playlist...")
        controls = [ft.ProgressRing(), ft.Text(self.loading_message, color=p.muted)]
        if fraction is not None:
            controls.append(ft.ProgressBar(width=320, value=fraction))
        self.control.content = centered(controls)

    def _on_catalog_read(self, collection: CatalogCollection) -> None:
        service = SERVICE_LABELS.get(collection.service, collection.service)
        self._show_loading(f"{len(collection.tracks)} faixas lidas do {service}. "
                           "Procurando cada uma no YouTube...", 0.0)
        self._safe_update()

    def _on_search_progress(self, done: int, total: int) -> None:
        self._show_loading(f"Procurando no YouTube: {done} de {total} faixas",
                           done / total if total else None)
        self._refresh.request()

    def _show_error(self, message: str) -> None:
        p = self._ctx.palette

        async def retry(_e):
            await self.load()

        self.control.content = centered(
            [
                ft.Icon(ft.Icons.ERROR_OUTLINE, size=48, color=p.error),
                ft.Text("Não foi possível abrir esta playlist", size=18, weight=ft.FontWeight.W_600,
                        color=p.text),
                ft.Text(message, color=p.muted, text_align=ft.TextAlign.CENTER, width=520),
                ft.OutlinedButton("Tentar novamente", icon=ft.Icons.REFRESH, on_click=retry),
            ],
        )

    def _render(self, playlist: Playlist) -> None:
        ctx, p = self._ctx, self._ctx.palette

        # preview: miniatura + play do item escolhido; nada toca ao abrir
        self._preview_host = ft.Container()
        self._preview_caption = ft.Text("", size=12, color=p.muted, max_lines=1,
                                        overflow=ft.TextOverflow.ELLIPSIS)
        first = next((v for v in playlist.entries if not unavailable_reason(v)), None)
        if first is not None:
            self._set_preview(first)

        counts = [f"{len(playlist.entries)} itens listados"]
        if playlist.entry_count and playlist.entry_count != len(playlist.entries):
            counts[0] = f"{len(playlist.entries)} de {playlist.entry_count} itens listados"
        if playlist.unavailable_count:
            counts.append(f"{playlist.unavailable_count} indisponíveis")
        notes = []
        if self._catalog and playlist.unavailable_count:
            notes.append(f"{playlist.unavailable_count} faixas sem correspondência confiável no "
                         "YouTube (artista, título e duração) não serão baixadas.")
        if playlist.truncated:
            notes.append("Playlist grande: apenas os primeiros itens foram listados.")
        if playlist.hidden_count:
            notes.append(f"{playlist.hidden_count} itens indisponíveis foram ocultados pela origem.")

        self._count_text = ft.Text("", size=13, color=p.muted)
        self._download_btn = ft.FilledButton("Baixar seleção", icon=ft.Icons.DOWNLOAD,
                                             on_click=self._ask_download, disabled=True)
        self._batch_panel = BatchPanel(ctx, self._cancel_batch, self._open_batch, show_title=False)

        info = ft.Column(
            [
                ft.Text(playlist.source_label or "PLAYLIST", size=11, color=p.accent,
                        weight=ft.FontWeight.BOLD),
                ft.Text(playlist.title, size=22, weight=ft.FontWeight.BOLD, color=p.text,
                        max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                ft.Text(" · ".join(x for x in (playlist.channel, *counts) if x), size=13, color=p.muted),
                *[ft.Text(n, size=12, color=p.warning) for n in notes],
                *([ft.Container(notice_list(ctx, CATALOG_NOTICES, size=12), bgcolor=p.surface,
                                border=ft.Border.all(1, p.outline), border_radius=8,
                                padding=ft.Padding.symmetric(horizontal=12, vertical=8))]
                  if self._catalog else []),
                ft.Row(  # sem wrap: um filho expansível dentro de Wrap quebra o layout do Flutter
                    [
                        ft.OutlinedButton("Selecionar todos", icon=ft.Icons.DONE_ALL,
                                          on_click=self._select_all),
                        ft.TextButton("Limpar seleção", icon=ft.Icons.CLEAR, on_click=self._clear),
                        self._count_text,
                        ft.Container(expand=True),
                        self._download_btn,
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                self._batch_panel.control,
            ],
            spacing=6,
        )

        self.rows = []
        self._rows_by_key = {}
        queue = ctx.services.queue
        for i, video in enumerate(playlist.entries, 1):
            row = PlaylistRow(ctx, i, video, self._on_selection_change, self._preview_item)
            row.set_job(queue.latest_for(video.key) if not row.reason else None)
            self.rows.append(row)
            self._rows_by_key.setdefault(video.key, []).append(row)
        self._list = ft.ListView([r.control for r in self.rows], expand=True, spacing=0,
                                 build_controls_on_demand=True)

        self.control.content = ft.Column(
            [
                ft.ResponsiveRow(
                    [
                        ft.Column([self._preview_host, self._preview_caption],
                                  col={"xs": 12, "md": 4, "lg": 3}, spacing=4),
                        ft.Container(info, col={"xs": 12, "md": 8, "lg": 9}),
                    ],
                    spacing=20, vertical_alignment=ft.CrossAxisAlignment.START,
                ),
                ft.Divider(color=p.outline, height=1),
                self._list,
            ],
            spacing=12, expand=True,
        )
        self._update_selection_ui()
        self._unsubscribe = queue.add_listener(self._on_job)

    # --- preview -------------------------------------------------------------------
    def _set_preview(self, video: Video) -> PreviewSurface:
        def error(message: str):
            async def open_browser(_e):
                await ft.UrlLauncher().launch_url(video.webpage_url)
            self._ctx.toast(message, error=True, action="Abrir no navegador", on_action=open_browser)

        surface = PreviewSurface(self._ctx, self._player, video, error, border_radius=10, play_icon_size=32)
        self._preview_host.content = surface.control
        self._preview_caption.value = f"Preview: {video.title}"
        return surface

    async def _preview_item(self, video: Video) -> None:
        await self._player.stop()
        surface = self._set_preview(video)
        self._safe_update()
        await surface.play()

    # --- seleção -------------------------------------------------------------------
    @property
    def selected(self) -> list[Video]:
        return [r.video for r in self.rows if r.selected]

    def _update_selection_ui(self) -> None:
        n = len(self.selected)
        available = sum(1 for r in self.rows if not r.reason)
        self._count_text.value = f"{n} de {available} selecionados"
        self._download_btn.content = f"Baixar seleção ({n})" if n else "Baixar seleção"
        self._download_btn.disabled = n == 0

    def _on_selection_change(self) -> None:
        self._update_selection_ui()
        self._refresh.request()

    def _set_all(self, value: bool) -> None:
        for row in self.rows:
            if not row.reason:
                row.checkbox.value = value
        self._update_selection_ui()
        self._safe_update()

    def _select_all(self, _e) -> None:
        self._set_all(True)

    def _clear(self, _e) -> None:
        self._set_all(False)

    # --- download do lote ------------------------------------------------------------
    async def _ask_download(self, _e) -> None:
        videos = self.selected
        if not videos:
            return
        heading = f"{len(videos)} {'item' if len(videos) == 1 else 'itens'} de “{self.playlist.title}”"

        async def start(profile: AudioProfile, folder: str) -> None:
            try:
                batch = await self._ctx.services.start_batch(self.playlist.title, videos, Path(folder), profile)
            except AppError as exc:
                self._ctx.toast(exc.user_message, error=True)
                return
            self._batches.append(batch)
            self._refresh_batch()
            for job in self._ctx.services.queue.batch_jobs(batch.id):
                self._on_job(job)

            async def show_queue(_e):
                await self._on_show_queue()

            self._ctx.toast(f"{len(batch.job_ids)} itens adicionados à fila.", action="Ver fila",
                            on_action=show_queue)
            self._safe_update()

        download_with_options(self._ctx, heading, start, title="Baixar seleção",
                              notices=CATALOG_NOTICES[:2] if self._catalog else ())

    def _refresh_batch(self) -> None:
        batch = self._batches[-1] if self._batches else None
        jobs = self._ctx.services.queue.batch_jobs(batch.id) if batch else []
        self._batch_panel.set_batch(batch, jobs)

    async def _cancel_batch(self, batch: DownloadBatch) -> None:
        self._ctx.services.queue.cancel_batch(batch.id)

    async def _open_batch(self, batch: DownloadBatch) -> None:
        await self._ctx.services.open_folder(batch.output_dir)

    def _on_job(self, job: DownloadJob) -> None:
        rows = self._rows_by_key.get(job.video.key)
        if rows:
            for row in rows:
                row.set_job(job)
        if job.batch_id and any(b.id == job.batch_id for b in self._batches):
            self._refresh_batch()
        if rows or job.batch_id:
            self._refresh.request()
