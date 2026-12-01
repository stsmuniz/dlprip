import asyncio
import threading

import pytest

from youtube_audio_downloader.application.download_queue import DownloadQueue
from youtube_audio_downloader.application.services import AppServices, SettingsService
from youtube_audio_downloader.domain.errors import (
    InvalidInputError,
    MultipleItemsError,
)
from youtube_audio_downloader.domain.jobs import DownloadJob, JobStatus, batch_progress
from youtube_audio_downloader.domain.models import MP3_320, Playlist, Video, unavailable_reason
from youtube_audio_downloader.infrastructure.diagnostics import DependencyReport
from youtube_audio_downloader.infrastructure.settings_repository import JsonSettingsRepository
from youtube_audio_downloader.infrastructure.ytdlp.gateway import YtDlpGateway, ensure_single_media
from youtube_audio_downloader.infrastructure.ytdlp.options import ToolPaths
from youtube_audio_downloader.ui.updates import CoalescedUpdate

from .test_m2_downloader_queue import ScriptedDownloader


def video(name, **kw):
    return Video(id=name, title=kw.pop("title", name), webpage_url=f"https://www.youtube.com/watch?v={name}",
                 extractor="Youtube", **kw)


# --- disponibilidade (T-04) --------------------------------------------------------------

@pytest.mark.parametrize(("kw", "reason"), [
    ({}, None),
    ({"availability": "public"}, None),
    ({"availability": "unlisted"}, None),
    ({"availability": "private"}, "privado"),
    ({"availability": "needs_auth"}, "requer login"),
    ({"availability": "premium_only"}, "exclusivo Premium"),
    ({"title": "[Private video]"}, "privado"),
    ({"title": "[Deleted video]"}, "removido"),
    ({"is_live": True}, "ao vivo"),
])
def test_unavailable_reason(kw, reason):
    assert unavailable_reason(video("x", **kw)) == reason


def test_playlist_counts():
    pl = Playlist(id="p", title="t", webpage_url="u", entry_count=5,
                  entries=(video("a"), video("b", availability="private"), video("c")))
    assert pl.unavailable_count == 1 and pl.hidden_count == 2
    assert Playlist(id="p", title="t", webpage_url="u", entry_count=900, truncated=True,
                    entries=(video("a"),)).hidden_count == 0


# --- gateway.get_playlist -------------------------------------------------------------------

def flat(vid, **kw):
    return {"_type": "url", "ie_key": "Youtube", "id": vid, "title": vid,
            "url": f"https://www.youtube.com/watch?v={vid}", "duration": 60, "channel": "C", **kw}


def gateway_returning(info, monkeypatch):
    gw = YtDlpGateway(ToolPaths())
    seen = {}

    def fake(url, extra=None):
        seen["extra"] = extra
        return info

    monkeypatch.setattr(gw, "_extract", fake)
    return gw, seen


def test_get_playlist_maps_entries_and_flags_unavailable(monkeypatch):  # T-04
    info = {"_type": "playlist", "id": "PL1", "title": "Minha lista", "channel": "Canal",
            "playlist_count": 5,
            "entries": [flat("a"), flat("b", title="[Private video]", duration=None), None, flat("d")]}
    gw, seen = gateway_returning(info, monkeypatch)
    pl = gw.get_playlist("https://www.youtube.com/playlist?list=PL1")
    assert seen["extra"]["noplaylist"] is False and seen["extra"]["extract_flat"] == "in_playlist"
    assert (pl.title, pl.channel, pl.entry_count, len(pl.entries)) == ("Minha lista", "Canal", 5, 4)
    assert [unavailable_reason(v) for v in pl.entries] == [None, "privado", "indisponível", None]
    assert pl.hidden_count == 1 and not pl.truncated


def test_get_playlist_marks_truncation(monkeypatch):
    info = {"_type": "playlist", "id": "PL", "title": "t", "playlist_count": 900,
            "entries": [flat(f"v{i}") for i in range(3)]}
    gw, _ = gateway_returning(info, monkeypatch)
    assert gw.get_playlist("u", limit=3).truncated


def test_get_playlist_rejects_single_video(monkeypatch):
    gw, _ = gateway_returning({"id": "x", "title": "um vídeo"}, monkeypatch)
    with pytest.raises(InvalidInputError, match="não é uma playlist"):
        gw.get_playlist("u")


def test_collections_raise_multiple_items_error():
    with pytest.raises(MultipleItemsError):
        ensure_single_media({"_type": "playlist", "entries": [{"id": "a"}, {"id": "b"}]})


# --- progresso agregado (§12.3) -------------------------------------------------------------

def _job(status, progress=None):
    j = DownloadJob(video=video("x"), output_dir=__import__("pathlib").Path("."), profile=MP3_320)
    j.status, j.progress = status, progress
    return j


def test_batch_progress_counts_finished_and_current_transfer():
    jobs = [_job(JobStatus.COMPLETED), _job(JobStatus.FAILED), _job(JobStatus.DOWNLOADING, 0.5),
            _job(JobStatus.PENDING)]
    prog = batch_progress(jobs)
    assert (prog.completed, prog.failed, prog.pending, prog.finished) == (1, 1, 1, 2)
    assert prog.fraction == pytest.approx(2.5 / 4)
    assert prog.active is jobs[2] and not prog.is_done


def test_batch_progress_ignores_postprocessing_fraction():
    prog = batch_progress([_job(JobStatus.POSTPROCESSING, 0.9), _job(JobStatus.PENDING)])
    assert prog.fraction == 0.0  # fase de conversão não vira percentual de transferência


def test_batch_progress_done():
    prog = batch_progress([_job(JobStatus.COMPLETED), _job(JobStatus.CANCELLED)])
    assert prog.is_done and prog.fraction == 1.0


