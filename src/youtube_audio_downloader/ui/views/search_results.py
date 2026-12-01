"""Resultados de pesquisa em grade responsiva com "carregar mais" (§8.2, RF-005/006, T-05)."""

import logging
from collections.abc import Awaitable, Callable
from pathlib import Path

import flet as ft

from youtube_audio_downloader.application.search import SearchSession
from youtube_audio_downloader.domain.errors import AppError
from youtube_audio_downloader.domain.jobs import DownloadJob
from youtube_audio_downloader.domain.models import AudioProfile, Video
from youtube_audio_downloader.ui.components.preview_player import PreviewPlayer
from youtube_audio_downloader.ui.components.result_card import ResultCard
from youtube_audio_downloader.ui.context import UiContext
from youtube_audio_downloader.ui.dialogs import download_with_options
from youtube_audio_downloader.ui.views.simple import empty_state

log = logging.getLogger("yad.ui.search")


class SearchResultsView:
    def __init__(self, ctx: UiContext, query: str, player: PreviewPlayer,
                 on_open: Callable[[Video], Awaitable[None]]):
        self._ctx = ctx
        self._player = player
        self._on_open = on_open
        self.session: SearchSession = ctx.services.new_search(query)
        self._cards: dict[str, ResultCard] = {}
        p = ctx.palette

        self._grid = ft.ResponsiveRow(spacing=16, run_spacing=16)
        self._count = ft.Text("", size=13, color=p.muted)
        self._more_btn = ft.OutlinedButton("Carregar mais", icon=ft.Icons.EXPAND_MORE,
                                           on_click=self._load_more_click)
        self._more_busy = ft.ProgressRing(width=22, height=22, stroke_width=2, visible=False)
        self._footer_msg = ft.Text("", size=12, color=p.muted)
        self._results = ft.Column(
            [
                ft.Column([
                    ft.Text(f"Resultados para “{self.session.query}”", size=22,
                            weight=ft.FontWeight.BOLD, color=p.text),
                    self._count,
                ], spacing=2),
                self._grid,
                ft.Row([self._more_btn, self._more_busy, self._footer_msg],
                       alignment=ft.MainAxisAlignment.CENTER),
            ],
            spacing=16, scroll=ft.ScrollMode.AUTO, expand=True,
        )
        self.control = ft.Container(expand=True, padding=ft.Padding.symmetric(horizontal=32, vertical=20))
        self._show_loading()
        self._unsubscribe = ctx.services.queue.add_listener(self._on_job)

    # --- ciclo de vida -------------------------------------------------------------
    def dispose(self) -> None:
        if self._unsubscribe:
            self._unsubscribe()
            self._unsubscribe = None

    def _safe_update(self) -> None:
        try:
            self.control.update()
        except RuntimeError:
            pass

    async def load(self) -> None:
        """Primeira página."""
        self._show_loading()
        self._safe_update()
        try:
            new = await self.session.load_more()
        except AppError as exc:
            log.info("pesquisa falhou: %s", type(exc).__name__)
            self._show_error(exc.user_message)
        else:
            if not new:  # T-05
                self.control.content = empty_state(
                    self._ctx, ft.Icons.SEARCH_OFF, f"Nenhum resultado para “{self.session.query}”",
                    "Tente outros termos. O campo de pesquisa continua no topo.",
                )
            else:
                self._append(new)
                self.control.content = self._results
        self._safe_update()

    # --- estados -------------------------------------------------------------------
    def _show_loading(self) -> None:
        p = self._ctx.palette
        self.control.content = ft.Column(
            [ft.ProgressRing(), ft.Text(f"Pesquisando “{self.session.query}”...", color=p.muted)],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            alignment=ft.MainAxisAlignment.CENTER, expand=True,
        )

    def _show_error(self, message: str) -> None:
        p = self._ctx.palette

        async def retry(_e):
            await self.load()

        self.control.content = ft.Column(
            [
                ft.Icon(ft.Icons.ERROR_OUTLINE, size=48, color=p.error),
                ft.Text("Não foi possível pesquisar", size=18, weight=ft.FontWeight.W_600, color=p.text),
                ft.Text(message, color=p.muted, text_align=ft.TextAlign.CENTER, width=520),
                ft.OutlinedButton("Tentar novamente", icon=ft.Icons.REFRESH, on_click=retry),
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            alignment=ft.MainAxisAlignment.CENTER, expand=True, spacing=10,
        )

    def _append(self, videos: list[Video]) -> None:
        queue = self._ctx.services.queue
        for video in videos:
            card = ResultCard(self._ctx, self._player, video, self._on_open, self._download)
            card.set_job(queue.latest_for(video.key))
            self._cards[video.key] = card
            self._grid.controls.append(card.control)
        self._refresh_footer()

    def _refresh_footer(self) -> None:
        n = len(self.session.results)
        self._count.value = f"{n} resultado{'s' if n != 1 else ''}"
        self._more_btn.visible = self.session.can_load_more
        self._footer_msg.value = "" if self.session.can_load_more else "Fim dos resultados."

    async def _load_more_click(self, _e) -> None:
        self._more_btn.disabled = True
        self._more_busy.visible = True
        self._safe_update()
        try:
            new = await self.session.load_more()
        except AppError as exc:
            self._ctx.toast(exc.user_message, error=True)
        else:
            self._append(new)
        finally:
            self._more_btn.disabled = False
            self._more_busy.visible = False
            self._refresh_footer()
            self._safe_update()

    # --- download --------------------------------------------------------------------
    async def _download(self, video: Video) -> None:
        async def start(profile: AudioProfile, folder: str) -> None:
            try:
                await self._ctx.services.start_download(video, Path(folder), profile)
            except AppError as exc:
                self._ctx.toast(exc.user_message, error=True)
            else:
                self._ctx.toast(f"Adicionado à fila: {video.title}")

        download_with_options(self._ctx, video.title, start)

    def _on_job(self, job: DownloadJob) -> None:
        card = self._cards.get(job.video.key)
        if card is not None:
            card.set_job(job)
            try:
                card.control.update()
            except RuntimeError:
                pass
