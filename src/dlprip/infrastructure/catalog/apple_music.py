"""Apple Music: iTunes Lookup API (oficial e pública) para faixas e álbuns; para playlists,
os dados que a página pública já traz (`serialized-server-data`)."""

import json
import re
from collections.abc import Callable
from urllib.parse import parse_qs, urlparse

from dlprip.domain.catalog import CatalogCollection, CatalogTrack
from dlprip.domain.errors import AppError, ContentUnavailableError, InvalidInputError

_PATH = re.compile(r"^/(?:([a-z]{2})/)?(album|playlist|song)/(?:[^/]+/)?([^/]+)$", re.I)
_SERVER_DATA = re.compile(r'<script[^>]*id="serialized-server-data"[^>]*>(.*?)</script>', re.S)
LOOKUP = "https://itunes.apple.com/lookup"


def parse_url(url: str) -> tuple[str, str, str] | None:
    """(tipo, id, país). Álbum com `?i=<faixa>` é tratado como faixa."""
    parsed = urlparse(url)
    if (parsed.hostname or "").lower() not in ("music.apple.com", "geo.music.apple.com"):
        return None
    m = _PATH.match(parsed.path.rstrip("/"))
    if not m:
        raise InvalidInputError(
            "Link do Apple Music não suportado. Use o link de uma música, álbum ou playlist."
        )
    country, kind, item_id = (m.group(1) or "us").lower(), m.group(2).lower(), m.group(3)
    track_id = (parse_qs(parsed.query).get("i") or [None])[0]
    if kind == "album" and track_id:
        return "track", track_id, country
    return ("track" if kind == "song" else kind), item_id, country


def _seconds(ms) -> int | None:
    return round(ms / 1000) if isinstance(ms, (int, float)) and ms > 0 else None


def _artwork(url: str | None) -> str | None:
    return url.replace("100x100bb", "600x600bb") if url else None


def read_lookup(fetch: Callable[[str], str], kind: str, item_id: str, country: str,
                url: str, limit: int) -> CatalogCollection:
    query = f"{LOOKUP}?id={item_id}&country={country}"
    if kind == "album":
        query += f"&entity=song&limit={min(limit, 200)}"
    try:
        results = json.loads(fetch(query)).get("results") or []
    except (ValueError, AttributeError):
        raise AppError("Resposta inesperada do Apple Music.", detail="itunes: json inválido") from None
    songs = [r for r in results if r.get("wrapperType") == "track" and r.get("trackName")]
    if not songs:
        raise ContentUnavailableError(
            "Não foi encontrado no Apple Music. Confira o link (o conteúdo pode não estar "
            "disponível neste país).", detail=f"itunes lookup vazio ({kind})")
    head = next((r for r in results if r.get("wrapperType") == "collection"), songs[0])
    tracks = tuple(
        CatalogTrack(s["trackName"], (s["artistName"],) if s.get("artistName") else (),
                     _seconds(s.get("trackTimeMillis")))
        for s in songs
    )
    title = tracks[0].title if kind == "track" else head.get("collectionName") or "(sem título)"
    total = head.get("trackCount") if kind == "album" else 1
    return CatalogCollection(
        service="apple_music", kind=kind, id=item_id, title=title, url=url, tracks=tracks,
        owner=head.get("artistName"), thumbnail_url=_artwork(head.get("artworkUrl100")),
        total=total if isinstance(total, int) else None,
        truncated=isinstance(total, int) and total > len(tracks),
    )


def parse_playlist_page(html: str, item_id: str, url: str, limit: int) -> CatalogCollection:
    m = _SERVER_DATA.search(html)
    try:
        sections = json.loads(m.group(1))["data"][0]["data"]["sections"]
    except (AttributeError, KeyError, IndexError, TypeError, ValueError) as exc:
        raise AppError("Não foi possível ler a playlist do Apple Music (a página mudou de formato).",
                       detail=f"apple page: {type(exc).__name__}") from None
    header = next((s["items"][0] for s in sections
                   if s.get("itemKind") == "containerDetailHeaderLockup" and s.get("items")), {})
    tracks = []
    for section in sections:
        if section.get("itemKind") != "trackLockup":
            continue
        for item in section.get("items") or []:
            if item.get("title"):
                artists = tuple(link["title"] for link in item.get("subtitleLinks") or [] if link.get("title"))
                tracks.append(CatalogTrack(item["title"], artists, _seconds(item.get("duration"))))
        break  # só a lista principal (as demais seções são sugestões)
    total = header.get("trackCount")
    owner = ", ".join(link["title"] for link in header.get("subtitleLinks") or [] if link.get("title"))
    art = ((header.get("artwork") or {}).get("dictionary") or {}).get("url")
    return CatalogCollection(
        service="apple_music", kind="playlist", id=item_id, title=header.get("title") or "(sem título)",
        url=url, tracks=tuple(tracks[:limit]), owner=owner or None,
        thumbnail_url=art.replace("{w}", "600").replace("{h}", "600").replace("{f}", "jpg") if art else None,
        total=total if isinstance(total, int) else None,
        truncated=(isinstance(total, int) and total > min(len(tracks), limit)) or len(tracks) > limit,
    )