# --- fila em lote -----------------------------------------------------------------------

def test_batch_runs_every_item_and_isolates_failure(tmp_path):  # RNF-003
    calls = []

    async def scenario():
        q = DownloadQueue(lambda: ScriptedDownloader(calls))
        batch = q.enqueue_batch("Lista", [video("a"), video("falha"), video("c")], tmp_path, MP3_320)
        await q.wait_idle()
        return q, batch

    q, batch = asyncio.run(scenario())
    jobs = q.batch_jobs(batch.id)
    assert calls == ["a", "falha", "c"]
    assert [j.status for j in jobs] == [JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.COMPLETED]
    assert all(j.batch_id == batch.id for j in jobs)


def test_cancel_batch_keeps_completed_and_stops_the_rest(tmp_path):
    async def scenario():
        gate = threading.Event()
        released = {"first": False}

        class FirstFreeThenBlock(ScriptedDownloader):
            def download(self, url, output_dir, profile, cb, token):
                if not released["first"]:
                    released["first"] = True
                    return ScriptedDownloader([]).download(url, output_dir, profile, cb, token)
                return super().download(url, output_dir, profile, cb, token)

        q = DownloadQueue(lambda: FirstFreeThenBlock([], gate))
        batch = q.enqueue_batch("Lista", [video("a"), video("b"), video("c")], tmp_path, MP3_320)
        for _ in range(100):
            if q.batch_jobs(batch.id)[1].status == JobStatus.DOWNLOADING:
                break
            await asyncio.sleep(0.02)
        q.cancel_batch(batch.id)
        await asyncio.wait_for(q.wait_idle(), 2)
        return q, batch

    q, batch = asyncio.run(scenario())
    assert [j.status for j in q.batch_jobs(batch.id)] == [
        JobStatus.COMPLETED, JobStatus.CANCELLED, JobStatus.CANCELLED]


def test_retry_replaces_job_inside_batch(tmp_path):
    async def scenario():
        q = DownloadQueue(lambda: ScriptedDownloader([]))
        batch = q.enqueue_batch("Lista", [video("falha"), video("b")], tmp_path, MP3_320)
        await q.wait_idle()
        old = q.batch_jobs(batch.id)[0]
        new = q.retry(old.id)
        await q.wait_idle()
        return q, batch, old, new

    q, batch, old, new = asyncio.run(scenario())
    assert batch.job_ids[0] == new.id != old.id and new.batch_id == batch.id
    assert len(q.batch_jobs(batch.id)) == 2


# --- serviço: start_batch -------------------------------------------------------------------

class OkDiagnostics:
    def inspect(self):
        return DependencyReport(items=[])


def services(tmp_path, calls):
    return AppServices(SettingsService(JsonSettingsRepository(tmp_path / "cfg")), OkDiagnostics(),
                       gateway_factory=lambda tools, cookies: None,
                       downloader_factory=lambda tools, cookies: ScriptedDownloader(calls))


def test_start_batch_skips_unavailable_and_duplicates(tmp_path):
    calls = []

    async def scenario():
        svc = services(tmp_path, calls)
        batch = await svc.start_batch(
            "Lista", [video("a"), video("p", availability="private"), video("a"), video("b")],
            tmp_path, MP3_320)
        await svc.queue.wait_idle()
        return batch

    batch = asyncio.run(scenario())
    assert len(batch.job_ids) == 2 and calls == ["a", "b"]


def test_start_batch_without_available_items_fails(tmp_path):
    async def scenario():
        await services(tmp_path, []).start_batch(
            "Lista", [video("p", availability="private")], tmp_path, MP3_320)

    with pytest.raises(InvalidInputError, match="Nenhum item disponível"):
        asyncio.run(scenario())


def test_start_batch_requires_valid_folder(tmp_path):
    from youtube_audio_downloader.domain.errors import FileSystemError

    async def scenario():
        await services(tmp_path, []).start_batch("Lista", [video("a")], "relativo", MP3_320)

    with pytest.raises(FileSystemError):
        asyncio.run(scenario())


# --- atualização agrupada da UI ------------------------------------------------------------

def test_coalesced_update_runs_once_per_loop_cycle():
    calls = []

    async def scenario():
        c = CoalescedUpdate(lambda: calls.append(1))
        for _ in range(500):
            c.request()
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        c.request()
        await asyncio.sleep(0)

    asyncio.run(scenario())
    assert calls == [1, 1]


def test_coalesced_update_outside_loop_flushes_immediately():
    calls = []
    CoalescedUpdate(lambda: calls.append(1)).request()
    assert calls == [1]


# --- linha da playlist ------------------------------------------------------------------------

def _row(v):
    from types import SimpleNamespace

    import flet as ft

    from youtube_audio_downloader.ui.theme import DARK
    from youtube_audio_downloader.ui.views.playlist_view import PlaylistRow

    async def preview(_v):
        return None

    row = PlaylistRow(SimpleNamespace(palette=DARK), 1, v, lambda: None, preview)
    thumb_stack = row.control.content.controls[2].content
    has_play = any(isinstance(layer.content, ft.IconButton) for layer in thumb_stack.controls)
    return row, has_play


def test_unavailable_row_cannot_be_selected_nor_previewed():  # T-04
    row, has_play = _row(video("p", title="[Private video]"))
    assert row.checkbox.disabled and not has_play
    row.checkbox.value = True
    assert not row.selected  # mesmo marcado à força, não entra na seleção


def test_available_row_has_thumbnail_play_and_starts_unselected():
    row, has_play = _row(video("a", thumbnail_url="https://i/x.jpg"))
    assert has_play and not row.checkbox.disabled and not row.selected
