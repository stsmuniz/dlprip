"""Miniatura 16:9 com botão de play central; vira player só após clique explícito (§11).

Regra: nenhum vídeo é reproduzido ao renderizar uma tela ou lista. O player é criado apenas
quando o usuário clica no botão de play sobre a miniatura ou em uma ação "Preview" que chame
`play()`. Como o PreviewPlayer é único, iniciar outro preview devolve a miniatura a este.
"""

from collections.abc import Callable

import flet as ft

from youtube_audio_downloader.domain.errors import AppError
from youtube_audio_downloader.domain.models import Video
from youtube_audio_downloader.ui.components.preview_player import PreviewPlayer
from youtube_audio_downloader.ui.context import UiContext


class PreviewSurface:
    def __init__(
        self,
        ctx: UiContext,
        player: PreviewPlayer,
        video: Video,
        on_error: Callable[[str], None],
        border_radius: int = 12,
        play_icon_size: int = 44,
    ):
        self._ctx = ctx
        self._player = player
        self._video = video
        self._on_error = on_error
        self._play_icon_size = play_icon_size
        self.playing = False
        self.control = ft.Container(
            aspect_ratio=16 / 9, border_radius=border_radius, bgcolor="#000000",
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        )
        self.show_thumbnail()

    def show_thumbnail(self) -> None:
        p = self._ctx.palette
        video = self._video
        thumb = (
            ft.Image(src=video.thumbnail_url, fit=ft.BoxFit.COVER, expand=True,
                     error_content=ft.Icon(ft.Icons.IMAGE_NOT_SUPPORTED, color=p.muted))
            if video.thumbnail_url
            else ft.Icon(ft.Icons.MUSIC_VIDEO, size=64, color=p.muted)
        )

        async def click(_e):
            await self.play()

        self.playing = False
        self.control.content = ft.Stack(
            [
                ft.Container(thumb, expand=True, alignment=ft.Alignment.CENTER),
                ft.Container(
                    ft.IconButton(
                        ft.Icons.PLAY_ARROW_ROUNDED, icon_size=self._play_icon_size,
                        icon_color="#FFFFFF", bgcolor="#80000000", on_click=click,
                        tooltip="Reproduzir preview",
                    ),
                    alignment=ft.Alignment.CENTER, expand=True,
                ),
            ],
            expand=True,
        )

    async def play(self) -> None:
        """Inicia o preview. Só deve ser chamado a partir de uma ação do usuário."""
        self.control.content = ft.Container(ft.ProgressRing(), alignment=ft.Alignment.CENTER)
        self._safe_update()

        def restore():
            self.show_thumbnail()
            self._safe_update()

        try:
            await self._player.play(self.control, self._video.webpage_url, restore, self._on_error)
        except AppError as exc:
            restore()
            self._on_error(exc.user_message)
        else:
            self.playing = True

    def _safe_update(self) -> None:
        try:
            self.control.update()
        except RuntimeError:  # ainda não está na página
            pass
