"""Validação da pasta de destino (§16, RF-010)."""

import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from youtube_audio_downloader.config.defaults import MIN_FREE_BYTES
from youtube_audio_downloader.domain.errors import FileSystemError


@dataclass(frozen=True, slots=True)
class FolderCheck:
    path: Path
    exists: bool
    free_bytes: int | None


def _nearest_existing(path: Path) -> Path | None:
    for candidate in (path, *path.parents):
        if candidate.exists():
            return candidate
    return None


def validate_output_dir(raw: str | Path, min_free_bytes: int = MIN_FREE_BYTES) -> FolderCheck:
    """Confere se a pasta existe (ou pode ser criada), é gravável e tem espaço. Não cria nada."""
    if not str(raw).strip():
        raise FileSystemError("Nenhuma pasta selecionada.")
    path = Path(raw).expanduser()
    if not path.is_absolute():
        raise FileSystemError("Escolha uma pasta com caminho absoluto.")
    if path.exists() and not path.is_dir():
        raise FileSystemError("O caminho escolhido não é uma pasta.")

    base = path if path.exists() else _nearest_existing(path)
    if base is None or not base.is_dir():
        raise FileSystemError("A pasta não existe e não pode ser criada.")
    try:
        with tempfile.NamedTemporaryFile(dir=base, prefix=".yad-write-test-"):
            pass
    except OSError as exc:
        raise FileSystemError(
            "Sem permissão de escrita nesta pasta. Escolha outra.", detail=repr(exc)
        ) from exc

    try:
        free = shutil.disk_usage(base).free
    except OSError:
        free = None
    if free is not None and free < min_free_bytes:
        raise FileSystemError(
            f"Espaço livre insuficiente ({free // (1024 * 1024)} MB). Escolha outra pasta."
        )
    return FolderCheck(path=path.resolve(), exists=path.exists(), free_bytes=free)


def cleanup_stale_temp(root: Path, older_than_hours: float = 12.0) -> int:
    """Remove pastas de jobs antigas deixadas por um encerramento abrupto (§16)."""
    if not root.is_dir():
        return 0
    limit = time.time() - older_than_hours * 3600
    removed = 0
    for child in root.iterdir():
        try:
            if child.is_dir() and child.stat().st_mtime < limit:
                shutil.rmtree(child, ignore_errors=True)
                removed += 1
        except OSError:
            continue
    return removed


def open_in_file_manager(path: Path) -> None:
    """Abre a pasta no gerenciador de arquivos; se for um arquivo, seleciona-o."""
    path = Path(path)
    if sys.platform == "win32":
        if path.is_file():
            subprocess.Popen(["explorer", "/select,", str(path)])
        else:
            os.startfile(path)  # noqa: S606 - caminho local escolhido pelo usuário
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(path)] if path.is_file() else ["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path.parent if path.is_file() else path)])
