"""Links de serviços com DRM (Spotify, Deezer, Apple Music, TIDAL): leitura da lista de faixas,
correspondência com o YouTube e nome do arquivo final. Sem rede: páginas e APIs simuladas."""

import asyncio
import json

import pytest

from dlprip.application.catalog import (
    best_match,
    clean_title,
    resolve_collection,
    score,
    search_query,
)
from dlprip.application.download_queue import DownloadQueue
from dlprip.application.services import AppServices, SettingsService
from dlprip.domain.catalog import CatalogCollection, CatalogTrack
from dlprip.domain.errors import ContentUnavailableError, InvalidInputError, NetworkError
from dlprip.domain.input import InputKind, classify_input
from dlprip.domain.models import MP3_320, Video, unavailable_reason
from dlprip.infrastructure.catalog import CatalogReader, apple_music, deezer, spotify, tidal
from dlprip.infrastructure.catalog.http import Fetched
from dlprip.infrastructure.settings_repository import JsonSettingsRepository
from dlprip.infrastructure.ytdlp.downloader import safe_stem
from dlprip.infrastructure.ytdlp.gateway import video_from_info

from .test_m2_downloader_queue import VID, FakeYDL, downloader, run
from .test_m4_playlist_batch import OkDiagnostics

# --- classificação da entrada ---------------------------------------------------------------


@pytest.mark.parametrize(("raw", "service"), [
    ("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M?si=abc", "spotify"),
    ("open.spotify.com/intl-pt/track/3sK8wGT43QFpWrvNQsrQya", "spotify"),
    ("https://spotify.link/AbCdEf", "spotify"),
    ("https://www.deezer.com/br/album/302127", "deezer"),
    ("https://link.deezer.com/s/30abc", "deezer"),
    ("https://music.apple.com/us/album/abbey-road/1474815798", "apple_music"),
    ("https://tidal.com/browse/album/77646169", "tidal"),
    ("https://listen.tidal.com/playlist/36ea71a8-445e-41a4-82ab-6628c581535d", "tidal"),
])
def test_streaming_links_are_catalog_inputs(raw, service):
    c = classify_input(raw)
    assert c.kind == InputKind.CATALOG and c.service == service and not c.is_youtube


def test_amazon_music_is_refused_with_reason():
    with pytest.raises(InvalidInputError, match="Amazon Music"):
        classify_input("https://music.amazon.com/albums/B0BN9YPZHM")


# --- Spotify -------------------------------------------------------------------------------

def spotify_page(entity):
    data = {"props": {"pageProps": {"state": {"data": {"entity": entity}}}}}
    return f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script></html>'


@pytest.mark.parametrize(("url", "expected"), [
    ("https://open.spotify.com/track/3sK8wGT43QFpWrvNQsrQya", ("track", "3sK8wGT43QFpWrvNQsrQya")),
    ("https://open.spotify.com/intl-pt/album/0ETFjACtuP2ADo6LFhL6HN?si=x", ("album", "0ETFjACtuP2ADo6LFhL6HN")),
    ("https://open.spotify.com/embed/playlist/37i9dQZF1DXcBWIGoYBM5M", ("playlist", "37i9dQZF1DXcBWIGoYBM5M")),
    ("https://www.deezer.com/track/1", None),
])
def test_spotify_parse_url(url, expected):
    assert spotify.parse_url(url) == expected


def test_spotify_rejects_artist_and_podcast_links():
    for url in ("https://open.spotify.com/artist/4q3ewBCX7sLwd24euuV69X",
                "https://open.spotify.com/episode/4q3ewBCX7sLwd24euuV69X"):
        with pytest.raises(InvalidInputError):
            spotify.parse_url(url)


