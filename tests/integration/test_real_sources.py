"""Integração com fontes reais (rede). Somente conteúdo de licença livre (Blender, CC-BY) — §5.

Executar:  uv run pytest -m integration
"""

from pathlib import Path

import pytest

from youtube_audio_downloader.domain.errors import ContentUnavailableError
from youtube_audio_downloader.domain.jobs import CancelToken, JobStatus
from youtube_audio_downloader.domain.models import MP3_320, MP3_VBR_HIGH
from youtube_audio_downloader.infrastructure.diagnostics import DependencyDiagnostics
from youtube_audio_downloader.infrastructure.ytdlp.downloader import YtDlpAudioDownloader
from youtube_audio_downloader.infrastructure.ytdlp.gateway import YtDlpGateway
from youtube_audio_downloader.infrastructure.ytdlp.options import ToolPaths

pytestmark = pytest.mark.integration

BIG_BUCK_BUNNY = "https://www.youtube.com/watch?v=aqz-KE-bpKQ"
DAILY_DWEEBS = "https://www.youtube.com/watch?v=apiu3pTIwuY"  # 61 s
OPEN_MOVIES = "https://www.youtube.com/playlist?list=PLav47HAVZMjnTFVZL-aImCQIC0uLZtNCz"


@pytest.fixture(scope="module")
def tools():
    report = DependencyDiagnostics().inspect()
    if not report.ok:
        pytest.skip("dependências ausentes: execute yad-diagnostics")
    return ToolPaths.from_report(report)


def test_metadata(tools):
    v = YtDlpGateway(tools).get_video(BIG_BUCK_BUNNY)
    assert v.id == "aqz-KE-bpKQ" and v.channel and v.duration_seconds > 600 and v.thumbnail_url


def test_search(tools):
    results = YtDlpGateway(tools).search("blender open movie", 6)
    assert len(results) == 6 and all(r.id and r.webpage_url for r in results)


def test_playlist(tools):
    pl = YtDlpGateway(tools).get_playlist(OPEN_MOVIES)
    assert pl.title and len(pl.entries) >= 10 and pl.unavailable_count == 0


def test_preview_source_is_playable(tools):
    src = YtDlpGateway(tools).get_preview_source(BIG_BUCK_BUNNY)
    assert src.media_url.startswith("https://") and src.selected_format


def test_unavailable_video(tools):
    with pytest.raises(ContentUnavailableError):
        YtDlpGateway(tools).get_video("https://www.youtube.com/watch?v=zzzzzzzzzz0")


@pytest.mark.parametrize("profile", [MP3_320, MP3_VBR_HIGH], ids=["mp3_320", "mp3_vbr"])
def test_download_and_validate(tools, tmp_path, profile):
    events = []
    result = YtDlpAudioDownloader(tools, tmp_path / "tmp").download(
        DAILY_DWEEBS, tmp_path / "out", profile, events.append, CancelToken())
    assert result.output_path.suffix == ".mp3" and result.probe.codec == "mp3"
    assert abs(result.probe.duration_seconds - 61) < 3
    if profile is MP3_320:
        assert 315_000 <= result.probe.stream_bitrate <= 325_000
    assert JobStatus.DOWNLOADING in {e.phase for e in events}
    assert not any((tmp_path / "tmp").iterdir())  # temporários limpos
