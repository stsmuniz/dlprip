"""Constantes da aplicação."""

import os
from pathlib import Path

from platformdirs import user_cache_path, user_config_path, user_log_path

APP_NAME = "YouTube Audio Downloader"
APP_DIR_NAME = "YouTubeAudioDownloader"
APP_VERSION = "1.0.0rc1"  # manter igual ao pyproject.toml (há teste)

MIN_FREE_BYTES = 50 * 1024 * 1024


def config_dir() -> Path:
    """Permite sobrescrever via YAD_CONFIG_DIR (útil em testes e diagnóstico)."""
    override = os.environ.get("YAD_CONFIG_DIR")
    return Path(override) if override else user_config_path(APP_DIR_NAME, appauthor=False)


def temp_dir() -> Path:
    """Diretório controlado para arquivos intermediários de download (§16)."""
    override = os.environ.get("YAD_CONFIG_DIR")
    base = Path(override) / "cache" if override else user_cache_path(APP_DIR_NAME, appauthor=False)
    return base / "jobs"


def log_dir() -> Path:
    override = os.environ.get("YAD_CONFIG_DIR")
    return Path(override) / "logs" if override else user_log_path(APP_DIR_NAME, appauthor=False)
