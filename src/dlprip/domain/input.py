"""Classificação da entrada única (RF-001, RF-002)."""

import re
from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import parse_qs, urlparse

from dlprip.domain.errors import InvalidInputError

YOUTUBE_HOSTS = {
    "youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com",
    "youtu.be", "www.youtu.be", "youtube-nocookie.com", "www.youtube-nocookie.com",
}
_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_PLAYLIST_ID = re.compile(r"^[A-Za-z0-9_-]{2,}$")
_LOOKS_LIKE_URL = re.compile(r"^([a-z][a-z0-9+.-]*://|www\.)|^[\w-]+(\.[\w-]+)+/", re.I)

# Serviços com DRM: só a lista de faixas é lida; o áudio vem do YouTube (domain/catalog.py).
CATALOG_HOSTS = {
    "open.spotify.com": "spotify", "play.spotify.com": "spotify", "spotify.link": "spotify",
    "deezer.com": "deezer", "www.deezer.com": "deezer", "link.deezer.com": "deezer",
    "deezer.page.link": "deezer",
    "music.apple.com": "apple_music", "geo.music.apple.com": "apple_music",
    "tidal.com": "tidal", "www.tidal.com": "tidal", "listen.tidal.com": "tidal",
    "embed.tidal.com": "tidal",
}
UNSUPPORTED_HOSTS = {
    "music.amazon.com": "Amazon Music", "music.amazon.com.br": "Amazon Music",
    "amazon.com": "Amazon Music", "www.amazon.com": "Amazon Music",
}


class InputKind(StrEnum):
    VIDEO = "video"
    PLAYLIST = "playlist"
    SEARCH = "search"
    CATALOG = "catalog"  # faixa, álbum ou playlist de um serviço com DRM


@dataclass(frozen=True, slots=True)
class ClassifiedInput:
    kind: InputKind
    value: str  # URL (canônica no YouTube) ou consulta normalizada
    video_id: str | None = None
    playlist_id: str | None = None
    is_youtube: bool = True
    service: str | None = None  # chave de catalog.SERVICE_LABELS (só para CATALOG)


def video_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def playlist_url(playlist_id: str) -> str:
    return f"https://www.youtube.com/playlist?list={playlist_id}"


def _video(video_id: str, playlist_id: str | None = None) -> ClassifiedInput:
    if not _VIDEO_ID.match(video_id):
        raise InvalidInputError("O identificador do vídeo na URL parece incompleto. Confira o link.")
    pl = playlist_id if playlist_id and _PLAYLIST_ID.match(playlist_id) else None
    return ClassifiedInput(InputKind.VIDEO, video_url(video_id), video_id=video_id, playlist_id=pl)


def classify_input(raw: str) -> ClassifiedInput:
    text = " ".join(raw.split())
    if not text:
        raise InvalidInputError("Digite uma URL ou termos de pesquisa.")

    if not _LOOKS_LIKE_URL.search(text):
        return ClassifiedInput(InputKind.SEARCH, text)

    if " " in text:
        raise InvalidInputError("A URL contém espaços. Cole apenas o link.")
    if re.match(r"^[a-z][a-z0-9+.-]*://", text, re.I) and not re.match(r"^https?://", text, re.I):
        raise InvalidInputError("Use um link que comece com http:// ou https://.")
    url = text if re.match(r"^https?://", text, re.I) else f"https://{text}"
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if not host:
        raise InvalidInputError("Link inválido. Confira o endereço.")
    if service := CATALOG_HOSTS.get(host):
        return ClassifiedInput(InputKind.CATALOG, url, is_youtube=False, service=service)
    if host in UNSUPPORTED_HOSTS and (host.startswith("music.") or "/music/" in parsed.path):
        raise InvalidInputError(
            f"Links do {UNSUPPORTED_HOSTS[host]} não são suportados: a lista de faixas só é "
            "acessível com login."
        )
    if host not in YOUTUBE_HOSTS:
        # Outros sites: o yt-dlp decide se há mídia extraível (extratores dedicados ou genérico).
        return ClassifiedInput(InputKind.VIDEO, url, is_youtube=False)

    query = parse_qs(parsed.query)
    list_id = (query.get("list") or [None])[0]
    parts = [p for p in parsed.path.split("/") if p]

    if host.endswith("youtu.be"):
        if not parts:
            raise InvalidInputError("Link curto sem identificador de vídeo.")
        return _video(parts[0], list_id)
    if parts[:1] == ["watch"]:
        vid = (query.get("v") or [None])[0]
        if not vid:
            raise InvalidInputError("URL de vídeo sem o parâmetro v=. Confira o link.")
        return _video(vid, list_id)
    if len(parts) >= 2 and parts[0] in ("shorts", "live", "embed", "v"):
        return _video(parts[1], list_id)
    if parts[:1] == ["playlist"]:
        if not list_id or not _PLAYLIST_ID.match(list_id):
            raise InvalidInputError("URL de playlist sem o parâmetro list=. Confira o link.")
        return ClassifiedInput(InputKind.PLAYLIST, playlist_url(list_id), playlist_id=list_id)
    raise InvalidInputError(
        "Tipo de link não suportado. Use o link de um vídeo ou de uma playlist."
    )
