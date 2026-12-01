"""Botão voltar, cores dos temas e pasta de destino (pré-preenchimento e botão de download)."""

from types import SimpleNamespace

import flet as ft
import pytest

from dlprip.application.services import AppServices, SettingsService
from dlprip.config import defaults
from dlprip.domain.models import AppSettings
from dlprip.infrastructure.settings_repository import JsonSettingsRepository
from dlprip.ui.shell import HOME, QUEUE, SETTINGS, WORKSPACE, AppShell
from dlprip.ui.theme import BRAND_RED, DARK, LIGHT
from dlprip.ui.views.video_detail import VideoDetailView


# --- botão voltar --------------------------------------------------------------------

def shell_state(route, previous=HOME, workspace=None):
    return SimpleNamespace(route=route, _previous_route=previous, _workspace=workspace)


def back_target(state):
    return AppShell._back_target(state)


def test_no_back_on_home():
    assert back_target(shell_state(HOME)) is None


def test_detail_opened_from_search_goes_back_to_results():
    detail = SimpleNamespace(on_back=lambda: None)
    assert back_target(shell_state(WORKSPACE, workspace=detail)) == "results"


def test_other_workspaces_go_home():
    assert back_target(shell_state(WORKSPACE, workspace=SimpleNamespace(on_back=None))) == HOME


@pytest.mark.parametrize("route", [QUEUE, SETTINGS])
def test_queue_and_settings_return_to_previous_screen(route):
    ws = SimpleNamespace(on_back=None)
    assert back_target(shell_state(route, previous=WORKSPACE, workspace=ws)) == WORKSPACE
    assert back_target(shell_state(route, previous=HOME)) == HOME
    # vindo da outra tela de apoio, ou de um workspace já descartado, volta ao início
    assert back_target(shell_state(route, previous=QUEUE if route == SETTINGS else SETTINGS)) == HOME
    assert back_target(shell_state(route, previous=WORKSPACE, workspace=None)) == HOME


def test_back_label_describes_destination():
    detail = SimpleNamespace(on_back=lambda: None)
    state = shell_state(WORKSPACE, workspace=detail)
    state._back_target = lambda: AppShell._back_target(state)
    assert AppShell.back_label(state) == "Voltar aos resultados"
    state = shell_state(SETTINGS, previous=HOME)
    state._back_target = lambda: AppShell._back_target(state)
    assert AppShell.back_label(state) == "Voltar ao início"


# --- cores ---------------------------------------------------------------------------

def _is_neutral_gray(color: str) -> bool:
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return max(r, g, b) - min(r, g, b) <= 2


def test_accent_is_brand_red_in_both_themes():
    assert BRAND_RED == "#FC0000"
    assert DARK.accent == LIGHT.accent == BRAND_RED


@pytest.mark.parametrize("palette", [DARK, LIGHT])
def test_backgrounds_are_neutral_grays(palette):
    for color in (palette.background, palette.surface, palette.surface_high, palette.outline,
                  palette.text, palette.muted):
        assert _is_neutral_gray(color), color
    assert DARK.background == "#121212" and DARK.surface_high == "#292929"


@pytest.mark.parametrize("palette", [DARK, LIGHT])
def test_error_is_distinguishable_from_accent(palette):
    assert palette.error.upper() != palette.accent.upper()


# --- pasta de destino ---------------------------------------------------------------

def services(tmp_path, default_dir=None, fallback=None):
    repo = JsonSettingsRepository(tmp_path / "cfg")
    repo.save(AppSettings(default_output_dir=default_dir))
    return AppServices(SettingsService(repo), diagnostics=None, gateway_factory=None,
                       downloader_factory=lambda *_: None, fallback_output_dir=lambda: fallback)


def test_music_folder_prefills_when_no_default(tmp_path):
    assert services(tmp_path, fallback="C:/Users/x/Music").default_output_dir() == "C:/Users/x/Music"


def test_configured_default_wins_over_music_folder(tmp_path):
    default = tmp_path / "Audio"
    default.mkdir()
    s = services(tmp_path, default_dir=str(default), fallback="C:/Users/x/Music")
    assert s.default_output_dir() == str(default)


def test_system_music_dir_only_when_it_exists(tmp_path, monkeypatch):
    monkeypatch.setattr(defaults, "user_music_dir", lambda: str(tmp_path))
    assert defaults.system_music_dir() == str(tmp_path)
    monkeypatch.setattr(defaults, "user_music_dir", lambda: str(tmp_path / "nao-existe"))
    assert defaults.system_music_dir() is None


