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


@dataclass(frozen=True, slots=True)
class Video:
    id: str
    title: str
    webpage_url: str
    channel: str | None = None
    duration_seconds: int | None = None
    thumbnail_url: str | None = None
    availability: str | None = None


@dataclass(frozen=True, slots=True)
class PreviewSource:
    """Fonte efêmera para preview. Nunca persistir nem registrar em log (§18)."""

    video_id: str
    selected_format: str
    media_url: str = field(repr=False)
    headers: dict[str, str] = field(default_factory=dict, repr=False)
    expires_at: datetime | None = None
