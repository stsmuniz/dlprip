"""TIDAL: página pública de embed (embed.tidal.com), sem login.

Os metadados de cada faixa vêm em `window.tidalMediaSessionMetadata`; a duração, nos itens da
lista (`<time slot="duration">m:ss</time>`) ou, para uma faixa só, em `<tidal-duration-time>`.
"""

import html as html_lib
import json
import re
from urllib.parse import urlparse

from dlprip.domain.catalog import CatalogCollection, CatalogTrack
from dlprip.domain.errors import AppError, InvalidInputError

_PATH = re.compile(
    r"^/(?:browse/)?(track|album|playlist)s?/(?:[^/]+/)?([0-9a-f-]{4,})(?:/|$)", re.I,
)
_METADATA = re.compile(r"window\.tidalMediaSessionMetadata\s*=\s*(\{.*?\});?\s*(?:\n|</script>)", re.S)
_ITEM = re.compile(r'<list-item[^>]*product-id="([^"]+)"[^>]*product-type="track"[^>]*>(.*?)</list-item>', re.S)
_DURATION = re.compile(r'<time slot="duration">\s*(\d+):(\d{2})(?::(\d{2}))?\s*</time>')
_SINGLE_DURATION = re.compile(r"<tidal-duration-time>\s*(\d+)\s*</tidal-duration-time>")
_TITLE_SLOT = re.compile(r'<span slot="title">(.*?)</span>', re.S)
_H1 = re.compile(r"<h1[^>]*>(.*?)</h1>", re.S)
_HEADER_ARTIST = re.compile(r'class="media-artist"[^>]*>(.*?)</span>', re.S)
_TAG = re.compile(r"<[^>]+>")
EMBED_PATHS = {"track": "tracks", "album": "albums", "playlist": "playlists"}


def parse_url(url: str) -> tuple[str, str] | None:
    parsed = urlparse(url)
    if (parsed.hostname or "").lower() not in ("tidal.com", "www.tidal.com", "listen.tidal.com",
                                                "embed.tidal.com"):
        return None
    m = _PATH.match(parsed.path)
    if not m:
        raise InvalidInputError("Link do TIDAL não suportado. Use o link de uma faixa, álbum ou playlist.")
    return m.group(1).lower(), m.group(2)


def embed_url(kind: str, item_id: str) -> str:
    return f"https://embed.tidal.com/{EMBED_PATHS[kind]}/{item_id}"


def _text(fragment: str | None) -> str:
    return " ".join(html_lib.unescape(_TAG.sub("", fragment or "")).split())


def parse_embed(page: str, kind: str, item_id: str, url: str) -> CatalogCollection:
    m = _METADATA.search(page)
    try:
        meta = json.loads(m.group(1))
    except (AttributeError, ValueError) as exc:
        raise AppError("Não foi possível ler a lista do TIDAL (a página mudou de formato).",
                       detail=f"tidal embed: {type(exc).__name__}") from None

    def track(track_id: str, title_html: str | None, seconds: int | None) -> CatalogTrack:
        info = meta.get(track_id) or {}
        artist = info.get("artist") or ""
        artists = tuple(a.strip() for a in artist.split(",") if a.strip())
        return CatalogTrack(info.get("title") or _text(title_html), artists, seconds)

    if kind == "track":
        single = _SINGLE_DURATION.search(page)
        track_id = item_id if item_id in meta else next(iter(meta), item_id)
        tracks = [track(track_id, None, int(single.group(1)) if single else None)]
    else:
        tracks = []
        for track_id, body in _ITEM.findall(page):
            d = _DURATION.search(body)
            seconds = None
            if d:
                parts = [int(x) for x in d.groups() if x is not None]
                seconds = parts[0] * 60 + parts[1] if len(parts) == 2 else parts[0] * 3600 + parts[1] * 60 + parts[2]
            title = _TITLE_SLOT.search(body)
            tracks.append(track(track_id, title.group(1) if title else None, seconds))
    tracks = [t for t in tracks if t.title]
    h1 = _H1.search(page)
    owner = _HEADER_ARTIST.search(page)
    first = next(iter(meta.values()), {})
    images = first.get("artwork") or []
    return CatalogCollection(
        service="tidal", kind=kind, id=item_id,
        title=_text(h1.group(1)) if h1 else (tracks[0].title if tracks else "(sem título)"),
        url=url, tracks=tuple(tracks), owner=_text(owner.group(1)) if owner else None,
        thumbnail_url=images[-1].get("src") if kind != "playlist" and images else None,
    )
