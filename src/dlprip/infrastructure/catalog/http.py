"""HTTP para páginas e APIs públicas dos catálogos, pela pilha de rede do yt-dlp
(proxy, certificados e User-Agent de navegador iguais aos das demais consultas)."""

import logging
from collections.abc import Callable
from dataclasses import dataclass

import yt_dlp
from yt_dlp.networking import Request
from yt_dlp.networking.exceptions import HTTPError, RequestError

from dlprip.domain.errors import ContentUnavailableError, NetworkError
from dlprip.infrastructure.logging_setup import YtDlpLogger

log = logging.getLogger("dlprip.catalog")

NOT_FOUND_MESSAGE = (
    "A lista não foi encontrada. Confira o link; listas privadas não podem ser lidas."
)


@dataclass(frozen=True, slots=True)
class Fetched:
    text: str
    url: str  # URL final, depois de redirecionamentos (links curtos)


Fetcher = Callable[[str], Fetched]


def http_fetch(url: str) -> Fetched:
    opts = {"quiet": True, "no_warnings": True, "logger": YtDlpLogger(), "socket_timeout": 20}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            response = ydl.urlopen(Request(url, headers={"Accept-Language": "en-US,en;q=0.8"}))
            try:
                return Fetched(response.read().decode("utf-8", "replace"), response.url or url)
            finally:
                response.close()
    except HTTPError as exc:
        log.warning("catálogo respondeu HTTP %s", exc.status)
        if exc.status in (400, 404, 410):
            raise ContentUnavailableError(NOT_FOUND_MESSAGE, f"HTTP {exc.status}") from None
        raise NetworkError(detail=f"HTTP {exc.status}") from None
    except RequestError as exc:
        raise NetworkError(detail=type(exc).__name__) from None
