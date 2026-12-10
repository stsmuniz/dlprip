"""Correspondência entre faixas de catálogos com DRM e vídeos do YouTube.

Regra do produto: sem uma correspondência confiável (artista presente, título equivalente e
duração compatível), a faixa fica marcada como "sem correspondência" e não é baixada.
"""

import asyncio
import re
import unicodedata
from collections.abc import Awaitable, Callable

from dlprip.domain.catalog import CatalogCollection, CatalogTrack
from dlprip.domain.errors import AppError
from dlprip.domain.models import Playlist, Video

SEARCH_RESULTS = 10
CONCURRENCY = 4
MIN_TITLE_COVERAGE = 0.8

# versões diferentes da gravação original: recusadas quando o título da faixa não as menciona
_VARIANT_WORDS = {
    "live", "vivo", "cover", "karaoke", "instrumental", "remix", "slowed", "sped", "reverb",
    "nightcore", "8d", "acoustic", "acustico", "piano", "orchestral", "bass boosted", "mashup",
    "tutorial", "reaction", "loop", "hour",
}
_MINOR_PENALTY = {"lyrics", "lyric", "letra", "legendado", "traducao", "visualizer", "video"}
_DECORATION = re.compile(
    r"\s*[\(\[][^\)\]]*\b(feat|ft|with|remaster(ed)?)\b[^\)\]]*[\)\]]"  # (feat. X) [Remastered 2011]
    r"|\s*[\(\[]from\b[^\)\]]*[\)\]]"  # [From "Filme"]
    r"|\s+-\s+[^-]*\bremaster(ed)?\b.*$"  # " - Remastered 2009"
    r"|\s+(feat|ft)\.?\s.*$",  # " feat. X"
    re.I,
)

SearchFn = Callable[[str, int], Awaitable[list[Video]]]
ProgressFn = Callable[[int, int], None]


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.replace("&", " and ")
    return " ".join(re.sub(r"[^\w]+", " ", text).split())


def _tokens(text: str) -> list[str]:
    return normalize(text).split()


def clean_title(title: str) -> str:
    """Tira sufixos que o YouTube raramente repete (feat., remaster)."""
    cleaned = _DECORATION.sub("", title).strip()
    return cleaned or title.strip()


def search_query(track: CatalogTrack) -> str:
    artist = track.artists[0] if track.artists else ""
    return " ".join(f"{artist} {clean_title(track.title)}".split())


def duration_tolerance(seconds: int) -> float:
    return max(4.0, seconds * 0.025)


def score(track: CatalogTrack, video: Video) -> float | None:
    """Pontuação do candidato; None quando não serve (regra conservadora)."""
    if video.is_live or not video.webpage_url:
        return None
    haystack = f" {normalize(video.title)} "
    context = f" {normalize(video.channel or '')} {haystack} "

    # artista: ao menos um dos artistas creditados no canal ou no título
    if track.artists and not any(f" {normalize(a)} " in context for a in track.artists if normalize(a)):
        return None

    # título: quase todas as palavras do título da faixa presentes no do vídeo
    wanted = _tokens(clean_title(track.title))
    if wanted:
        found = sum(1 for t in wanted if f" {t} " in haystack)
        if found / len(wanted) < MIN_TITLE_COVERAGE:
            return None

    # versões alternativas (ao vivo, cover, remix...) que a faixa original não menciona
    original = f" {normalize(track.title)} "
    for word in _VARIANT_WORDS:
        if f" {word} " in haystack and f" {word} " not in original:
            return None

    total = 0.0
    if track.duration_seconds:
        if video.duration_seconds is None:
            return None
        diff = abs(video.duration_seconds - track.duration_seconds)
        tolerance = duration_tolerance(track.duration_seconds)
        if diff > tolerance:
            return None
        total += 3 * (1 - diff / tolerance)
    if video.official_audio:
        total += 5
    channel = normalize((video.channel or "").removesuffix(" - Topic"))
    if channel and any(channel == normalize(a) for a in track.artists):
        total += 3
    if "official audio" in haystack or "audio oficial" in haystack:
        total += 1
    total -= sum(0.5 for word in _MINOR_PENALTY if f" {word} " in haystack)
    return total


def best_match(track: CatalogTrack, candidates: list[Video]) -> Video | None:
    scored = [(s, i, v) for i, v in enumerate(candidates) if (s := score(track, v)) is not None]
    if not scored:
        return None
    # empate: mantém a ordem de relevância da pesquisa
    return max(scored, key=lambda item: (item[0], -item[1]))[2]


def matched_video(track: CatalogTrack, video: Video) -> Video:
    """O vídeo encontrado, exibido com os dados da faixa e salvo como "Artistas - Título"."""
    return Video(
        id=video.id, title=track.title, webpage_url=video.webpage_url,
        channel=track.artist_text or video.channel, duration_seconds=video.duration_seconds,
        thumbnail_url=video.thumbnail_url, availability=video.availability,
        extractor=video.extractor, official_audio=video.official_audio,
        file_stem=track.display_name,
    )


def unmatched_video(index: int, track: CatalogTrack) -> Video:
    return Video(id=f"sem-correspondencia-{index}", title=track.title, webpage_url="",
                 channel=track.artist_text or None, duration_seconds=track.duration_seconds,
                 availability="no_match")


async def find_match(search: SearchFn, track: CatalogTrack) -> Video | None:
    query = search_query(track)
    match = best_match(track, await search(query, SEARCH_RESULTS))
    if match is None:  # segunda tentativa: privilegia as faixas oficiais das distribuidoras
        match = best_match(track, await search(f'{query} "Provided to YouTube"', SEARCH_RESULTS))
    return match


async def resolve_collection(collection: CatalogCollection, search: SearchFn,
                             progress: ProgressFn | None = None,
                             concurrency: int = CONCURRENCY) -> Playlist:
    """Procura cada faixa no YouTube (em paralelo, limitado) e monta uma playlist."""
    semaphore = asyncio.Semaphore(concurrency)
    total = len(collection.tracks)
    done = 0
    errors: list[AppError] = []

    async def resolve(track: CatalogTrack) -> Video | None:
        nonlocal done
        async with semaphore:
            try:
                return await find_match(search, track)
            except AppError as exc:  # uma faixa com falha não derruba a lista inteira
                errors.append(exc)
                return None
            finally:
                done += 1
                if progress is not None:
                    progress(done, total)

    matches = await asyncio.gather(*(resolve(t) for t in collection.tracks))
    if errors and len(errors) == total:
        raise errors[0]  # ex.: sem rede — melhor mostrar o erro do que "nada encontrado"
    entries = tuple(
        matched_video(track, match) if match is not None else unmatched_video(i, track)
        for i, (track, match) in enumerate(zip(collection.tracks, matches))
    )
    return Playlist(
        id=f"{collection.service}:{collection.id}", title=collection.title,
        webpage_url=collection.url, entries=entries, entry_count=collection.total,
        channel=collection.owner, thumbnail_url=collection.thumbnail_url,
        truncated=collection.truncated, source_label=collection.label,
    )
