"""Logs locais sanitizados (RNF-004, RNF-009)."""

import logging
import logging.handlers
import os
import re
import sys
import traceback
from pathlib import Path

LOG_MAX_BYTES = 1_000_000
LOG_BACKUPS = 3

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
    """Sanitiza a mensagem *e* o traceback (exceções podem carregar URLs assinadas)."""

    def filter(self, record: logging.LogRecord) -> bool:
        text = record.getMessage()
        if record.exc_info:
            text += "\n" + "".join(traceback.format_exception(*record.exc_info)).rstrip()
            record.exc_info = None
            record.exc_text = None
        record.msg = redact(text)
        record.args = None
        return True


def ensure_std_streams() -> None:
    """Executável sem console: stdout/stderr são None e quebrariam logging e yt-dlp."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115


def configure_logging(log_dir: Path | None = None, level: int = logging.INFO) -> None:
    root = logging.getLogger("dlprip")
    if root.handlers:
        return
    root.setLevel(level)
    fmt = logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    handlers: list[logging.Handler] = []
    if sys.stderr is not None and not getattr(sys, "frozen", False):
        handlers.append(logging.StreamHandler())
    if log_dir is not None:
        log_dir.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.handlers.RotatingFileHandler(
            log_dir / "app.log", maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUPS, encoding="utf-8"))
    for h in handlers:
        h.setFormatter(fmt)
        h.addFilter(RedactingFilter())
        root.addHandler(h)


class YtDlpLogger:
    """Adapta o logger do yt-dlp ao logging do app, sempre sanitizado."""

    def __init__(self, name: str = "dlprip.yt-dlp", sensitive: bool = False):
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
