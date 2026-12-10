"""Smoke visual dos links de catálogos com DRM (Spotify, Deezer, Apple Music, TIDAL).

Só lê a lista e procura as faixas no YouTube; não baixa nada (as faixas são protegidas).

Uso:
    set DLPRIP_CONFIG_DIR=<pasta temporária>
    uv run python spikes/ui_smoke_catalog.py <pasta_screenshots> <URL_do_catalogo>
"""

import asyncio
import sys
import traceback
from pathlib import Path

import flet as ft

from dlprip import app as app_module
from dlprip.ui import shell as shell_module

OUT = Path(sys.argv[1])
URL = sys.argv[2]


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

    async def wait_for(cond, timeout=120):
        for _ in range(int(timeout / 0.1)):
            if cond():
                return
            await asyncio.sleep(0.1)
        raise TimeoutError("condição não atingida")

    try:
        await app_module.main(page)
        shell = holder["shell"]
        await shell.submit(URL)
        view = shell._workspace
        await wait_for(lambda: "Procurando no YouTube" in (view.loading_message or "")
                       or view.playlist is not None)
        await shot("01_searching", wait=0.3)
        await shot("01b_searching", wait=2)
        await wait_for(lambda: view.playlist is not None or "Não foi possível" in str(view.control.content))
        await shot("02_list", wait=2)
        pl = view.playlist
        log.write(f"{pl.source_label}: {pl.title!r} itens={len(pl.entries)} "
                  f"sem correspondência={pl.unavailable_count}\n")
        view._select_all(None)
        await view._ask_download(None)
        await shot("03_download_dialog", wait=1.2)
        page.pop_dialog()

        # sair durante a busca cancela as pesquisas restantes
        await shell.submit(URL)
        second = shell._workspace
        await asyncio.sleep(1.5)
        await shell.submit("teste")
        await asyncio.sleep(0.5)
        log.write(f"cancelada ao sair: {second._load_task.cancelled() or second._load_task.done()}\n")
        log.write("SMOKE OK\n")
    except Exception:
        log.write("SMOKE FAIL\n" + traceback.format_exc())
    finally:
        log.close()
        await page.window.close()


if __name__ == "__main__":
    ft.run(main, assets_dir=str(app_module.ASSETS_DIR))
