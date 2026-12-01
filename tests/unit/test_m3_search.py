import asyncio

import pytest

from youtube_audio_downloader.application.search import MAX_SEARCH_RESULTS, SearchSession
from youtube_audio_downloader.domain.errors import InvalidInputError
from youtube_audio_downloader.domain.models import Video
from youtube_audio_downloader.infrastructure.ytdlp.gateway import YtDlpGateway, pick_thumbnail, video_from_info
from youtube_audio_downloader.infrastructure.ytdlp.options import ToolPaths
from youtube_audio_downloader.ui import format as fmt


def vids(n, start=0):
    return [Video(id=f"v{i}", title=f"t{i}", webpage_url=f"u{i}", extractor="Youtube")
            for i in range(start, start + n)]


class FakeSearch:
    def __init__(self, total):
        self.total = total
        self.calls = []

    async def __call__(self, query, limit):
        self.calls.append((query, limit))
        return vids(min(limit, self.total))


def run(coro):
    return asyncio.run(coro)


# --- sessão de pesquisa (RF-005) -------------------------------------------------------

def test_first_page_and_load_more_without_duplicates():
    search = FakeSearch(total=100)
    s = SearchSession(search, "  lofi   beats ", page_size=12)
    first = run(s.load_more())
    second = run(s.load_more())
    assert s.query == "lofi beats"
    assert [v.id for v in first] == [f"v{i}" for i in range(12)]
    assert [v.id for v in second] == [f"v{i}" for i in range(12, 24)]
    assert search.calls == [("lofi beats", 12), ("lofi beats", 24)]
    assert len(s.results) == 24 and s.can_load_more


def test_exhausted_when_source_returns_fewer_than_requested():
    s = SearchSession(FakeSearch(total=15), "q", page_size=12)
    run(s.load_more())
    run(s.load_more())
    assert len(s.results) == 15 and not s.can_load_more
    assert run(s.load_more()) == []


def test_empty_search_is_exhausted():  # T-05
    s = SearchSession(FakeSearch(total=0), "q", page_size=12)
    assert run(s.load_more()) == [] and not s.can_load_more


def test_no_new_items_stops_paging():
    async def same(query, limit):
        return vids(5)

    s = SearchSession(same, "q", page_size=5)
    run(s.load_more())
    assert s.can_load_more
    run(s.load_more())
    assert not s.can_load_more


def test_results_are_capped():
    s = SearchSession(FakeSearch(total=10_000), "q", page_size=48)
    while s.can_load_more:
        run(s.load_more())
    assert len(s.results) == MAX_SEARCH_RESULTS


# --- gateway.search ----------------------------------------------------------------------

FLAT_ENTRY = {
    "_type": "url", "ie_key": "Youtube", "id": "WhWc3b3KhnY", "title": "Spring",
    "url": "https://www.youtube.com/watch?v=WhWc3b3KhnY", "duration": 465.0,
    "channel": "Blender Studio", "view_count": 11022123, "live_status": None,
    "thumbnails": [{"url": "https://i/hq720_small.jpg", "width": 360},
                   {"url": "https://i/hq720_big.jpg", "width": 720}],
}


def test_search_maps_flat_entries(monkeypatch):
    gw = YtDlpGateway(ToolPaths())
    seen = {}

    def fake_extract(url, extra=None):
        seen["url"], seen["extra"] = url, extra
        return {"entries": [FLAT_ENTRY, None, {"title": "sem id"}]}

    monkeypatch.setattr(gw, "_extract", fake_extract)
    result = gw.search("  blender   open movie ", 12)
    assert seen["url"] == "ytsearch12:blender open movie"
    assert seen["extra"]["extract_flat"] is True
    assert len(result) == 1
    v = result[0]
    assert (v.id, v.title, v.channel, v.duration_seconds, v.view_count) == (
        "WhWc3b3KhnY", "Spring", "Blender Studio", 465, 11022123)
    assert v.webpage_url == FLAT_ENTRY["url"] and v.extractor == "Youtube"
    assert v.thumbnail_url == "https://i/hq720_small.jpg"  # miniatura leve para o cartão
    assert not v.is_live


def test_search_rejects_empty_query():
    with pytest.raises(InvalidInputError):
        YtDlpGateway(ToolPaths()).search("   ", 12)


def test_live_entries_are_flagged():
    v = video_from_info({**FLAT_ENTRY, "live_status": "is_live"})
    assert v.is_live


def test_pick_thumbnail_defaults_to_largest():
    assert pick_thumbnail(FLAT_ENTRY) == "https://i/hq720_big.jpg"
    assert pick_thumbnail({"thumbnail": "x"}) == "x"
    assert pick_thumbnail({}) is None


# --- formatação ------------------------------------------------------------------------

@pytest.mark.parametrize(("count", "text"), [
    (None, ""), (1, "1 visualização"), (950, "950 visualizações"),
    (1_500, "1,5 mil visualizações"), (25_000, "25 mil visualizações"),
    (11_022_123, "11 mi visualizações"), (2_300_000_000, "2,3 bi visualizações"),
])
def test_views_format(count, text):
    assert fmt.views(count) == text
