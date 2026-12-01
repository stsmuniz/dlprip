"""Smoke test visual da UI: navega pelos estados e salva screenshots.

Uso:
    set YAD_CONFIG_DIR=<pasta temporária>   (isola settings.json)
    uv run python spikes/ui_smoke.py <pasta_screenshots> [URL_autorizada] [pasta_download]
"""

import asyncio
import sys
import traceback
from pathlib import Path

import flet as ft

from youtube_audio_downloader import app as app_module
from youtube_audio_downloader.domain.models import PROFILES
from youtube_audio_downloader.ui import shell as shell_module

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "screenshots")
VIDEO_URL = sys.argv[2] if len(sys.argv) > 2 else None
DOWNLOAD_DIR = Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else None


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

    async def shot(name, wait=0.6):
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

        await shot("01_home")
        await shell.submit("   ")
        await shot("02_home_empty_error")
        await shell.submit("https://vimeo.com/123")
        await shot("03_invalid_url")
        await shell.submit("lofi beats para estudar")
        await shot("04_search_placeholder")
        await shell.submit("https://www.youtube.com/playlist?list=PLabc123")
        await shot("05_playlist_placeholder")
        await shell.navigate(shell_module.SETTINGS)
        await shot("06_settings")

        if VIDEO_URL:
            await shell.submit(VIDEO_URL)
            await shot("07_detail_loading", wait=0.2)
            view = shell._workspace
            await wait_for(lambda: view._video is not None or "Não foi possível" in str(view.control.content))
            await shot("08_detail_loaded_no_autoplay", wait=6)
            assert shell.player._video is None, "nada deve tocar sem clique"

            await view._preview(None)
            await shot("09_preview_playing", wait=5)
            await shell.navigate(shell_module.QUEUE)
            await shell.navigate(shell_module.WORKSPACE)
            await shot("09b_back_to_thumbnail")
            assert shell.player._video is None

            if DOWNLOAD_DIR:
                DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
                view._folder.set_value(str(DOWNLOAD_DIR))
                view._set_folder_ok(True)
                page.update()
                await view._ask_download(None)
                await shot("10_confirm_dialog")
                page.pop_dialog()
                await view._start(PROFILES["mp3_320"])
                job = shell.services.queue.jobs[-1]
                await wait_for(lambda: job.status == "downloading" and (job.progress or 0) > 0.2)
                await shot("11_detail_downloading", wait=0.1)
                await shell.navigate(shell_module.QUEUE)
                await shot("12_queue_active", wait=0.3)
                await wait_for(lambda: job.is_terminal, timeout=180)
                await shot("13_queue_done")
                await shell.navigate(shell_module.WORKSPACE)
                await shot("14_detail_done")
                log.write(f"job final: {job.status} {job.output_path}\n")

        page.window.width = 760
        page.update()
        await shell.navigate(shell_module.HOME)
        await shot("15_home_narrow")
        log.write("SMOKE OK\n")
    except Exception:
        log.write("SMOKE FAIL\n" + traceback.format_exc())
    finally:
        log.close()
        await page.window.close()


if __name__ == "__main__":
    ft.run(main)
