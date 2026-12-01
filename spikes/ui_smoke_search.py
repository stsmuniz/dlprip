"""Smoke visual do M3 (pesquisa): grade, carregar mais, preview, detalhe/voltar, diálogo, vazio.

Uso:
    set YAD_CONFIG_DIR=<pasta temporária>
    uv run python spikes/ui_smoke_search.py <pasta_screenshots> "<termos>"
"""

import asyncio
import sys
import traceback
from pathlib import Path

import flet as ft

from youtube_audio_downloader import app as app_module
from youtube_audio_downloader.ui import shell as shell_module

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "screenshots_search")
QUERY = sys.argv[2] if len(sys.argv) > 2 else "blender open movie"
NO_RESULTS = "zzqxjvkw qqzzyyx 9123871 inexistente"


async def main(page: ft.Page):
    OUT.mkdir(parents=True, exist_ok=True)
    page.enable_screenshots = True
    holder = {}
    original_init = shell_module.AppShell.__init__

    def capture_init(self, *a, **k):
        original_init(self, *a, **k)
        holder["shell"] = self

    shell_module.AppShell.__init__ = capture_init
    log = open(OUT / "smoke.log", "w", encoding="utf-8")

    async def shot(name, wait=0.8):
        await asyncio.sleep(wait)
        (OUT / f"{name}.png").write_bytes(await page.take_screenshot(pixel_ratio=1))
        log.write(f"ok {name}\n")
        log.flush()

    async def wait_for(cond, timeout=60):
        for _ in range(int(timeout / 0.1)):
            if cond():
                return
            await asyncio.sleep(0.1)
        raise TimeoutError("condição não atingida")

    try:
        await app_module.main(page)
        shell = holder["shell"]

        await shell.submit(QUERY)
        await shot("01_loading", wait=0.2)
        view = shell._workspace
        await wait_for(lambda: view.session.results or view.session.exhausted)
        await shot("02_results", wait=2.5)
        first_count = len(view.session.results)
        log.write(f"primeira página: {first_count}\n")

        await view._load_more_click(None)
        log.write(f"após carregar mais: {len(view.session.results)}\n")
        await view._results.scroll_to(offset=-1, duration=0)
        await shot("03_load_more_end", wait=2)
        await view._results.scroll_to(offset=0, duration=0)

        cards = list(view._cards.values())
        assert shell.player._video is None, "nada deve tocar sem clique"
        await cards[0].surface.play()
        await shot("04_preview_card1", wait=4)
        await cards[1].surface.play()
        await shot("05_preview_card2", wait=4)
        log.write(f"card1 tocando={cards[0].surface.playing and cards[0].control.content is not None}\n")

        await shell._open_from_results(cards[0].video)
        detail = shell._workspace
        await wait_for(lambda: detail._video is not None)
        await shot("06_detail_from_results", wait=1.5)
        await shell._back_to_results()
        await shot("07_back_to_results")
        log.write(f"resultados preservados: {len(shell._workspace.session.results)} "
                  f"(mesma view: {shell._workspace is view})\n")

        await view._download(cards[0].video)
        await shot("08_download_dialog", wait=1.2)
        page.pop_dialog()

        if len(sys.argv) > 3:  # pasta de download: baixa o 1º resultado e acompanha o cartão
            from youtube_audio_downloader.domain.models import PROFILES
            job = await shell.services.start_download(cards[0].video, Path(sys.argv[3]).resolve(),
                                                      PROFILES["mp3_320"])
            await wait_for(lambda: job.status not in ("pending", "inspecting"))
            await shot("08b_card_downloading", wait=0.1)
            await wait_for(lambda: job.is_terminal, timeout=240)
            await shot("08c_card_done")
            log.write(f"download pelo cartão: {job.status} {job.output_path}\n")

        page.window.width = 760
        page.update()
        await shot("09_narrow_two_columns", wait=1.2)
        page.window.width = 1100
        page.update()

        await shell.submit(NO_RESULTS)
        empty = shell._workspace
        await wait_for(lambda: empty.session.exhausted)
        await shot("10_no_results")
        log.write("SMOKE OK\n")
    except Exception:
        log.write("SMOKE FAIL\n" + traceback.format_exc())
    finally:
        log.close()
        await page.window.close()


if __name__ == "__main__":
    ft.run(main)
