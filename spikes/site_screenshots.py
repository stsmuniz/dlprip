"""Gera as capturas de tela do site (site/assets/img) com o app real e conteúdo livre.

Usa só filmes abertos da Blender Foundation (CC BY) no YouTube e no Internet Archive. Baixa de
verdade o áudio do Big Buck Bunny para a captura do download; o arquivo é apagado no fim.

Uso (na raiz do projeto):
    set DLPRIP_CONFIG_DIR=<pasta temporária>   (isola configurações e logs)
    uv run python spikes/site_screenshots.py [pasta_saida] [pasta_download]

Padrões: pasta_saida = site/assets/img; pasta_download = C:\\Users\\Public\\Music (aparece nas
capturas). Gera os .webp das telas e o og.jpg (prévia para redes sociais).
"""

import asyncio
import ctypes
import io
import sys
import traceback
from pathlib import Path

import flet as ft
from PIL import Image

from dlprip import app as app_module
from dlprip.domain.jobs import JobStatus
from dlprip.domain.models import PROFILES
from dlprip.infrastructure.ytdlp import downloader as downloader_module
from dlprip.ui import shell as shell_module
from dlprip.ui.views import settings_view as settings_module

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "site/assets/img")
DOWNLOAD_DIR = Path(sys.argv[2] if len(sys.argv) > 2 else r"C:\Users\Public\Music")
SIZE = (1264, 761)  # área do app nas capturas
OG_SIZE = (1200, 630)

VIDEO = "https://www.youtube.com/watch?v=aqz-KE-bpKQ"  # Big Buck Bunny
SEARCH = "blender open movie"
PLAYLIST = "https://www.youtube.com/playlist?list=PLav47HAVZMjnTFVZL-aImCQIC0uLZtNCz"
ARCHIVE = "https://archive.org/details/BigBuckBunny_124"
RATE_LIMIT = 3 * 1024 * 1024  # B/s: deixa o download lento o bastante para capturar o meio

# limita a velocidade do download só neste script
_original_options = downloader_module.download_options


def _limited_options(*args, **kwargs):
    opts = _original_options(*args, **kwargs)
    opts["ratelimit"] = RATE_LIMIT
    return opts


downloader_module.download_options = _limited_options

# chave de rolagem para a seção "Sobre" das configurações
_original_section = settings_module.SettingsView._section


def _keyed_section(self, title, body):
    control = _original_section(self, title, body)
    if title == "Sobre":
        control.key = ft.ScrollKey("sobre")
    return control


settings_module.SettingsView._section = _keyed_section


def _cursor_position() -> tuple[int, int] | None:
    """Posição do mouse (Windows), para tirar a janela de baixo dele: sem dicas de botão."""
    try:
        point = (ctypes.c_long * 2)()
        ctypes.windll.user32.GetCursorPos(point)
        return point[0], point[1]
    except (AttributeError, OSError):
        return None