def test_spotify_playlist_embed():
    page = spotify_page({
        "type": "playlist", "title": "Hits", "subtitle": "Spotify",
        "coverArt": {"sources": [{"url": "https://i.scdn.co/x"}]},
        "trackList": [
            {"title": "DtMF", "subtitle": "Bad Bunny", "duration": 237117, "entityType": "track"},
            {"title": "BbY WOW", "subtitle": "KAROL G,\xa0Judeline", "duration": 225835},
            {"title": "Episódio", "subtitle": "Podcast", "duration": 1, "entityType": "episode"},
        ],
    })
    c = spotify.parse_embed(page, "playlist", "id1", "https://open.spotify.com/playlist/id1")
    assert (c.title, c.owner, c.thumbnail_url, c.truncated) == ("Hits", "Spotify", "https://i.scdn.co/x", False)
    assert c.tracks == (CatalogTrack("DtMF", ("Bad Bunny",), 237),
                        CatalogTrack("BbY WOW", ("KAROL G", "Judeline"), 226))
    assert c.label == "SPOTIFY · PLAYLIST"


def test_spotify_track_embed_and_truncation():
    page = spotify_page({"type": "track", "title": "DtMF", "artists": [{"name": "Bad Bunny"}],
                         "duration": 237117})
    c = spotify.parse_embed(page, "track", "t", "u")
    assert c.tracks == (CatalogTrack("DtMF", ("Bad Bunny",), 237),) and c.owner == "Bad Bunny"
    big = spotify_page({"type": "playlist", "title": "Big", "trackList": [
        {"title": f"t{i}", "subtitle": "A", "duration": 1000} for i in range(spotify.EMBED_LIMIT)]})
    assert spotify.parse_embed(big, "playlist", "p", "u").truncated


def test_spotify_changed_page_gives_friendly_error():
    with pytest.raises(Exception, match="mudou de formato"):
        spotify.parse_embed("<html></html>", "track", "t", "u")


# --- Deezer --------------------------------------------------------------------------------

def test_deezer_parse_url():
    assert deezer.parse_url("https://www.deezer.com/br/album/302127") == ("album", "302127")
    assert deezer.parse_url("https://www.deezer.com/en/playlist/3155776842?utm=x") == ("playlist", "3155776842")
    assert deezer.parse_url("https://open.spotify.com/track/x") is None


def test_deezer_playlist_paginates_and_respects_limit():
    pages = {
        "https://api.deezer.com/playlist/9": {"title": "Top", "nb_tracks": 250, "creator": {"name": "Deezer"},
                                             "picture_xl": "pic"},
        "https://api.deezer.com/playlist/9/tracks?index=0&limit=100": {
            "data": [{"title": f"t{i}", "duration": 200, "artist": {"name": "A"}} for i in range(100)],
            "next": "..."},
        "https://api.deezer.com/playlist/9/tracks?index=100&limit=100": {
            "data": [{"title": f"t{i}", "duration": 200, "artist": {"name": "A"}} for i in range(100, 200)],
            "next": "..."},
    }
    seen = []

    def fetch(url):
        seen.append(url)
        return json.dumps(pages[url])

    c = deezer.read(fetch, "playlist", "9", "u", limit=150)
    assert len(c.tracks) == 150 and c.total == 250 and c.truncated
    assert (c.title, c.owner, c.thumbnail_url) == ("Top", "Deezer", "pic")
    assert c.tracks[0] == CatalogTrack("t0", ("A",), 200)


def test_deezer_track_uses_contributors_and_errors_are_translated():
    track = {"title": "Song", "duration": 180, "artist": {"name": "A"},
             "contributors": [{"name": "A"}, {"name": "B"}, {"name": "A"}], "album": {"cover_xl": "c"}}
    c = deezer.read(lambda u: json.dumps(track), "track", "1", "u", limit=10)
    assert c.tracks == (CatalogTrack("Song", ("A", "B"), 180),) and c.thumbnail_url == "c"
    with pytest.raises(ContentUnavailableError):
        deezer.read(lambda u: json.dumps({"error": {"code": 800}}), "album", "1", "u", limit=10)


