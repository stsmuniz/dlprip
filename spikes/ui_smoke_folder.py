"""Smoke visual: escolher a pasta no detalhe do vídeo libera o "Baixar áudio" na tela.

Regressão do bug em que o botão ficava habilitado no estado, mas desabilitado na tela. Usa um
vídeo falso (sem rede), o clique real em "Escolher pasta" (mesmo caminho de evento do Flet) e
troca só o seletor de pastas do sistema por um retorno fixo. Compare 1_antes.png e
2_depois_escolher.png.

Uso:
    set DLPRIP_CONFIG_DIR=<pasta temporária>   (com settings.json opcional)
    uv run python spikes/ui_smoke_folder.py <pasta_screenshots> [pasta_escolhida]
"""
import asyncio, sys, traceback
from pathlib import Path
import flet as ft
from platformdirs import user_music_dir
from dlprip import app as app_module
from dlprip.domain.models import Video
from dlprip.ui import shell as shell_module

OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
CHOSEN = sys.argv[2] if len(sys.argv) > 2 else user_music_dir()
VIDEO = Video(id="aqz-KE-bpKQ", title="Big Buck Bunny (vídeo falso para teste)",
              webpage_url="https://www.youtube.com/watch?v=aqz-KE-bpKQ", channel="Blender",
              duration_seconds=596, extractor="Youtube")

async def main(page: ft.Page):
    page.enable_screenshots = True
    holder = {}
    orig = shell_module.AppShell.__init__
    def cap(self, *a, **k):
        orig(self, *a, **k); holder["s"] = self
    shell_module.AppShell.__init__ = cap
    log = open(OUT / "repro.log", "w", encoding="utf-8")
    try:
        await app_module.main(page)
        s = holder["s"]
        async def fake_inspect(url):
            return VIDEO
        s.services.inspect_video = fake_inspect
        async def fake_pick(dialog_title=None, initial_directory=None):
            log.write(f"seletor aberto com initial_directory={initial_directory!r}\n")
            return CHOSEN
        s.file_picker.get_directory_path = fake_pick
        await s.submit(VIDEO.webpage_url)
        view = s._workspace
        for _ in range(100):
            if getattr(view, "_video", None) is not None:
                break
            await asyncio.sleep(0.1)
        await asyncio.sleep(0.8)
        log.write(f"antes: pasta={view._folder.value!r} botão.disabled={view._download_btn.disabled}\n")
        (OUT / "1_antes.png").write_bytes(await page.take_screenshot(pixel_ratio=1))
        # clique real (mesmo caminho de evento do Flet, com o auto-update no fim)
        await view._folder._pick_btn._trigger_event("click", None)
        await asyncio.sleep(0.8)
        log.write(f"depois: pasta={view._folder.value!r} botão.disabled={view._download_btn.disabled}\n")
        (OUT / "2_depois_escolher.png").write_bytes(await page.take_screenshot(pixel_ratio=1))
        log.write("REPRO OK\n")
    except Exception:
        log.write("REPRO FAIL\n" + traceback.format_exc())
    finally:
        log.close()
        await page.window.close()

ft.run(main, assets_dir=str(app_module.ASSETS_DIR))