def test_choosing_folder_redraws_download_button():
    """Regressão: o FolderField só redesenhava a própria linha, e o “Baixar áudio” continuava
    desabilitado na tela após escolher a pasta, até outra interação redesenhar a view."""
    view = VideoDetailView.__new__(VideoDetailView)
    tasks = []

    async def remember(path):
        pass

    view._ctx = SimpleNamespace(
        services=SimpleNamespace(queue=SimpleNamespace(latest_for=lambda k: None),
                                 remember_output_dir=remember),
        page=SimpleNamespace(run_task=lambda fn, *args: tasks.append((fn, args))),
    )
    view._video = None
    view._folder_ok = False
    view._download_btn = ft.FilledButton("Baixar áudio", disabled=True)
    redraws = []
    view._safe_update = lambda: redraws.append(view._download_btn.disabled)
    view._on_folder_change("C:/Users/x/Music")
    assert redraws == [False]  # a view foi redesenhada já com o botão habilitado
    assert tasks == [(remember, ("C:/Users/x/Music",))]  # e a pasta será lembrada


# --- última pasta escolhida ------------------------------------------------------------

def services_with(tmp_path, fallback=None, **settings):
    repo = JsonSettingsRepository(tmp_path / "cfg")
    repo.save(AppSettings(**settings))
    return AppServices(SettingsService(repo), diagnostics=None, gateway_factory=None,
                       downloader_factory=lambda *_: None, fallback_output_dir=lambda: fallback)


def test_last_chosen_folder_wins(tmp_path):
    last, default = tmp_path / "ultima", tmp_path / "padrao"
    last.mkdir(), default.mkdir()
    s = services_with(tmp_path, fallback="M", last_output_dir=str(last), default_output_dir=str(default))
    assert s.default_output_dir() == str(last)


def test_missing_last_folder_falls_back_to_default_then_music(tmp_path):
    default = tmp_path / "padrao"
    default.mkdir()
    gone = str(tmp_path / "apagada")
    s = services_with(tmp_path, fallback="M", last_output_dir=gone, default_output_dir=str(default))
    assert s.default_output_dir() == str(default)
    s = services_with(tmp_path, fallback="M", last_output_dir=gone)
    assert s.default_output_dir() == "M"
    # sem Música: mostra a configurada mesmo inexistente, para a view explicar o erro
    s = services_with(tmp_path, fallback=None, default_output_dir=gone)
    assert s.default_output_dir() == gone


def test_remembered_folder_survives_restart(tmp_path):
    import asyncio

    chosen = tmp_path / "escolhida"
    chosen.mkdir()
    s = services_with(tmp_path, fallback="M")
    asyncio.run(s.remember_output_dir(str(chosen)))
    restarted = SettingsService(JsonSettingsRepository(tmp_path / "cfg"))  # nova sessão do app
    assert restarted.current.last_output_dir == str(chosen)
    again = AppServices(restarted, diagnostics=None, gateway_factory=None,
                        downloader_factory=lambda *_: None, fallback_output_dir=lambda: "M")
    assert again.default_output_dir() == str(chosen)


def test_remember_ignores_empty_and_unchanged(tmp_path):
    import asyncio

    s = services_with(tmp_path, last_output_dir="X")
    saves = []
    s.save_settings = lambda settings: saves.append(settings)  # não deve ser chamado
    asyncio.run(s.remember_output_dir(None))
    asyncio.run(s.remember_output_dir("X"))
    assert saves == []


def test_changing_default_in_settings_resets_last_folder(tmp_path):
    import asyncio
    import dataclasses

    from dlprip.ui.views.settings_view import SettingsView

    s = services_with(tmp_path, last_output_dir="C:/ultima", default_output_dir="C:/antiga")
    view = SettingsView.__new__(SettingsView)
    view._ctx = SimpleNamespace(services=s, toast=lambda *a, **k: None)
    view._saved = s.settings.current
    view._draft = dataclasses.replace(view._saved, default_output_dir="D:/nova")
    view._cookies = SimpleNamespace(reset=lambda *a: None)
    view._set = lambda **k: None

    async def on_saved(prev, cur):
        pass

    view._on_saved = on_saved
    asyncio.run(view._persist())
    assert s.settings.current.default_output_dir == "D:/nova"
    assert s.settings.current.last_output_dir is None  # a nova padrão vale no próximo download