# --- Apple Music ---------------------------------------------------------------------------

@pytest.mark.parametrize(("url", "expected"), [
    ("https://music.apple.com/us/album/abbey-road/1474815798", ("album", "1474815798", "us")),
    ("https://music.apple.com/br/album/abbey-road/1474815798?i=1474815799", ("track", "1474815799", "br")),
    ("https://music.apple.com/us/song/come-together/1474815799", ("track", "1474815799", "us")),
    ("https://music.apple.com/us/playlist/todays-hits/pl.f4d106fed2bd", ("playlist", "pl.f4d106fed2bd", "us")),
])
def test_apple_parse_url(url, expected):
    assert apple_music.parse_url(url) == expected


def test_apple_album_lookup():
    payload = {"results": [
        {"wrapperType": "collection", "collectionName": "Abbey Road", "artistName": "The Beatles",
         "trackCount": 2, "artworkUrl100": "https://a/100x100bb.jpg"},
        {"wrapperType": "track", "trackName": "Come Together", "artistName": "The Beatles",
         "trackTimeMillis": 260200},
        {"wrapperType": "track", "trackName": "Something", "artistName": "The Beatles",
         "trackTimeMillis": 182000},
    ]}
    seen = []
    c = apple_music.read_lookup(lambda u: seen.append(u) or json.dumps(payload), "album", "1", "br", "u", 200)
    assert "entity=song" in seen[0] and "country=br" in seen[0]
    assert (c.title, c.owner, c.thumbnail_url) == ("Abbey Road", "The Beatles", "https://a/600x600bb.jpg")
    assert [t.title for t in c.tracks] == ["Come Together", "Something"] and not c.truncated
    with pytest.raises(ContentUnavailableError):
        apple_music.read_lookup(lambda u: json.dumps({"results": []}), "track", "1", "us", "u", 200)


def test_apple_playlist_page():
    data = {"data": [{"data": {"sections": [
        {"itemKind": "containerDetailHeaderLockup", "items": [
            {"title": "Today's Hits", "trackCount": 3, "subtitleLinks": [{"title": "Apple Music Hits"}]}]},
        {"itemKind": "trackLockup", "items": [
            {"title": "BbY WOW", "duration": 225835,
             "subtitleLinks": [{"title": "KAROL G"}, {"title": "Judeline"}]},
            {"title": "Housewife", "duration": 208810, "subtitleLinks": [{"title": "Tate McRae"}]},
        ]},
        {"itemKind": "trackLockup", "items": [{"title": "Sugestão", "duration": 1}]},
    ]}}]}
    page = f'<script type="application/json" id="serialized-server-data">{json.dumps(data)}</script>'
    c = apple_music.parse_playlist_page(page, "pl.x", "u", 200)
    assert c.title == "Today's Hits" and c.owner == "Apple Music Hits" and c.total == 3 and c.truncated
    assert c.tracks == (CatalogTrack("BbY WOW", ("KAROL G", "Judeline"), 226),
                        CatalogTrack("Housewife", ("Tate McRae",), 209))


# --- TIDAL ---------------------------------------------------------------------------------

def tidal_item(track_id, title, artist_html, duration):
    return (f'<list-item tabindex="1" role="listitem" product-id="{track_id}" product-type="track" >'
            f'<span slot="index">1</span><span slot="title">{title}</span>'
            f'<span slot="artist">{artist_html}</span><time slot="duration">{duration}</time></list-item>')


def tidal_page(meta, body):
    return (f"<script>\nwindow.tidalCountryCode='BR';\nwindow.tidalMediaSessionMetadata={json.dumps(meta)};\n"
            f"</script><main>{body}</main>")


