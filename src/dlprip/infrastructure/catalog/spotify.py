"""Spotify: página pública de embed (sem login nem credenciais de API).

O embed traz no `__NEXT_DATA__` título, artistas e duração; listas vêm limitadas a 100 faixas.
"""

import json
import re
from urllib.parse import urlparse

from dlprip.domain.catalog import CatalogCollection, CatalogTrack
from dlprip.domain.errors import AppError, InvalidInputError

_PATH = re.compile(r"^/(?:intl-[a-z-]+/)?(?:embed/)?(track|album|playlist)/([A-Za-z0-9]{10,})", re.I)
_NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
EMBED_LIMIT = 100


def parse_url(url: str) -> tuple[str, str] | None:
    parsed = urlparse(url)
    if (parsed.hostname or "").lower() not in ("open.spotify.com", "play.spotify.com"):
        return None
    m = _PATH.match(parsed.path)
    if not m:
        raise InvalidInputError(
            "Link do Spotify não suportado. Use o link de uma faixa, álbum ou playlist."
        )
    return m.group(1).lower(), m.group(2)


def embed_url(kind: str, item_id: str) -> str:
    return f"https://open.spotify.com/embed/{kind}/{item_id}"


def find_canonical(text: str) -> str | None:
    """Link curto (spotify.link) que cai numa página intermediária com o link real."""
    m = re.search(r"https://open\.spotify\.com/(?:intl-[a-z-]+/)?(?:track|album|playlist)/[A-Za-z0-9]+", text)
    return m.group(0) if m else None


def _artists(text: str | None) -> tuple[str, ...]:
    return tuple(a.strip() for a in (text or "").replace("\xa0", " ").split(",") if a.strip())


def _seconds(ms) -> int | None:
    return round(ms / 1000) if isinstance(ms, (int, float)) and ms > 0 else None


def parse_embed(html: str, kind: str, item_id: str, url: str) -> CatalogCollection:
    m = _NEXT_DATA.search(html)
    try:
        entity = json.loads(m.group(1))["props"]["pageProps"]["state"]["data"]["entity"]
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise AppError("Não foi possível ler a lista do Spotify (a página mudou de formato).",
                       detail=f"spotify embed: {type(exc).__name__}") from None

    cover = None
    for source in ((entity.get("coverArt") or {}).get("sources") or []):
        cover = source.get("url") or cover
    if kind == "track":
        tracks = (CatalogTrack(
            title=entity.get("title") or entity.get("name") or "",
            artists=tuple(a.get("name") for a in entity.get("artists") or [] if a.get("name")),
            duration_seconds=_seconds(entity.get("duration")),
        ),)
        owner = tracks[0].artist_text or None
    else:
        tracks = tuple(
            CatalogTrack(t.get("title") or "", _artists(t.get("subtitle")), _seconds(t.get("duration")))
            for t in entity.get("trackList") or []
            if t.get("title") and (t.get("entityType") in (None, "track"))
        )
        owner = (entity.get("subtitle") or "").replace("\xa0", " ") or None
    return CatalogCollection(
        service="spotify", kind=kind, id=item_id,
        title=entity.get("title") or entity.get("name") or "(sem título)",
        url=url, tracks=tracks, owner=owner, thumbnail_url=cover,
        truncated=kind == "playlist" and len(tracks) >= EMBED_LIMIT,
    )
