"""Persistência de preferências em settings.json (RF-021, §14)."""

import json
import logging
import os
import shutil
import tempfile
from pathlib import Path

from dlprip.domain.models import AppSettings

log = logging.getLogger("dlprip.settings")


def migrate_legacy_settings(legacy_dir: Path | None, new_dir: Path) -> bool:
    """Copia settings.json da pasta do nome anterior se a nova ainda não tiver configurações."""
    if legacy_dir is None:
        return False
    old, new = legacy_dir / "settings.json", new_dir / "settings.json"
    if new.exists() or not old.is_file():
        return False
    try:
        new_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(old, new)
    except OSError as exc:
        log.warning("não foi possível migrar as configurações anteriores: %s", type(exc).__name__)
        return False
    log.info("configurações migradas da pasta anterior do app")
    return True


class JsonSettingsRepository:
    def __init__(self, directory: Path):
        self.path = directory / "settings.json"

    def load(self) -> AppSettings:
        if not self.path.exists():
            return AppSettings()
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("conteúdo não é um objeto JSON")
        except (OSError, ValueError) as exc:
            backup = self.path.with_suffix(".json.corrupt")
            log.warning("settings.json inválido (%s); usando padrões e salvando cópia em %s",
                        exc, backup.name)
            try:
                os.replace(self.path, backup)
            except OSError:
                pass
            return AppSettings()
        return AppSettings.from_dict(data)

    def save(self, settings: AppSettings) -> None:
        """Escrita atômica: arquivo temporário + replace."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".settings-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(settings.to_dict(), fh, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
