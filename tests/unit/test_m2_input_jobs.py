import pytest

from youtube_audio_downloader.domain.errors import InvalidInputError
from youtube_audio_downloader.domain.input import InputKind, classify_input
from youtube_audio_downloader.domain.jobs import (
    DownloadJob,
    InvalidTransitionError,
    JobStatus,
    ProgressEvent,
)
from youtube_audio_downloader.domain.models import MP3_320, Video
from youtube_audio_downloader.ui import format as fmt

VID = "aqz-KE-bpKQ"


# --- classificação da entrada (RF-002) -----------------------------------------------

@pytest.mark.parametrize("raw", [
    f"https://www.youtube.com/watch?v={VID}",
    f"https://youtube.com/watch?v={VID}&t=42s&si=xyz",
    f"youtube.com/watch?v={VID}",
    f"www.youtube.com/watch?v={VID}",
    f"https://m.youtube.com/watch?v={VID}",
    f"https://music.youtube.com/watch?v={VID}",
    f"https://youtu.be/{VID}?si=abc",
    f"https://www.youtube.com/shorts/{VID}",
    f"https://www.youtube.com/live/{VID}",
    f"https://www.youtube.com/embed/{VID}",
    f"  https://youtu.be/{VID}  ",
])
def test_video_urls_are_canonicalized(raw):
    c = classify_input(raw)
    assert c.kind == InputKind.VIDEO
    assert c.value == f"https://www.youtube.com/watch?v={VID}"
    assert c.video_id == VID and c.playlist_id is None


def test_video_with_list_keeps_playlist_hint():
    c = classify_input(f"https://www.youtube.com/watch?v={VID}&list=PLabc123")
    assert c.kind == InputKind.VIDEO and c.playlist_id == "PLabc123"
    assert "list=" not in c.value


@pytest.mark.parametrize(("raw", "expected"), [
    ("https://vimeo.com/76979871", "https://vimeo.com/76979871"),
    ("soundcloud.com/artista/faixa", "https://soundcloud.com/artista/faixa"),
    ("https://archive.org/details/BigBuckBunny_124", "https://archive.org/details/BigBuckBunny_124"),
    ("https://example.com/media/audio.mp3?x=1", "https://example.com/media/audio.mp3?x=1"),
])
def test_other_sites_go_to_ytdlp_as_is(raw, expected):
    c = classify_input(raw)
    assert c.kind == InputKind.VIDEO and not c.is_youtube
    assert c.value == expected and c.video_id is None


def test_youtube_urls_are_flagged():
    assert classify_input(f"https://youtu.be/{VID}").is_youtube


def test_playlist_url():
    c = classify_input("https://www.youtube.com/playlist?list=PLabc123")
    assert c.kind == InputKind.PLAYLIST
    assert c.value == "https://www.youtube.com/playlist?list=PLabc123"


@pytest.mark.parametrize("raw", ["lofi beats", "  muitos   espaços  aqui ", "AC/DC ao vivo"])
def test_search_terms_are_normalized(raw):
    c = classify_input(raw)
    assert c.kind == InputKind.SEARCH
    assert c.value == " ".join(raw.split())


@pytest.mark.parametrize(("raw", "fragment"), [
    ("", "Digite"),                                             # T-01
    ("   ", "Digite"),
    ("ftp://exemplo.com/audio.mp3", "http"),                    # T-03
    ("https://", "inválido"),
    ("https://www.youtube.com/watch?v=curto", "incompleto"),
    ("https://www.youtube.com/watch?list=PL1", "v="),
    ("https://www.youtube.com/playlist", "list="),
    ("https://www.youtube.com/@canal", "não suportado"),
    ("https://youtu.be/", "sem identificador"),
    ("https://www.youtube.com/watch?v=aqz-KE-bpKQ extra", "espaços"),
])
def test_invalid_inputs(raw, fragment):
    with pytest.raises(InvalidInputError, match=fragment):
        classify_input(raw)


# --- transições de job (RF-015) ------------------------------------------------------

def _job():
    return DownloadJob(video=Video(id=VID, title="t", webpage_url="u"), output_dir=__import__("pathlib").Path("."),
                       profile=MP3_320)


def test_happy_path_transitions():
    job = _job()
    for status in (JobStatus.INSPECTING, JobStatus.DOWNLOADING, JobStatus.POSTPROCESSING, JobStatus.COMPLETED):
        job.transition(status)
    assert job.is_terminal


def test_cannot_complete_without_postprocessing():
    job = _job()
    job.transition(JobStatus.DOWNLOADING)
    with pytest.raises(InvalidTransitionError):
        job.transition(JobStatus.COMPLETED)


def test_cannot_go_backwards_or_leave_terminal():
    job = _job()
    job.transition(JobStatus.POSTPROCESSING)
    with pytest.raises(InvalidTransitionError):
        job.transition(JobStatus.DOWNLOADING)
    job.transition(JobStatus.CANCELLED)
    with pytest.raises(InvalidTransitionError):
        job.transition(JobStatus.PENDING)


def test_progress_event_moves_phase_and_resets_metrics():
    job = _job()
    job.apply(ProgressEvent(JobStatus.DOWNLOADING, fraction=0.5, speed_bps=1000, eta_seconds=3))
    assert (job.status, job.progress, job.speed_bps) == (JobStatus.DOWNLOADING, 0.5, 1000)
    job.apply(ProgressEvent(JobStatus.POSTPROCESSING, detail="Convertendo"))
    assert job.progress is None and job.speed_bps is None and job.phase_detail == "Convertendo"


def test_events_after_terminal_are_ignored():
    job = _job()
    job.transition(JobStatus.CANCELLED)
    job.apply(ProgressEvent(JobStatus.DOWNLOADING, fraction=0.9))
    assert job.status == JobStatus.CANCELLED and job.progress is None


# --- formatação ----------------------------------------------------------------------

def test_formatting():
    assert fmt.duration(635) == "10:35"
    assert fmt.duration(3725) == "1:02:05"
    assert fmt.duration(None) == "—"
    assert fmt.size(512) == "512 B"
    assert fmt.size(25.4 * 1024 * 1024) == "25,4 MB"
    assert fmt.speed(2 * 1024 * 1024) == "2,0 MB/s"
    assert fmt.percent(0.456) == "46%"
