"""Leitura da lista de faixas de serviços com DRM. Nunca baixa áudio desses serviços."""

import logging
from dataclasses import replace
from urllib.parse import urlparse

from dlprip.domain.catalog import CATALOG_LIMIT, CatalogCollection
from dlprip.domain.errors import InvalidInputError
from dlprip.infrastructure.catalog import apple_music, deezer, spotify, tidal
from dlprip.infrastructure.catalog.http import Fetcher, http_fetch

log = logging.getLogger("dlprip.catalog")

UNSUPPORTED_MESSAGE = "Link não suportado. Use o link de uma faixa, álbum ou playlist."


class CatalogReader:
    def __init__(self, fetch: Fetcher = http_fetch, limit: int = CATALOG_LIMIT):
        self._fetch = fetch
        self._limit = limit

    def read(self, url: str) -> CatalogCollection:
        url = self._resolve_short_link(url)
        if parsed := spotify.parse_url(url):
            kind, item_id = parsed
            page = self._fetch(spotify.embed_url(kind, item_id)).text
            collection = spotify.parse_embed(page, kind, item_id, url)
        elif parsed := deezer.parse_url(url):
            kind, item_id = parsed
            collection = deezer.read(lambda u: self._fetch(u).text, kind, item_id, url, self._limit)
        elif parsed := apple_music.parse_url(url):
            kind, item_id, country = parsed
            if kind == "playlist":
                collection = apple_music.parse_playlist_page(self._fetch(url).text, item_id, url, self._limit)
            else:
                collection = apple_music.read_lookup(lambda u: self._fetch(u).text, kind, item_id,
                                                     country, url, self._limit)
        elif parsed := tidal.parse_url(url):
            kind, item_id = parsed
            collection = tidal.parse_embed(self._fetch(tidal.embed_url(kind, item_id)).text,
                                           kind, item_id, url)
        else:
            raise InvalidInputError(UNSUPPORTED_MESSAGE)
        if not collection.tracks:
            raise InvalidInputError("Nenhuma faixa foi encontrada neste link.")
        log.info("catálogo lido: %s %s com %d faixas", collection.service, collection.kind,
                 len(collection.tracks))
        if len(collection.tracks) > self._limit:
            collection = replace(collection, tracks=collection.tracks[:self._limit], truncated=True)
        return collection

    def _resolve_short_link(self, url: str) -> str:
        host = (urlparse(url).hostname or "").lower()
        if host not in ("spotify.link", "link.deezer.com", "deezer.page.link"):
            return url
        fetched = self._fetch(url)
        final = fetched.url
        if (urlparse(final).hostname or "").lower() == host and host == "spotify.link":
            final = spotify.find_canonical(fetched.text) or final
        if (urlparse(final).hostname or "").lower() == host:
            raise InvalidInputError("Não foi possível abrir este link curto. Use o link completo.")
        return final
