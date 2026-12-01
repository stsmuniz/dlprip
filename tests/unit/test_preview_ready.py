"""Preview só é entregue ao player quando a URL de mídia responde 2xx."""

import pytest

from youtube_audio_downloader.domain.errors import PreviewError
from youtube_audio_downloader.infrastructure.ytdlp.gateway import PREVIEW_NOT_READY_MESSAGE, YtDlpGateway
from youtube_audio_downloader.infrastructure.ytdlp.options import ToolPaths

URL = "https://rr1.googlevideo.com/videoplayback?expire=1&sig=x"


def gateway(statuses, timeout=12.0):
    seq = iter(statuses)
    calls, sleeps = [], []

    def status(url, headers):
        calls.append(headers.get("User-Agent"))
        return next(seq)

    gw = YtDlpGateway(ToolPaths(), media_status=status, sleep=sleeps.append, ready_timeout=timeout)
    return gw, calls, sleeps


def test_ready_immediately():
    gw, calls, sleeps = gateway([206])
    gw._wait_until_playable(URL, {"User-Agent": "UA"})
    assert calls == ["UA"] and sleeps == []


def test_waits_through_initial_403():
    gw, calls, sleeps = gateway([403, 403, 403, 206])
    gw._wait_until_playable(URL, {})
    assert len(calls) == 4 and len(sleeps) == 3


def test_network_error_is_retried():
    gw, calls, _ = gateway([None, 200])
    gw._wait_until_playable(URL, {})
    assert len(calls) == 2


def test_non_retryable_status_fails_fast():
    gw, calls, _ = gateway([404, 206])
    with pytest.raises(PreviewError, match="404"):
        gw._wait_until_playable(URL, {})
    assert len(calls) == 1


def test_gives_up_after_timeout():
    gw, _, _ = gateway([403] * 1000, timeout=0.0)
    with pytest.raises(PreviewError) as exc:
        gw._wait_until_playable(URL, {})
    assert exc.value.user_message == PREVIEW_NOT_READY_MESSAGE


def test_non_http_protocols_are_not_probed():
    gw, calls, _ = gateway([])
    gw._wait_until_playable("rtmp://host/stream", {})
    assert calls == []