@pytest.mark.parametrize(("url", "expected"), [
    ("https://tidal.com/browse/album/77646169", ("album", "77646169")),
    ("https://tidal.com/album/sea-change/77646169", ("album", "77646169")),
    ("https://listen.tidal.com/track/77646170/u", ("track", "77646170")),
    ("https://tidal.com/playlist/36ea71a8-445e-41a4-82ab-6628c581535d", ("playlist", "36ea71a8-445e-41a4-82ab-6628c581535d")),
])
def test_tidal_parse_url(url, expected):
    assert tidal.parse_url(url) == expected


def test_tidal_album_embed():
    meta = {"1": {"title": "The Golden Age", "artist": "Beck", "artwork": [{"src": "s80"}, {"src": "s1280"}]},
            "2": {"title": "Paper Tiger", "artist": "Beck"}}
    body = ('<h1><a href="x">Sea Change</a></h1><span class="media-artist" title="Artist: Beck">Beck</span>'
            + tidal_item("1", "The Golden Age", "", "4:36") + tidal_item("2", "Paper Tiger", "", "1:04:35"))
    c = tidal.parse_embed(tidal_page(meta, body), "album", "9", "u")
    assert (c.title, c.owner, c.thumbnail_url) == ("Sea Change", "Beck", "s1280")
    assert c.tracks == (CatalogTrack("The Golden Age", ("Beck",), 276),
                        CatalogTrack("Paper Tiger", ("Beck",), 3875))


def test_tidal_single_track_embed():
    meta = {"77646170": {"title": "The Golden Age", "artist": "Beck"}}
    page = tidal_page(meta, "<h1>The Golden Age</h1><tidal-duration-time>276</tidal-duration-time>")
    c = tidal.parse_embed(page, "track", "77646170", "u")
    assert c.tracks == (CatalogTrack("The Golden Age", ("Beck",), 276),)


# --- leitor (despacho e links curtos) ---------------------------------------------------------

def test_reader_resolves_short_links_and_dispatches():
    track = {"title": "Song", "duration": 180, "artist": {"name": "A"}}
    responses = {
        "https://link.deezer.com/s/abc": Fetched("", "https://www.deezer.com/br/track/42?host=x"),
        "https://api.deezer.com/track/42": Fetched(json.dumps(track), "https://api.deezer.com/track/42"),
    }
    c = CatalogReader(fetch=responses.__getitem__).read("https://link.deezer.com/s/abc")
    assert c.service == "deezer" and c.tracks[0].title == "Song"


def test_reader_spotify_short_link_from_page_body():
    page = spotify_page({"type": "track", "title": "DtMF", "artists": [{"name": "Bad Bunny"}], "duration": 1000})
    responses = {
        "https://spotify.link/x": Fetched('<a href="https://open.spotify.com/track/3sK8wGT43QFpWrvNQsrQya?si=1">',
                                          "https://spotify.link/x"),
        "https://open.spotify.com/embed/track/3sK8wGT43QFpWrvNQsrQya": Fetched(page, "same"),
    }
    assert CatalogReader(fetch=responses.__getitem__).read("https://spotify.link/x").title == "DtMF"


def test_reader_rejects_empty_and_unknown():
    reader = CatalogReader(fetch=lambda u: Fetched(json.dumps({"title": "x", "nb_tracks": 0}), u))
    with pytest.raises(InvalidInputError):
        reader.read("https://example.com/a")
    empty = {"https://api.deezer.com/album/1": Fetched(json.dumps({"title": "x"}), ""),
             "https://api.deezer.com/album/1/tracks?index=0&limit=100": Fetched(json.dumps({"data": []}), "")}
    with pytest.raises(InvalidInputError, match="Nenhuma faixa"):
        CatalogReader(fetch=empty.__getitem__).read("https://www.deezer.com/album/1")


# --- correspondência ------------------------------------------------------------------------

def yt(vid, title, channel, duration, official=False, **kw):
    return Video(id=vid, title=title, webpage_url=f"https://www.youtube.com/watch?v={vid}",
                 channel=channel, duration_seconds=duration, extractor="Youtube",
                 official_audio=official, **kw)


