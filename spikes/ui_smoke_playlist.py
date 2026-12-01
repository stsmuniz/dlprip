"""Smoke visual do M4 (playlists e lotes).

Uso:
    set YAD_CONFIG_DIR=<pasta temporária>
    uv run python spikes/ui_smoke_playlist.py <pasta_screenshots> <URL_playlist> <pasta_download> [URL_video_com_list]
Use apenas playlists com conteúdo autorizado/licença livre.
"""

import asyncio
import sys
import traceback
from pathlib import Path

import flet as ft

from youtube_audio_downloader import app as app_module
from youtube_audio_downloader.domain.models import PROFILES
from youtube_audio_downloader.ui import shell as shell_module

OUT = Path(sys.argv[1])
PLAYLIST_URL = sys.argv[2]
DOWNLOAD_DIR = Path(sys.argv[3]).resolve()
WATCH_WITH_LIST = sys.argv[4] if len(sys.argv) > 4 else None


async def main(page: ft.Page):
    OUT.mkdir(parents=True, exist_ok=True)
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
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
        services = shell.services

        await shell.submit(PLAYLIST_URL)
        await shot("01_loading", wait=0.2)
        view = shell._workspace
        await wait_for(lambda: view.playlist is not None or "Não foi possível" in str(view.control.content))
        await shot("02_playlist", wait=2)
        pl = view.playlist
        log.write(f"playlist: {pl.title!r} itens={len(pl.entries)} contagem={pl.entry_count} "
                  f"indisponíveis={pl.unavailable_count}\n")
        assert shell.player._video is None, "nada deve tocar sem clique"

        view._select_all(None)
        await shot("03_select_all", wait=0.5)
        log.write(f"selecionar todos: {len(view.selected)}\n")
        view._clear(None)

        shortest = sorted((r for r in view.rows if not r.reason and r.video.duration_seconds),
                          key=lambda r: r.video.duration_seconds)[:3]
        for row in shortest:
            row.checkbox.value = True
        view._on_selection_change()
        await shot("04_three_selected", wait=0.5)

        await view._preview_item(shortest[0].video)
        await shot("05_preview_item", wait=4)
        await shell.player.stop()

        await view._ask_download(None)
        await shot("06_download_dialog", wait=1.2)
        page.pop_dialog()

        batch = await services.start_batch(pl.title, view.selected, DOWNLOAD_DIR, PROFILES["mp3_320"])
        view._batches.append(batch)
        view._refresh_batch()
        for job in services.queue.batch_jobs(batch.id):
            view._on_job(job)
        jobs = services.queue.batch_jobs(batch.id)
        await wait_for(lambda: jobs[0].is_terminal and not jobs[1].status == "pending", timeout=180)
        await shot("07_batch_running", wait=0.1)
        await shell.navigate(shell_module.QUEUE)
        await shot("08_queue_batch", wait=0.3)
        await wait_for(lambda: all(j.is_terminal for j in jobs), timeout=300)
        await shot("09_queue_batch_done")
        await shell.navigate(shell_module.WORKSPACE)
        await shot("10_playlist_after_batch")
        log.write("lote 1: " + ", ".join(f"{j.status}" for j in jobs) + "\n")

        # lote cancelado
        others = [r.video for r in view.rows if not r.reason and r not in shortest][:2]
        batch2 = await services.start_batch(pl.title, others, DOWNLOAD_DIR, PROFILES["mp3_320"])
        await asyncio.sleep(0.3)
        services.queue.cancel_batch(batch2.id)
        await services.queue.wait_idle()
        await shell.navigate(shell_module.QUEUE)
        await shot("11_queue_cancelled_batch", wait=0.5)
        for card in shell._route_view._list.controls:  # expande os itens dos lotes
            card.content.controls[1].expanded = True
        page.update()
        await shot("11b_queue_items_expanded", wait=0.8)
        log.write("lote 2: " + ", ".join(f"{j.status}" for j in services.queue.batch_jobs(batch2.id)) + "\n")

        if WATCH_WITH_LIST:
            await shell.submit(WATCH_WITH_LIST)
            detail = shell._workspace
            await wait_for(lambda: detail._video is not None)
            await shot("12_detail_with_list", wait=1.5)
            await shell._open_as_playlist(
                "https://www.youtube.com/playlist?list=" + detail._target.playlist_id)
            pv = shell._workspace
            await wait_for(lambda: pv.playlist is not None)
            await shot("13_opened_playlist_from_detail", wait=1)

        files = sorted(p.name for p in DOWNLOAD_DIR.iterdir())
        log.write(f"arquivos: {files}\n")
        log.write("SMOKE OK\n")
    except Exception:
        log.write("SMOKE FAIL\n" + traceback.format_exc())
    finally:
        log.close()
        await page.window.close()


if __name__ == "__main__":
    ft.run(main)
