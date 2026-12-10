"""M6 — robustez: yt-dlp desatualizado, temporários órfãos, log de exceções, encerramento."""

import asyncio
import logging
import os
import re
import time
import tomllib
from datetime import date
from pathlib import Path

import pytest

from dlprip.application.download_queue import DownloadQueue
from dlprip.config.defaults import APP_VERSION
from dlprip.domain.jobs import JobStatus
from dlprip.domain.models import MP3_320
from dlprip.infrastructure.diagnostics import DependencyDiagnostics, ytdlp_age_days
from dlprip.infrastructure.filesystem import cleanup_stale_temp
from dlprip.infrastructure.logging_setup import RedactingFilter
from dlprip.selftest import Report, _check_ffmpeg

from .test_m2_downloader_queue import ScriptedDownloader, video
from .test_m0_core import _diag, ALL_PKGS


# Regex oficial do SemVer 2.0.0 (https://semver.org), sem metadados de build (+...).
SEMVER = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?$"
)


@pytest.mark.parametrize(("version", "ok"), [
    ("1.0.0", True), ("1.2.3-rc.1", True), ("2.0.0-beta", True),
    ("1.0.0rc1", False), ("1.0", False), ("01.0.0", False), ("1.0.0-rc.01", False),
])
def test_semver_pattern(version, ok):
    assert bool(SEMVER.match(version)) is ok


def test_app_version_is_semver():
    assert SEMVER.match(APP_VERSION), APP_VERSION


def test_version_matches_pyproject():
    root = Path(__file__).resolve().parents[2]
    data = tomllib.loads((root / "pyproject.toml").read_text("utf-8"))
    assert data["project"]["version"] == APP_VERSION


# --- yt-dlp desatualizado (RNF-007) ------------------------------------------------------------

def test_ytdlp_age_days():
    assert ytdlp_age_days("2026.11.23", date(2026, 12, 1)) == 8
    assert ytdlp_age_days("2026.11.23.233040", date(2026, 12, 1)) == 8
    assert ytdlp_age_days("nightly", date(2026, 12, 1)) is None


def _diag_with(version, today):
    d = _diag({"ffmpeg": "", "ffprobe": "", "node": ""}, {**ALL_PKGS, "yt-dlp": version})
    d._today = today
    return d.inspect()


def test_recent_ytdlp_has_no_warning():
    item = _diag_with("2026.11.23", date(2026, 12, 1)).get("yt-dlp")
    assert item.available and not item.warning


def test_old_ytdlp_warns_but_stays_usable():
    report = _diag_with("2026.01.10", date(2026, 12, 1))
    item = report.get("yt-dlp")
    assert item.available and item.warning and "dias" in item.detail
    assert report.ok  # aviso não bloqueia


# --- temporários órfãos ---------------------------------------------------------------------

def test_cleanup_removes_only_old_job_dirs(tmp_path):
    old, fresh = tmp_path / "old", tmp_path / "fresh"
    for d in (old, fresh):
        d.mkdir()
        (d / "parte.part").write_bytes(b"x")
    past = time.time() - 24 * 3600
    os.utime(old, (past, past))
    assert cleanup_stale_temp(tmp_path, older_than_hours=12) == 1
    assert not old.exists() and fresh.exists()
    assert cleanup_stale_temp(tmp_path / "nao-existe") == 0


# --- logs ------------------------------------------------------------------------------------

def test_tracebacks_are_redacted():
    try:
        raise RuntimeError("falhou em https://rr1.googlevideo.com/videoplayback?sig=SEGREDO")
    except RuntimeError:
        record = logging.LogRecord("dlprip", logging.ERROR, __file__, 1, "erro não tratado", None,
                                   exc_info=__import__("sys").exc_info())
    RedactingFilter().filter(record)
    assert "SEGREDO" not in record.msg and "Traceback" in record.msg
    assert record.exc_info is None


# --- encerramento: cancelar tudo ---------------------------------------------------------------

def test_cancel_all_stops_running_and_pending(tmp_path):
    import threading

    async def scenario():
        gate = threading.Event()
        q = DownloadQueue(lambda: ScriptedDownloader([], gate))
        jobs = [q.enqueue(video(n), tmp_path, MP3_320) for n in ("a", "b", "c")]
        await asyncio.sleep(0.1)
        n = q.cancel_all()
        await asyncio.wait_for(q.wait_idle(), 2)
        return n, jobs, q

    n, jobs, q = asyncio.run(scenario())
    assert n == 3 and all(j.status == JobStatus.CANCELLED for j in jobs) and q.active_count == 0


# --- autoteste ---------------------------------------------------------------------------------

def test_selftest_report_verdict():
    r = Report()
    r.check("a", True)
    r.check("b", False, "motivo")
    text = r.text()
    assert "[FALHA] b: motivo" in text and text.endswith("AUTOTESTE FALHOU (1)")


def test_selftest_without_ffmpeg_fails_clearly():
    r = Report()
    _check_ffmpeg(r, None, None)
    assert r.failures == 1 and "FFmpeg não encontrado" in r.text()


def test_selftest_real_ffmpeg_conversion():
    """Conversão real (áudio sintético, sem rede) se o FFmpeg estiver instalado."""
    diag = DependencyDiagnostics().inspect()
    ff, fp = diag.get("ffmpeg"), diag.get("ffprobe")
    if not (ff.available and fp.available):
        import pytest
        pytest.skip("FFmpeg não instalado")
    r = Report()
    _check_ffmpeg(r, ff.path, fp.path)
    assert r.failures == 0, r.text()
    assert re.search(r"codec=mp3 3\d\d kbps", r.text())