DTMF = CatalogTrack("DtMF", ("Bad Bunny",), 237)


def test_official_audio_flag_from_description():
    info = {"id": "x", "title": "DtMF", "description": "Provided to YouTube by The Orchard\n\nDtMF"}
    assert video_from_info(info).official_audio
    assert not video_from_info({"id": "x", "title": "DtMF", "description": "Letra"}).official_audio


@pytest.mark.parametrize(("title", "expected"), [
    ("Come Together - Remastered 2009", "Come Together"),
    ("VOGUE (feat. Tame Impala & FKA twigs)", "VOGUE"),
    ("Flower In A Hurricane (feat. SZA) [From GTAVI: Original Score]", "Flower In A Hurricane"),
    ("I Want You (She's So Heavy) [2019 Mix]", "I Want You (She's So Heavy) [2019 Mix]"),
])
def test_clean_title(title, expected):
    assert clean_title(title) == expected


def test_search_query_uses_primary_artist():
    assert search_query(CatalogTrack("BbY WOW (feat. X)", ("KAROL G", "Judeline"), 1)) == "KAROL G BbY WOW"


@pytest.mark.parametrize("video", [
    yt("a", "DtMF", "Jay Almeida", 237, official=True),  # outro artista, mesma duração
    yt("b", "Bad Bunny - DtMF (Live)", "Bad Bunny", 238),  # versão ao vivo
    yt("c", "Bad Bunny - DtMF (Cover)", "Fulano", 237),  # cover
    yt("d", "Bad Bunny - DtMF", "Bad Bunny", 280),  # duração incompatível
    yt("e", "Bad Bunny - Otra Canción", "Bad Bunny", 237),  # outra faixa
    yt("f", "Bad Bunny - DtMF", "Bad Bunny", None),  # sem duração para conferir
])
def test_unreliable_candidates_are_rejected(video):
    assert score(DTMF, video) is None


def test_best_match_prefers_official_audio_from_artist():
    lyric = yt("l", "Bad Bunny - DtMF (Letra)", "iPerol", 241)
    official = yt("o", "DtMF", "Bad Bunny", 238, official=True)
    visualizer = yt("v", "BAD BUNNY - DtMF (Visualizer)", "Bad Bunny", 241)
    assert best_match(DTMF, [lyric, visualizer, official]) is official
    assert best_match(DTMF, [lyric]) is lyric  # aceitável quando não há nada melhor
    assert best_match(DTMF, []) is None


def test_variant_allowed_when_track_itself_is_that_version():
    live = CatalogTrack("DtMF (Live)", ("Bad Bunny",), 240)
    assert score(live, yt("b", "Bad Bunny - DtMF (Live)", "Bad Bunny", 241)) is not None


def collection(*tracks, **kw):
    return CatalogCollection(service="spotify", kind="album", id="1", title="Álbum", url="u",
                             tracks=tracks, owner="Bad Bunny", **kw)


def test_resolve_collection_matches_and_flags_missing():
    found = yt("o", "DtMF", "Bad Bunny", 238, official=True)
    queries, progress = [], []

    async def search(query, limit):
        queries.append(query)
        return [found] if "DtMF" in query else []

    missing = CatalogTrack("Inexistente", ("Bad Bunny",), 200)
    pl = asyncio.run(resolve_collection(collection(DTMF, missing, total=2), search,
                                        lambda d, t: progress.append((d, t))))
    ok, no = pl.entries
    assert (ok.webpage_url, ok.title, ok.channel, ok.file_stem) == (found.webpage_url, "DtMF", "Bad Bunny",
                                                                   "Bad Bunny - DtMF")
    assert unavailable_reason(no) == "sem correspondência no YouTube" and no.file_stem is None
    assert sum("Inexistente" in q for q in queries) == 2  # segunda tentativa com faixas oficiais
    assert sorted(progress) == [(1, 2), (2, 2)]
    assert pl.source_label == "SPOTIFY · ÁLBUM" and pl.title == "Álbum" and pl.entry_count == 2


