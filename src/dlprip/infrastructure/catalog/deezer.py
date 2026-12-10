"""Deezer: API pública (api.deezer.com), sem login para conteúdo público."""

import json
import re
from collections.abc import Callable
from urllib.parse import urlparse

from dlprip.domain.catalog import CatalogCollection, CatalogTrack
from dlprip.domain.errors import AppError, ContentUnavailableError, InvalidInputError

_PATH = re.compile(r"^/(?:[a-z]{2}(?:-[a-z]{2})?/)?(track|album|playlist)/(\d+)", re.I)
API = "https://api.deezer.com"
PAGE_SIZE = 100


def parse_url(url: str) -> tuple[str, str] | None:
    parsed = urlparse(url)
    if (parsed.hostname or "").lower() not in ("deezer.com", "www.deezer.com"):
        return None
    m = _PATH.match(parsed.path)
    if not m:
        raise InvalidInputError("Link do Deezer não suportado. Use o link de uma faixa, álbum ou playlist.")
    return m.group(1).lower(), m.group(2)


def _json(text: str) -> dict:
    try:
        data = json.loads(text)
    except ValueError:
        raise AppError("Resposta inesperada do Deezer.", detail="deezer: json inválido") from None
    if isinstance(data, dict) and data.get("error"):
        code = (data["error"] or {}).get("code")
        raise ContentUnavailableError(
            "A lista não foi encontrada no Deezer. Confira o link; listas privadas não podem ser lidas.",
            detail=f"deezer error {code}",
        )
    return data


def _track(t: dict) -> CatalogTrack:
    names = [c.get("name") for c in t.get("contributors") or [] if c.get("name")]
    if not names and (t.get("artist") or {}).get("name"):
        names = [t["artist"]["name"]]
    duration = t.get("duration")
    return CatalogTrack(t.get("title") or "", tuple(dict.fromkeys(names)),
                        int(duration) if isinstance(duration, int) and duration > 0 else None)


def read(fetch_json: Callable[[str], str], kind: str, item_id: str, url: str,
         limit: int) -> CatalogCollection:
    info = _json(fetch_json(f"{API}/{kind}/{item_id}"))
    if kind == "track":
        tracks = [_track(info)]
        owner = tracks[0].artist_text or None
        thumb = (info.get("album") or {}).get("cover_xl")
        total = 1
    else:
        tracks = []
        index = 0
        total = info.get("nb_tracks")
        while len(tracks) < limit:
            page = _json(fetch_json(f"{API}/{kind}/{item_id}/tracks?index={index}&limit={PAGE_SIZE}"))
            items = page.get("data") or []
            tracks.extend(_track(t) for t in items if t.get("title"))
            index += len(items)
            if not items or not page.get("next"):
                break
        tracks = tracks[:limit]
        owner = ((info.get("artist") or {}).get("name") if kind == "album"
                 else (info.get("creator") or {}).get("name"))
        thumb = info.get("cover_xl") or info.get("picture_xl")
    return CatalogCollection(
        service="deezer", kind=kind, id=item_id, title=info.get("title") or "(sem título)",
        url=url, tracks=tuple(tracks), owner=owner, thumbnail_url=thumb,
        total=total if isinstance(total, int) else None,
        truncated=isinstance(total, int) and total > len(tracks),
    )