async def main(page: ft.Page):
    OUT.mkdir(parents=True, exist_ok=True)
    page.enable_screenshots = True
    holder = {}
    original_init = shell_module.AppShell.__init__

    def capture_init(self, *a, **k):
        original_init(self, *a, **k)
        holder["shell"] = self

    shell_module.AppShell.__init__ = capture_init
    log = open(OUT / "site_screenshots.log", "w", encoding="utf-8")
    created: list[Path] = []

    async def grab() -> Image.Image:
        return Image.open(io.BytesIO(await page.take_screenshot(pixel_ratio=1))).convert("RGB")

    async def shot(name: str, wait: float = 0.8) -> Image.Image:
        await asyncio.sleep(wait)
        image = await grab()
        if image.size != SIZE:
            raise RuntimeError(f"{name}: captura {image.size}, esperado {SIZE}")
        image.save(OUT / f"{name}.webp", "WEBP", quality=82, method=6)
        log.write(f"ok {name}\n")
        log.flush()
        return image

    async def wait_for(cond, timeout=90, step=0.1):
        for _ in range(int(timeout / step)):
            if cond():
                return
            await asyncio.sleep(step)
        raise TimeoutError("condição não atingida")

    async def fit_window():
        """Ajusta a janela até a área do app medir exatamente SIZE."""
        for _ in range(4):
            await asyncio.sleep(0.8)
            w, h = (await grab()).size
            if (w, h) == SIZE:
                return
            page.window.width += SIZE[0] - w
            page.window.height += SIZE[1] - h
            page.update()
        raise RuntimeError("não foi possível ajustar o tamanho da janela")

    try:
        await app_module.main(page)
        shell = holder["shell"]
        services = shell.services
        await services.save_settings(services.settings.updated(default_output_dir=str(DOWNLOAD_DIR)))
        page.window.width, page.window.height = SIZE[0] + 16, SIZE[1] + 39
        cursor = _cursor_position()
        if cursor is not None:  # janela no canto oposto ao do mouse
            page.window.left = 0 if cursor[0] > SIZE[0] + 40 else cursor[0] + 40
            page.window.top = 0 if cursor[1] > SIZE[1] + 80 else max(cursor[1] - SIZE[1] - 80, 0)
            if page.window.top == 0 and cursor[1] <= SIZE[1] + 80 and page.window.left == 0:
                page.window.left = cursor[0] + 40
        page.update()
        await fit_window()

        await shot("inicio", wait=1.5)

        # detalhe, preview, confirmação, download e fila
        await shell.submit(VIDEO)
        view = shell._workspace
        await wait_for(lambda: getattr(view, "_video", None) is not None)
        await shot("detalhe-youtube", wait=3)

        await view._preview(None)
        await shot("preview", wait=7)
        await shell.player.stop()
        await asyncio.sleep(1)

        await view._ask_download(None)
        await shot("confirmar", wait=1.2)
        page.pop_dialog()
        await asyncio.sleep(0.5)

        await view._start(PROFILES["mp3_320"])
        job = services.queue.jobs[-1]
        await wait_for(lambda: job.status == JobStatus.DOWNLOADING and (job.progress or 0) >= 0.25
                       or job.is_terminal, step=0.05)
        if job.is_terminal:
            raise RuntimeError(f"download terminou antes da captura: {job.status}")
        baixando = await shot("baixando", wait=0)

        await wait_for(lambda: job.is_terminal, timeout=300)
        if job.status != JobStatus.COMPLETED:
            raise RuntimeError(f"download falhou: {job.status} {job.error}")
        if job.output_path:
            created.append(Path(job.output_path))
        await shell.navigate(shell_module.QUEUE)
        await shot("fila-concluido", wait=0.6)

        # pesquisa
        await shell.submit(SEARCH)
        results = shell._workspace
        await wait_for(lambda: results.session.results or results.session.exhausted)
        await shot("pesquisa", wait=5)

        # playlist com três itens marcados
        await shell.submit(PLAYLIST)
        playlist = shell._workspace
        await wait_for(lambda: playlist.playlist is not None)
        for row in [r for r in playlist.rows if not r.reason][:3]:
            row.checkbox.value = True
        playlist._on_selection_change()
        await shot("playlist", wait=4)

        # outro site
        await shell.submit(ARCHIVE)
        archive = shell._workspace
        await wait_for(lambda: getattr(archive, "_video", None) is not None)
        await shot("detalhe-archive", wait=4)

        # Configurações → Sobre
        await shell.navigate(shell_module.SETTINGS)
        settings = shell._route_view
        await asyncio.sleep(3)  # diagnóstico preenche as versões
        await settings._scroll_column.scroll_to(scroll_key=ft.ScrollKey("sobre"), duration=0)
        await shot("sobre", wait=1)

        # prévia para redes sociais: a captura do download reduzida e recortada no topo
        scale = OG_SIZE[0] / SIZE[0]
        og = baixando.resize((OG_SIZE[0], round(SIZE[1] * scale)), Image.LANCZOS).crop((0, 0, *OG_SIZE))
        og.save(OUT / "og.jpg", "JPEG", quality=88, optimize=True, progressive=True)
        log.write("ok og\nCAPTURAS OK\n")
    except Exception:
        log.write("CAPTURAS FALHARAM\n" + traceback.format_exc())
    finally:
        for path in created:
            path.unlink(missing_ok=True)
        log.close()
        await page.window.close()


if __name__ == "__main__":
    ft.run(main, assets_dir=str(app_module.ASSETS_DIR))