def test_resolve_collection_raises_when_every_search_fails():
    async def search(query, limit):
        raise NetworkError()

    with pytest.raises(NetworkError):
        asyncio.run(resolve_collection(collection(DTMF), search))


def test_resolve_collection_tolerates_isolated_failures():
    found = yt("o", "DtMF", "Bad Bunny", 238, official=True)

    async def search(query, limit):
        if "Outra" in query:
            raise NetworkError()
        return [found]

    pl = asyncio.run(resolve_collection(collection(DTMF, CatalogTrack("Outra", ("Bad Bunny",), 1)), search))
    assert [unavailable_reason(v) for v in pl.entries] == [None, "sem correspondência no YouTube"]


# --- serviço --------------------------------------------------------------------------------

class FakeReader:
    def read(self, url):
        return collection(DTMF)


class FakeGateway:
    def search(self, query, limit):
        return [yt("o", "DtMF", "Bad Bunny", 238, official=True)]


def test_service_get_catalog_playlist(tmp_path):
    read = []
    svc = AppServices(SettingsService(JsonSettingsRepository(tmp_path / "cfg")), OkDiagnostics(),
                      gateway_factory=lambda tools, cookies: FakeGateway(),
                      downloader_factory=lambda tools, cookies: None, catalog_reader=FakeReader())
    pl = asyncio.run(svc.get_catalog_playlist("https://open.spotify.com/album/x", on_read=read.append))
    assert read[0].title == "Álbum" and pl.entries[0].file_stem == "Bad Bunny - DtMF"


def test_service_without_reader_refuses(tmp_path):
    svc = AppServices(SettingsService(JsonSettingsRepository(tmp_path / "cfg")), OkDiagnostics(),
                      gateway_factory=lambda tools, cookies: None, downloader_factory=lambda t, c: None)
    with pytest.raises(InvalidInputError):
        asyncio.run(svc.get_catalog_playlist("https://open.spotify.com/album/x"))


# --- nome do arquivo ------------------------------------------------------------------------

@pytest.mark.parametrize(("name", "expected"), [
    ("Bad Bunny - DtMF", "Bad Bunny - DtMF"),
    ("AC/DC - Back In Black", "AC⧸DC - Back In Black"),
    ('  Quem? - "Aspas":  ', "Quem？ - ＂Aspas＂："),
    ("", None),
    (None, None),
    ("...", None),
])
def test_safe_stem(name, expected):
    assert safe_stem(name) == expected


def test_downloader_uses_catalog_name(tmp_path):
    out, temp = tmp_path / "out", tmp_path / "temp"
    out.mkdir()
    FakeYDL.behaviour = {}
    dl = downloader(temp)
    from dlprip.domain.jobs import CancelToken
    result = dl.download(f"https://www.youtube.com/watch?v={VID}", out, MP3_320, lambda e: None,
                         CancelToken(), file_stem="Bad Bunny - DtMF")
    assert result.output_path == out / "Bad Bunny - DtMF.mp3"
    assert run(downloader(temp), out).output_path.name == f"Faixa [{VID}].mp3"  # sem nome próprio


def test_queue_passes_file_stem_only_when_set(tmp_path):
    calls = []

    class Recorder:
        def download(self, url, output_dir, profile, progress_callback, cancel_token, **kw):
            calls.append(kw)
            return type("R", (), {"output_path": output_dir / "x.mp3"})()

    async def scenario():
        q = DownloadQueue(Recorder)
        q.enqueue(yt("a", "A", "C", 1, file_stem="Artista - A"), tmp_path, MP3_320)
        q.enqueue(yt("b", "B", "C", 1), tmp_path, MP3_320)
        await q.wait_idle()

    asyncio.run(scenario())
    assert calls == [{"file_stem": "Artista - A"}, {}]
