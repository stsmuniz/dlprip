"""Cookies opcionais para conteúdo autenticado (RF-019, RF-020, §13).

Regras de proteção (§13.2, RNF-004):
- o conteúdo dos cookies nunca vai para settings.json, logs, mensagens ou diagnóstico;
- o arquivo cookies.txt do usuário é lido para a memória e entregue ao yt-dlp como objeto em
  memória — o yt-dlp regravaria o arquivo original ao encerrar se recebesse o caminho;
- linhas inválidas são descartadas aqui, sem eco: o yt-dlp imprimiria a linha no stderr;
- mensagens de erro do yt-dlp sobre cookies não são repassadas (podem conter trechos do arquivo).
"""

import http.cookiejar
import io
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from yt_dlp.cookies import CookieLoadError, load_cookies

from youtube_audio_downloader.domain.errors import AuthenticationError
from youtube_audio_downloader.domain.models import CookieConfig
from youtube_audio_downloader.infrastructure.logging_setup import YtDlpLogger

log = logging.getLogger("yad.cookies")

NETSCAPE_HEADER = "# Netscape HTTP Cookie File"
_HTTPONLY_PREFIX = "#HttpOnly_"
_EXPIRES_RE = re.compile(r"[0-9]+(?:\.[0-9]+)?")
MAX_COOKIE_FILE_BYTES = 5 * 1024 * 1024
AUTH_DOMAINS = ("youtube.com", "google.com")

NEEDS_LOGIN_MESSAGE = (
    "Este conteúdo exige login. Se você tem acesso legítimo a ele, configure cookies em "
    "Configurações → Autenticação (opcional). O app nunca pede sua senha."
)
COOKIES_REJECTED_MESSAGE = (
    "Os cookies configurados não deram acesso a este conteúdo. Eles podem ter expirado: "
    "atualize os cookies. O app nunca pede sua senha."
)
COOKIE_LOAD_DETAIL = "falha ao carregar cookies"


@dataclass(frozen=True, slots=True)
class CookieCheck:
    total: int
    relevant: int  # cookies de youtube.com/google.com
    skipped_lines: int = 0


def sanitize_cookie_text(text: str) -> tuple[str, int]:
    """Mantém só linhas válidas no formato Netscape; devolve (texto, linhas descartadas)."""
    stripped = text.lstrip("﻿")
    if stripped.lstrip()[:1] in ("[", "{"):
        raise AuthenticationError(
            "O arquivo está em formato JSON. Exporte os cookies no formato Netscape (cookies.txt)."
        )
    kept = [NETSCAPE_HEADER]
    skipped = 0
    for raw in stripped.splitlines():
        line = raw.rstrip("\r\n")
        body = line[len(_HTTPONLY_PREFIX):] if line.startswith(_HTTPONLY_PREFIX) else line
        if not line.strip() or (line.startswith("#") and not line.startswith(_HTTPONLY_PREFIX)):
            continue  # comentários/linhas vazias (o cabeçalho é recolocado acima)
        fields = body.split("\t")
        if len(fields) != 7 or (fields[4] and not _EXPIRES_RE.fullmatch(fields[4])):
            skipped += 1
            continue
        kept.append(line)
    if len(kept) == 1:
        raise AuthenticationError("Nenhum cookie válido foi encontrado no arquivo (formato Netscape).")
    return "\n".join(kept) + "\n", skipped


def _read_cookie_file(path: str) -> tuple[str, int]:
    p = Path(path)
    try:
        if p.stat().st_size > MAX_COOKIE_FILE_BYTES:
            raise AuthenticationError("O arquivo de cookies é grande demais para ser um cookies.txt.")
        text = p.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError as exc:
        raise AuthenticationError("Arquivo de cookies não encontrado. Selecione-o novamente.",
                                  detail="FileNotFoundError") from exc
    except OSError as exc:
        raise AuthenticationError("Sem permissão para ler o arquivo de cookies.",
                                  detail=type(exc).__name__) from exc
    return sanitize_cookie_text(text)


