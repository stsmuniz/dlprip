"""Smoke test visual da UI: navega pelos estados e salva screenshots.

Uso:
    set YAD_CONFIG_DIR=<pasta temporária>   (isola settings.json)
    uv run python spikes/ui_smoke.py <pasta_screenshots>
"""

import asyncio
import sys
import traceback
from pathlib import Path

import flet as ft

from youtube_audio_downloader import app as app_module
from youtube_audio_downloader.ui import shell as shell_module

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "screenshots")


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
    try:
        await app_module.main(page)
        shell = holder["shell"]

        async def shot(name):
            await asyncio.sleep(0.6)
            (OUT / f"{name}.png").write_bytes(await page.take_screenshot(pixel_ratio=1))
            log.write(f"ok {name}\n")

        await shot("01_home")
        await shell.submit("   ")
        await shot("02_home_empty_error")
        await shell.submit("lofi beats para estudar")
        await shot("03_workspace_top_field")
        await shell.navigate(shell_module.SETTINGS)
        await shot("04_settings")
        await shell.open_diagnostics()
        await shot("05_settings_diagnostics")
        await shell.navigate(shell_module.QUEUE)
        await shot("06_queue")
        before = shell.services.settings.current
        after = await shell.services.save_settings(shell.services.settings.updated(theme="light"))
        await shell._on_settings_saved(before, after)
        await shell.navigate(shell_module.SETTINGS)
        await shot("06b_settings_light")
        reloaded = app_module.JsonSettingsRepository(app_module.config_dir()).load()
        log.write(f"persistido após salvar: theme={reloaded.theme}\n")
        await shell._on_settings_saved(after, await shell.services.save_settings(before))
        page.window.width = 760
        page.update()
        await shell.navigate(shell_module.HOME)
        await shot("07_home_narrow")
        log.write("SMOKE OK\n")
    except Exception:
        log.write("SMOKE FAIL\n" + traceback.format_exc())
    finally:
        log.close()
        await page.window.close()


if __name__ == "__main__":
    ft.run(main)
