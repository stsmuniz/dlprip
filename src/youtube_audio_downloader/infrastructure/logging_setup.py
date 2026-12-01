"""Logs locais sanitizados (RNF-004, RNF-009)."""

import logging
import re
from pathlib import Path

_URL_RE = re.compile(r"(https?://[^\s?#'\"]+)(\?[^\s'\"]*)?")
_SECRET_RE = re.compile(
    r"(?i)\b(cookie|set-cookie|authorization|x-goog-[\w-]+|sapisid|__secure-[\w-]+)"
    r"(\s*[:=]\s*)([^\s;,'\"]+)"
)


_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def redact(text: str) -> str:
    """Remove query strings de URLs (assinaturas/tokens) e valores de cabeçalhos sensíveis."""
    text = _ANSI_RE.sub("", text)
    text = _URL_RE.sub(lambda m: m.group(1) + ("?<redacted>" if m.group(2) else ""), text)
    return _SECRET_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}<redacted>", text)


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage())
        record.args = None
        return True


def configure_logging(log_dir: Path | None = None, level: int = logging.INFO) -> None:
    root = logging.getLogger("yad")
    if root.handlers:
        return
    root.setLevel(level)
    fmt = logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if log_dir is not None:
        log_dir.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_dir / "app.log", encoding="utf-8"))
    for h in handlers:
        h.setFormatter(fmt)
        h.addFilter(RedactingFilter())
        root.addHandler(h)


class YtDlpLogger:
    """Adapta o logger do yt-dlp ao logging do app, sempre sanitizado."""

    def __init__(self, name: str = "yad.yt-dlp", sensitive: bool = False):
        """`sensitive=True` em operações com cookies: avisos/erros do yt-dlp podem citar trechos
        do arquivo de cookies, então o texto é omitido (§13.2). O erro em si chega como exceção."""
        self._log = logging.getLogger(name)
        self._log.addFilter(RedactingFilter())
        self._sensitive = sensitive

    def debug(self, msg: str) -> None:
        # yt-dlp envia mensagens info como debug com prefixo "[...]"
        self._log.debug(msg if not self._sensitive else "(debug omitido: operação com cookies)")

    def info(self, msg: str) -> None:
        self._log.info(msg)

    def _guard(self, msg: str) -> str:
        return "(texto omitido: operação com cookies)" if self._sensitive else msg

    def warning(self, msg: str) -> None:
        self._log.warning(self._guard(msg))

    def error(self, msg: str) -> None:
        self._log.error(self._guard(msg))
