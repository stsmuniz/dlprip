"""Constantes da aplicação."""

import os
import sys
from pathlib import Path

from platformdirs import user_cache_path, user_config_path, user_log_path, user_music_dir

APP_NAME = "DLPRIP"
APP_DIR_NAME = "DLPRIP"
# Pasta de dados usada antes da adoção do nome DLPRIP; lida só para migrar as configurações.
LEGACY_APP_DIR_NAME = "YouTubeAudioDownloader"
# Versionamento semântico (https://semver.org): MAJOR.MINOR.PATCH[-pré-release].
APP_VERSION = "1.0.0-rc.2"  # manter igual ao pyproject.toml (há teste)
APP_LICENSE = "MIT"  # texto completo em LICENSE; manter igual ao pyproject.toml (há teste)
APP_COPYRIGHT = "© 2026 Salustiano Muniz"

MIN_FREE_BYTES = 50 * 1024 * 1024

# Logo e ícones (gerados por scripts/gerar_logos.py a partir de branding/).
ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
ICON_FILE = "icon.ico"
ASSET_FILES = ("logo_dark.png", "logo_light.png", "icon.png", ICON_FILE)


TOOLS_DIR_NAME = "tools"


def bundled_tools_dir() -> Path | None:
    """Pasta com FFmpeg, ffprobe e Deno distribuídos com o app (None se não existir).

    No executável fica ao lado do DLPRIP.exe; no desenvolvimento, em vendor/tools
    (scripts/baixar_ferramentas.py). DLPRIP_TOOLS_DIR sobrescreve as duas.
    """
    override = os.environ.get("DLPRIP_TOOLS_DIR")
    if override:
        candidate = Path(override)
    elif getattr(sys, "frozen", False):
        candidate = Path(sys.executable).resolve().parent / TOOLS_DIR_NAME
    else:
        candidate = Path(__file__).resolve().parents[3] / "vendor" / TOOLS_DIR_NAME
    return candidate if candidate.is_dir() else None


def system_music_dir() -> str | None:
    """Pasta Música do sistema (pré-preenche o destino quando não há pasta padrão salva)."""
    try:
        path = Path(user_music_dir())
    except Exception:  # noqa: BLE001 - pasta especial indisponível no SO
        return None
    return str(path) if path.is_dir() else None


def config_dir() -> Path:
    """Permite sobrescrever via DLPRIP_CONFIG_DIR (útil em testes e diagnóstico)."""
    override = os.environ.get("DLPRIP_CONFIG_DIR")
    return Path(override) if override else user_config_path(APP_DIR_NAME, appauthor=False)


def legacy_config_dir() -> Path | None:
    """Pasta de configurações do nome anterior (None quando DLPRIP_CONFIG_DIR está definido)."""
    if os.environ.get("DLPRIP_CONFIG_DIR"):
        return None
    return user_config_path(LEGACY_APP_DIR_NAME, appauthor=False)


def temp_dir() -> Path:
    """Diretório controlado para arquivos intermediários de download (§16)."""
    override = os.environ.get("DLPRIP_CONFIG_DIR")
    base = Path(override) / "cache" if override else user_cache_path(APP_DIR_NAME, appauthor=False)
    return base / "jobs"


def log_dir() -> Path:
    override = os.environ.get("DLPRIP_CONFIG_DIR")
    return Path(override) / "logs" if override else user_log_path(APP_DIR_NAME, appauthor=False)
