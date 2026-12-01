"""Player de preview único, compartilhado por todas as telas (§11, §11.1)."""

import logging
from collections.abc import Callable

import flet as ft

from youtube_audio_downloader.domain.errors import PreviewError
from youtube_audio_downloader.ui.context import UiContext

try:  # flet-video é opcional: sem ele, o preview abre no navegador
    import flet_video as fv
except ImportError:  # pragma: no cover - depende do ambiente
    fv = None

log = logging.getLogger("yad.preview")


class PreviewPlayer:
    def __init__(self, ctx: UiContext):
        self._ctx = ctx
        self._video = None
        self._restore: Callable[[], None] | None = None

    @property
    def available(self) -> bool:
        return fv is not None

    async def play(
        self,
        host: ft.Container,
        url: str,
        restore: Callable[[], None],
        on_error: Callable[[str], None],
    ) -> None:
        """Busca uma URL de mídia nova e a reproduz em `host`. Para o player anterior antes."""
        await self.stop()
        if fv is None:
            raise PreviewError("O player embutido não está disponível neste sistema.")
        source = await self._ctx.services.preview_source(url)

        def handle_error(e):
            log.warning("player reportou erro: %s", e.data)
            on_error("O player embutido não conseguiu reproduzir este vídeo.")

        self._video = fv.Video(
            playlist=[fv.VideoMedia(source.media_url, http_headers=source.headers)],
            autoplay=True,
            fill_color="#000000",
            expand=True,
            on_error=handle_error,
        )
        self._restore = restore
        host.content = self._video
        host.update()
        log.info("preview iniciado (vídeo %s, formato %s)", source.video_id, source.selected_format)

    async def stop(self) -> None:
        """Para e libera a mídia atual, devolvendo o conteúdo original ao host."""
        video, restore = self._video, self._restore
        self._video, self._restore = None, None
        if video is None:
            return
        try:
            await video.stop()
        except Exception:  # o controle pode já ter sido removido da página
            pass
        if restore:
            restore()
