import asyncio
import threading
from pathlib import Path

import pytest
from yt_dlp.utils import DownloadError, PostProcessingError

from youtube_audio_downloader.application.download_queue import DownloadQueue
from youtube_audio_downloader.domain.errors import (
    ContentUnavailableError,
    ConversionError,
    JobCancelledError,
)
from youtube_audio_downloader.domain.jobs import CancelToken, JobStatus, ProgressEvent
from youtube_audio_downloader.domain.models import MP3_320, Video
from youtube_audio_downloader.infrastructure.ffprobe import AudioProbe
from youtube_audio_downloader.infrastructure.ytdlp.downloader import YtDlpAudioDownloader, unique_stem
from youtube_audio_downloader.infrastructure.ytdlp.options import ToolPaths

VID = "aqz-KE-bpKQ"


class FakeYDL:
    """Simula a API do YoutubeDL usada pelo downloader."""

    behaviour: dict = {}

    def __init__(self, opts):
        self.opts = opts

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def extract_info(self, url, download=False):
        if err := self.behaviour.get("extract_error"):
            raise err
        return {"id": VID, "title": self.behaviour.get("title", "Faixa"), "duration": 10.0, "ext": "m4a"}

    def prepare_filename(self, info):
        return str(Path(self.opts["paths"]["home"]) / f"{info['title']} [{VID}].m4a")

    def process_ie_result(self, info, download=True):
        temp = Path(self.opts["paths"]["temp"])
        (temp / "partial.part").write_bytes(b"...")
        for hook in self.opts["progress_hooks"]:
            hook({"status": "downloading", "downloaded_bytes": 50, "total_bytes": 100, "speed": 10, "eta": 5})
            if cb := self.behaviour.get("during_download"):
                cb()
            hook({"status": "finished"})
        for hook in self.opts["postprocessor_hooks"]:
            hook({"status": "started", "postprocessor": "ExtractAudio"})
        if err := self.behaviour.get("process_error"):
            raise err
        name = self.opts["outtmpl"]["default"].replace("%(ext)s", "mp3").replace("%%", "%")
        out = Path(self.opts["paths"]["home"]) / name
        out.write_bytes(b"ID3")
        return {"requested_downloads": [{"filepath": str(out)}]}


def make_probe(codec="mp3", duration=10.0):
    def probe(path, ffprobe=None):
        return AudioProbe(codec=codec, stream_bitrate=320000, format_bitrate=320000,
                          duration_seconds=duration, sample_rate=48000, channels=2)
    return probe


@pytest.fixture
def env(tmp_path):
    out, temp = tmp_path / "out", tmp_path / "temp"
    out.mkdir()
    FakeYDL.behaviour = {}
    return out, temp


def downloader(temp, probe=None):
    return YtDlpAudioDownloader(ToolPaths(), temp, ydl_factory=FakeYDL, probe=probe or make_probe())


def run(dl, out, token=None, events=None):
    return dl.download(f"https://www.youtube.com/watch?v={VID}", out, MP3_320,
                       (events if events is not None else []).append, token or CancelToken())


# --- downloader ------------------------------------------------------------------------

def test_success_produces_validated_file_and_cleans_temp(env):
    out, temp = env
    events = []
    result = run(downloader(temp), out, events=events)
    assert result.output_path == out / f"Faixa [{VID}].mp3" and result.output_path.exists()
    assert list(temp.iterdir()) == []  # temporários removidos
    phases = [e.phase for e in events]
    assert phases[0] == JobStatus.INSPECTING and JobStatus.DOWNLOADING in phases
    assert phases[-1] == JobStatus.POSTPROCESSING and events[-1].detail == "Validando arquivo"


def test_existing_file_is_not_overwritten(env):
    out, temp = env
    (out / f"Faixa [{VID}].mp3").write_bytes(b"original")
    result = run(downloader(temp), out)
    assert result.output_path.name == f"Faixa [{VID}] (2).mp3"
    assert (out / f"Faixa [{VID}].mp3").read_bytes() == b"original"


def test_percent_in_title_is_escaped(env):
    out, temp = env
    FakeYDL.behaviour = {"title": "100% ao vivo"}
    assert run(downloader(temp), out).output_path.name == f"100% ao vivo [{VID}].mp3"


def test_cancel_during_download(env):  # T-10
    out, temp = env
    token = CancelToken()
    FakeYDL.behaviour = {"during_download": token.cancel}
    with pytest.raises(JobCancelledError):
        run(downloader(temp), out, token=token)
    assert list(out.iterdir()) == [] and list(temp.iterdir()) == []


def test_cancel_before_start(env):
    out, temp = env
    token = CancelToken()
    token.cancel()
    with pytest.raises(JobCancelledError):
        run(downloader(temp), out, token=token)


