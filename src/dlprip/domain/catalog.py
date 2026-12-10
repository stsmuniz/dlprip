"""Catálogos de streaming com DRM (Spotify, Deezer, Apple Music, TIDAL).

O app nunca baixa desses serviços: lê só os metadados públicos (título, artistas, duração) e
procura cada faixa no YouTube. O download segue o fluxo normal, com a mesma confirmação de
autorização.
"""

from dataclasses import dataclass

SERVICE_LABELS = {
    "spotify": "Spotify",
    "deezer": "Deezer",
    "apple_music": "Apple Music",
    "tidal": "TIDAL",
}
KIND_LABELS = {"track": "faixa", "album": "álbum", "playlist": "playlist"}

CATALOG_LIMIT = 200  # cada faixa custa uma pesquisa no YouTube


@dataclass(frozen=True, slots=True)
class CatalogTrack:
    title: str
    artists: tuple[str, ...] = ()
    duration_seconds: int | None = None

    @property
    def artist_text(self) -> str:
        return ", ".join(self.artists)

    @property
    def display_name(self) -> str:
        """“Artistas - Título”, usado como nome do arquivo baixado."""
        return f"{self.artist_text} - {self.title}" if self.artists else self.title


@dataclass(frozen=True, slots=True)
class CatalogCollection:
    service: str  # chave de SERVICE_LABELS
    kind: str  # chave de KIND_LABELS
    id: str
    title: str
    url: str
    tracks: tuple[CatalogTrack, ...] = ()
    owner: str | None = None
    thumbnail_url: str | None = None
    total: int | None = None  # informado pela origem, quando houver
    truncated: bool = False

    @property
    def label(self) -> str:
        """Ex.: “SPOTIFY · ÁLBUM”."""
        service = SERVICE_LABELS.get(self.service, self.service)
        return f"{service} · {KIND_LABELS.get(self.kind, self.kind)}".upper()
