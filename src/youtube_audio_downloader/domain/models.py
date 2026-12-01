"""Entidades e perfis de domínio. Não importa Flet nem yt-dlp."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class BitrateMode(StrEnum):
    CBR = "cbr"
    VBR = "vbr"
    ORIGINAL = "original"


@dataclass(frozen=True, slots=True)
class AudioProfile:
    """Perfil de saída de áudio. Única fonte da regra de conversão (§10.4)."""

    id: str
    label: str
    output_format: str
    bitrate_mode: BitrateMode
    bitrate_kbps: int | None = None
    vbr_quality: int | None = None
    description: str = ""


MP3_320 = AudioProfile(
    id="mp3_320",
    label="MP3 320 kbps",
    output_format="mp3",
    bitrate_mode=BitrateMode.CBR,
    bitrate_kbps=320,
    description=(
        "Bitrate fixo de 320 kbps para máxima compatibilidade. "
        "Não melhora a qualidade da fonte original."
    ),
)

MP3_VBR_HIGH = AudioProfile(
    id="mp3_vbr",
    label="MP3 VBR alta",
    output_format="mp3",
    bitrate_mode=BitrateMode.VBR,
    vbr_quality=0,
    description="Bitrate variável (qualidade 0). O tamanho final varia conforme o áudio.",
)

PROFILES: dict[str, AudioProfile] = {p.id: p for p in (MP3_320, MP3_VBR_HIGH)}
DEFAULT_PROFILE_ID = MP3_320.id


THEMES = ("dark", "light", "system")
SEARCH_LIMIT_OPTIONS = (6, 12, 24, 48)
MAX_CONCURRENCY = 1  # §12.2: concorrência inicial 1


@dataclass(frozen=True, slots=True)
class AppSettings:
    """Somente preferências não sensíveis (§14). Nunca cookies, tokens ou URLs de mídia."""

    theme: str = "dark"
    default_output_dir: str | None = None
    audio_profile: str = DEFAULT_PROFILE_ID
    initial_search_limit: int = 12
    download_concurrency: int = 1
    preview_fallback: str = "browser"

    @classmethod
    def from_dict(cls, data: dict) -> "AppSettings":
        """Tolerante: chaves desconhecidas são ignoradas e valores inválidos voltam ao padrão."""
        d = cls()
        theme = data.get("theme")
        out_dir = data.get("default_output_dir")
        profile = data.get("audio_profile")
        limit = data.get("initial_search_limit")
        conc = data.get("download_concurrency")
        return cls(
            theme=theme if theme in THEMES else d.theme,
            default_output_dir=out_dir if isinstance(out_dir, str) and out_dir.strip() else None,
            audio_profile=profile if profile in PROFILES else d.audio_profile,
            initial_search_limit=limit if limit in SEARCH_LIMIT_OPTIONS else d.initial_search_limit,
            download_concurrency=(
                conc if isinstance(conc, int) and 1 <= conc <= MAX_CONCURRENCY
                else d.download_concurrency
            ),
            preview_fallback="browser",
        )

    def to_dict(self) -> dict:
        return {
            "theme": self.theme,
            "default_output_dir": self.default_output_dir,
            "audio_profile": self.audio_profile,
            "initial_search_limit": self.initial_search_limit,
            "download_concurrency": self.download_concurrency,
            "preview_fallback": self.preview_fallback,
        }


@dataclass(frozen=True, slots=True)
class Video:
    id: str
    title: str
    webpage_url: str
    channel: str | None = None
    duration_seconds: int | None = None
    thumbnail_url: str | None = None
    availability: str | None = None
    extractor: str | None = None  # ex.: "Youtube", "Vimeo", "Soundcloud", "Generic"
    is_live: bool = False
    view_count: int | None = None

    @property
    def key(self) -> str:
        """Identidade única entre sites (IDs podem colidir entre extratores)."""
        return f"{(self.extractor or '').lower()}:{self.id}"


@dataclass(frozen=True, slots=True)
class PreviewSource:
    """Fonte efêmera para preview. Nunca persistir nem registrar em log (§18)."""

    video_id: str
    selected_format: str
    media_url: str = field(repr=False)
    headers: dict[str, str] = field(default_factory=dict, repr=False)
    expires_at: datetime | None = None


# --- disponibilidade e playlists (RF-008, T-04) ---------------------------------------

UNAVAILABLE_AVAILABILITY = {
    "private": "privado",
    "premium_only": "exclusivo Premium",
    "subscriber_only": "só para membros",
    "needs_auth": "requer login",
    "unavailable": "indisponível",
}
PLACEHOLDER_TITLES = {"[private video]": "privado", "[deleted video]": "removido"}


def unavailable_reason(video: Video) -> str | None:
    """Motivo legível para um item não poder ser baixado; None se estiver disponível."""
    if video.is_live:
        return "ao vivo"
    if reason := UNAVAILABLE_AVAILABILITY.get(video.availability or ""):
        return reason
    return PLACEHOLDER_TITLES.get(video.title.strip().lower())


@dataclass(frozen=True, slots=True)
class Playlist:
    id: str
    title: str
    webpage_url: str
    entries: tuple[Video, ...] = ()
    entry_count: int | None = None  # informado pela origem; pode não ser exato (§18)
    channel: str | None = None
    thumbnail_url: str | None = None
    truncated: bool = False  # listagem limitada para playlists grandes

    @property
    def unavailable_count(self) -> int:
        return sum(1 for v in self.entries if unavailable_reason(v))

    @property
    def hidden_count(self) -> int:
        """Itens que a origem conta mas não lista (ex.: vídeos indisponíveis ocultos)."""
        if self.truncated or self.entry_count is None:
            return 0
        return max(self.entry_count - len(self.entries), 0)
