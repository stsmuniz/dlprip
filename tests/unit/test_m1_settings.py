import json

import pytest

from dlprip.application.services import SettingsService
from dlprip.domain.errors import FileSystemError
from dlprip.domain.models import AppSettings
from dlprip.infrastructure import filesystem
from dlprip.infrastructure.filesystem import validate_output_dir
from dlprip.infrastructure.settings_repository import JsonSettingsRepository


# --- AppSettings ------------------------------------------------------------------

def test_defaults_match_spec():
    assert AppSettings().to_dict() == {
        "theme": "dark", "default_output_dir": None, "last_output_dir": None,
        "audio_profile": "mp3_320",
        "initial_search_limit": 12, "download_concurrency": 1, "preview_fallback": "browser",
        "cookie_source": "none", "cookie_browser": None, "cookie_profile": None,
        "cookie_file": None, "cookie_consent": False,
    }


def test_from_dict_rejects_invalid_values_and_unknown_keys():
    s = AppSettings.from_dict({
        "theme": "neon", "audio_profile": "flac", "initial_search_limit": 999,
        "download_concurrency": 8, "default_output_dir": "   ", "cookies": "SECRET",
    })
    assert s == AppSettings()
    assert "cookies" not in s.to_dict()


# --- repositório ---------------------------------------------------------------------

def test_missing_file_returns_defaults(tmp_path):
    assert JsonSettingsRepository(tmp_path).load() == AppSettings()


def test_roundtrip_persists_between_instances(tmp_path):
    """Critério da Fase 1: reiniciar mantendo preferências."""
    saved = AppSettings(theme="light", default_output_dir=str(tmp_path),
                        audio_profile="mp3_vbr", initial_search_limit=24)
    JsonSettingsRepository(tmp_path).save(saved)
    assert JsonSettingsRepository(tmp_path).load() == saved


def test_corrupt_file_falls_back_and_keeps_backup(tmp_path):
    (tmp_path / "settings.json").write_text("{ not json", encoding="utf-8")
    assert JsonSettingsRepository(tmp_path).load() == AppSettings()
    assert (tmp_path / "settings.json.corrupt").exists()


def test_save_is_atomic_and_leaves_no_temp_files(tmp_path):
    repo = JsonSettingsRepository(tmp_path / "nested")
    repo.save(AppSettings())
    files = sorted(p.name for p in (tmp_path / "nested").iterdir())
    assert files == ["settings.json"]
    assert json.loads((tmp_path / "nested" / "settings.json").read_text("utf-8"))["theme"] == "dark"


def test_settings_service_saves_normalized(tmp_path):
    svc = SettingsService(JsonSettingsRepository(tmp_path))
    result = svc.save(svc.updated(theme="light", initial_search_limit=7))
    assert result.theme == "light" and result.initial_search_limit == 12
    assert SettingsService(JsonSettingsRepository(tmp_path)).current == result


# --- pasta de destino -----------------------------------------------------------------

def test_valid_folder(tmp_path):
    check = validate_output_dir(tmp_path)
    assert check.path == tmp_path.resolve() and check.exists


def test_missing_folder_with_writable_parent_is_accepted_but_not_created(tmp_path):
    target = tmp_path / "a" / "b"
    check = validate_output_dir(target)
    assert not check.exists and not target.exists()


@pytest.mark.parametrize("raw", ["", "   ", "relativo/pasta"])
def test_empty_or_relative_rejected(raw):
    with pytest.raises(FileSystemError):
        validate_output_dir(raw)


def test_file_instead_of_folder_rejected(tmp_path):
    f = tmp_path / "x.txt"
    f.write_text("x")
    with pytest.raises(FileSystemError, match="não é uma pasta"):
        validate_output_dir(f)


def test_unwritable_folder_rejected(tmp_path, monkeypatch):  # T-07
    def deny(*a, **k):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(filesystem.tempfile, "NamedTemporaryFile", deny)
    with pytest.raises(FileSystemError, match="permissão de escrita"):
        validate_output_dir(tmp_path)


def test_low_disk_space_rejected(tmp_path):
    with pytest.raises(FileSystemError, match="Espaço livre insuficiente"):
        validate_output_dir(tmp_path, min_free_bytes=10**18)


def test_write_probe_leaves_no_files(tmp_path):
    validate_output_dir(tmp_path)
    assert list(tmp_path.iterdir()) == []



# --- tema ------------------------------------------------------------------------------

def test_system_theme_is_persisted(tmp_path):
    repo = JsonSettingsRepository(tmp_path)
    repo.save(AppSettings(theme="system"))
    assert repo.load().theme == "system"


def test_palette_resolution():
    import flet as ft

    from dlprip.ui.theme import DARK, LIGHT, palette_for

    assert palette_for("dark", ft.Brightness.LIGHT) is DARK
    assert palette_for("light", ft.Brightness.DARK) is LIGHT
    assert palette_for("system", ft.Brightness.LIGHT) is LIGHT
    assert palette_for("system", ft.Brightness.DARK) is DARK
    assert palette_for("system", None) is DARK  # brilho desconhecido → padrão escuro (§8.1)


# --- migração do nome anterior --------------------------------------------------------------

def test_legacy_settings_are_migrated_once(tmp_path):
    from dlprip.infrastructure.settings_repository import migrate_legacy_settings

    old, new = tmp_path / "antigo", tmp_path / "novo"
    JsonSettingsRepository(old).save(AppSettings(theme="light", initial_search_limit=24))
    assert migrate_legacy_settings(old, new) is True
    assert JsonSettingsRepository(new).load().theme == "light"
    JsonSettingsRepository(new).save(AppSettings(theme="dark"))
    assert migrate_legacy_settings(old, new) is False  # nunca sobrescreve a pasta nova
    assert JsonSettingsRepository(new).load().theme == "dark"


def test_migration_without_legacy_folder(tmp_path):
    from dlprip.infrastructure.settings_repository import migrate_legacy_settings

    assert migrate_legacy_settings(tmp_path / "nao-existe", tmp_path / "novo") is False
    assert migrate_legacy_settings(None, tmp_path / "novo") is False
