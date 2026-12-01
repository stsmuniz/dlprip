"""Smoke visual do M5 (cookies). Usa só um cookies.txt FALSO e um perfil inexistente:
não lê cookies reais de navegadores.

Uso:
    set YAD_CONFIG_DIR=<pasta temporária>
    uv run python spikes/ui_smoke_cookies.py <pasta_screenshots>
"""

import asyncio
import dataclasses
import os
import sys
import traceback
from pathlib import Path

import flet as ft

from youtube_audio_downloader import app as app_module
from youtube_audio_downloader.ui import shell as shell_module

OUT = Path(sys.argv[1])
FAKE_SECRET = "VALOR-FALSO-DE-TESTE-987"


async def main(page: ft.Page):
    OUT.mkdir(parents=True, exist_ok=True)
    fake = OUT / "cookies_falsos.txt"
    fake.write_text(
        "# Netscape HTTP Cookie File\n"
        f".youtube.com\tTRUE\t/\tTRUE\t1999999999\tSID\t{FAKE_SECRET}\n"
        f".google.com\tTRUE\t/\tTRUE\t1999999999\tHSID\t{FAKE_SECRET}\n"
        "linha invalida qualquer\n", encoding="utf-8")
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

    try:
        await app_module.main(page)
        shell = holder["shell"]
        await shell.navigate(shell_module.SETTINGS)
        view = shell.settings_view
        section = view._cookies

        async def show_auth():
            await view._scroll_column.scroll_to(offset=900, duration=0)

        await show_auth()
        await shot("01_auth_none")

        section._source_changed("browser")
        view._set(cookie_profile="perfil-inexistente-yad")
        await show_auth()
        await shot("02_auth_browser")
        await view._test_cookies()  # sem consentimento: abre o diálogo
        await shot("03_consent_dialog", wait=1.0)
        page.pop_dialog()
        view._set(cookie_consent=True)  # equivale a aceitar o diálogo
        await view._run_cookie_test(section_cfg(view))
        await show_auth()
        await shot("04_browser_test_error")
        log.write(f"teste navegador: {section.result.value}\n")

        section._source_changed("file")
        section.file.value = str(fake)
        view._set(cookie_file=str(fake))
        await view._save(None)  # sem consentimento: diálogo antes de salvar
        await shot("05_consent_before_save", wait=1.0)
        page.pop_dialog()
        view._draft = dataclasses.replace(view._draft, cookie_consent=True)
        await view._persist()
        view = shell.settings_view
        section = view._cookies
        await view._run_cookie_test(section_cfg(view))
        await show_auth()
        await shot("06_file_saved_and_tested")
        log.write(f"teste arquivo: {section.result.value}\nstatus: {section.status.value}\n")

        cfg_dir = Path(os.environ["YAD_CONFIG_DIR"])
        settings_raw = (cfg_dir / "settings.json").read_text("utf-8")
        log.write(f"segredo no settings.json: {FAKE_SECRET in settings_raw}\n")

        await view._clear_cookies()
        await show_auth()
        await shot("07_cleared")
        log.write(f"após limpar: {shell.services.settings.current.cookie_source}\n")

        logs = "".join(p.read_text("utf-8", errors="replace") for p in (cfg_dir / "logs").glob("*.log"))
        log.write(f"segredo nos logs: {FAKE_SECRET in logs}\n")
        log.write("SMOKE OK\n")
    except Exception:
        log.write("SMOKE FAIL\n" + traceback.format_exc())
    finally:
        log.close()
        await page.window.close()


def section_cfg(view):
    from youtube_audio_downloader.ui.components.cookie_section import draft_cookie_config
    return draft_cookie_config(view._draft)


if __name__ == "__main__":
    ft.run(main)