@pytest.mark.parametrize("probe", [make_probe(codec="aac"), make_probe(duration=4.0), make_probe(duration=0)])
def test_invalid_output_is_removed(env, probe):  # T-09
    out, temp = env
    with pytest.raises(ConversionError):
        run(downloader(temp, probe), out)
    assert list(out.iterdir()) == []


def test_postprocessing_error_becomes_conversion_error(env):
    out, temp = env
    FakeYDL.behaviour = {"process_error": PostProcessingError("ffmpeg exited with code 1")}
    with pytest.raises(ConversionError):
        run(downloader(temp), out)
    assert list(temp.iterdir()) == []


def test_unavailable_video_is_translated(env):
    out, temp = env
    FakeYDL.behaviour = {"extract_error": DownloadError("ERROR: [youtube] x: Video unavailable")}
    with pytest.raises(ContentUnavailableError):
        run(downloader(temp), out)


def test_unique_stem_sequence(tmp_path):
    for name in ("a.mp3", "a (2).mp3"):
        (tmp_path / name).write_bytes(b"")
    assert unique_stem(tmp_path, "a", "mp3") == "a (3)"


# --- fila ------------------------------------------------------------------------------

class ScriptedDownloader:
    """Downloader de teste: comportamento por título do vídeo."""

    def __init__(self, log, gate: threading.Event | None = None):
        self.log, self.gate = log, gate

    def download(self, url, output_dir, profile, progress_callback, cancel_token):
        title = url.rsplit("=", 1)[1]
        self.log.append(title)
        progress_callback(ProgressEvent(JobStatus.INSPECTING))
        progress_callback(ProgressEvent(JobStatus.DOWNLOADING, fraction=0.5))
        if self.gate is not None:
            while not self.gate.wait(0.01):
                cancel_token.raise_if_cancelled()
        cancel_token.raise_if_cancelled()
        if title == "falha":
            raise ContentUnavailableError()
        progress_callback(ProgressEvent(JobStatus.POSTPROCESSING, detail="Validando arquivo"))
        path = output_dir / f"{title}.mp3"
        return type("R", (), {"output_path": path})()


def video(name):
    return Video(id=name, title=name, webpage_url=f"https://www.youtube.com/watch?v={name}")


def test_queue_runs_sequentially_and_isolates_failures(tmp_path):  # RNF-003
    calls, seen = [], []

    async def scenario():
        q = DownloadQueue(lambda: ScriptedDownloader(calls))
        q.add_listener(lambda j: seen.append((j.video.id, j.status)))
        jobs = [q.enqueue(video(n), tmp_path, MP3_320) for n in ("a", "falha", "c")]
        await q.wait_idle()
        return jobs

    jobs = asyncio.run(scenario())
    assert calls == ["a", "falha", "c"]
    assert [j.status for j in jobs] == [JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.COMPLETED]
    assert jobs[1].error == ContentUnavailableError.default_message
    assert jobs[0].output_path == tmp_path / "a.mp3"
    assert ("a", JobStatus.DOWNLOADING) in seen


def test_cancel_pending_job_never_runs(tmp_path):
    calls = []

    async def scenario():
        gate = threading.Event()
        q = DownloadQueue(lambda: ScriptedDownloader(calls, gate))
        first = q.enqueue(video("a"), tmp_path, MP3_320)
        second = q.enqueue(video("b"), tmp_path, MP3_320)
        q.cancel(second.id)
        assert second.status == JobStatus.CANCELLED
        await asyncio.sleep(0.05)
        gate.set()
        await q.wait_idle()
        return first, second

    first, second = asyncio.run(scenario())
    assert calls == ["a"] and first.status == JobStatus.COMPLETED


def test_cancel_running_job(tmp_path):  # T-10
    async def scenario():
        gate = threading.Event()  # nunca liberado: só o cancelamento encerra
        q = DownloadQueue(lambda: ScriptedDownloader([], gate))
        job = q.enqueue(video("a"), tmp_path, MP3_320)
        await asyncio.sleep(0.1)
        assert job.status == JobStatus.DOWNLOADING
        q.cancel(job.id)
        await asyncio.wait_for(q.wait_idle(), 2)
        return job, q

    job, q = asyncio.run(scenario())
    assert job.status == JobStatus.CANCELLED and q.active_count == 0


def test_retry_failed_job(tmp_path):
    async def scenario():
        q = DownloadQueue(lambda: ScriptedDownloader([]))
        failed = q.enqueue(video("falha"), tmp_path, MP3_320)
        await q.wait_idle()
        retried = q.retry(failed.id)
        await q.wait_idle()
        again = q.retry(retried.id)  # falhou de novo → pode repetir
        await q.wait_idle()
        return failed, retried, again

    failed, retried, again = asyncio.run(scenario())
    assert retried is not None and retried.id != failed.id
    assert retried.output_dir == failed.output_dir and retried.profile == failed.profile
    assert again is not None and again.status == JobStatus.FAILED