def cookie_options(cfg: CookieConfig) -> dict[str, Any]:
    """Opções do yt-dlp para a fonte configurada (novas a cada operação), com logger sensível."""
    opts: dict[str, Any] = {"logger": YtDlpLogger(sensitive=True)}
    if cfg.source == "browser":
        opts["cookiesfrombrowser"] = (cfg.browser, cfg.profile or None, None, None)
        return opts
    if cfg.source == "file":
        text, skipped = _read_cookie_file(cfg.file)
        if skipped:
            log.info("cookies.txt: %d linhas inválidas ignoradas", skipped)
        opts["cookiefile"] = io.StringIO(text)
        return opts
    raise ValueError(f"fonte de cookies desconhecida: {cfg.source}")


def translate_cookie_error(exc: BaseException, cfg: CookieConfig | None) -> AuthenticationError:
    """Mensagem amigável por categoria; nunca repassa o texto original (pode conter cookies)."""
    cause = exc.__context__ or exc.__cause__ or exc
    msg = str(cause).lower()
    kind = type(cause).__name__
    browser = (cfg.browser or "").capitalize() if cfg else ""
    if isinstance(cause, http.cookiejar.LoadError) or "netscape" in msg:
        text = "O arquivo de cookies não está no formato Netscape (cookies.txt)."
    elif isinstance(cause, FileNotFoundError) or "could not find" in msg or "not find" in msg:
        text = (f"Não encontrei os cookies do {browser}. Verifique se o navegador está instalado e "
                "se o perfil informado existe." if browser else "Arquivo de cookies não encontrado.")
    elif any(k in msg for k in ("decrypt", "dpapi", "keyring", "app-bound", "app bound")):
        text = (f"O {browser or 'navegador'} protege os cookies com uma criptografia que não pôde ser "
                "lida. No Windows, Chrome e Edge costumam bloquear essa leitura; prefira o Firefox ou "
                "um arquivo cookies.txt.")
    elif any(k in msg for k in ("lock", "copy", "permission", "in use", "used by another")):
        text = (f"O banco de cookies do {browser or 'navegador'} está em uso. Feche o navegador e "
                "tente novamente.")
    else:
        text = "Não foi possível ler os cookies configurados."
    return AuthenticationError(text, detail=f"{COOKIE_LOAD_DETAIL} ({kind})")


class _QuietLogger:
    """Logger para leitura de cookies: descarta mensagens (podem citar conteúdo do arquivo)."""

    def debug(self, msg):
        pass

    info = warning = error = debug


def check_cookies(cfg: CookieConfig) -> CookieCheck:
    """Carrega os cookies localmente, sem acesso à rede, e conta quantos foram lidos."""
    skipped = 0
    try:
        if cfg.source == "file":
            text, skipped = _read_cookie_file(cfg.file)
            jar = load_cookies(io.StringIO(text), None, _QuietYdl())
        else:
            jar = load_cookies(None, (cfg.browser, cfg.profile or None, None, None), _QuietYdl())
    except CookieLoadError as exc:
        raise translate_cookie_error(exc, cfg) from None
    cookies = list(jar)
    relevant = sum(1 for c in cookies if any(c.domain.lstrip(".").endswith(d) for d in AUTH_DOMAINS))
    return CookieCheck(total=len(cookies), relevant=relevant, skipped_lines=skipped)


class _QuietYdl:
    """Mínimo exigido por yt_dlp.cookies.YDLLogger, sem emitir nada."""

    params = {"logger": _QuietLogger(), "quiet": True, "no_warnings": True}

    def write_debug(self, *a, **k):
        pass

    def report_warning(self, *a, **k):
        pass

    def report_error(self, *a, **k):
        pass

    def to_screen(self, *a, **k):
        pass

    def to_stdout(self, *a, **k):
        pass

    def to_stderr(self, *a, **k):
        pass
