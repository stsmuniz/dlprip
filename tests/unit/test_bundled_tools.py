"""Ferramentas incluídas no app (FFmpeg, ffprobe, Deno): localização, prioridade e uso no yt-dlp."""

import sys

import pytest

from dlprip.config import defaults
from dlprip.infrastructure import diagnostics
from dlprip.infrastructure.diagnostics import (
    BUNDLED_DETAIL,
    DependencyDiagnostics,
    DependencyReport,
    DependencyStatus,
    find_tool,
    is_bundled,
)
from dlprip.infrastructure.ytdlp.options import ToolPaths, base_options

EXE = ".exe" if sys.platform == "win32" else ""


@pytest.fixture
def tools(tmp_path, monkeypatch):
    folder = tmp_path / "tools"
    folder.mkdir()
    for name in ("ffmpeg", "ffprobe", "deno"):
        (folder / f"{name}.exe").write_bytes(b"")
    monkeypatch.setenv("DLPRIP_TOOLS_DIR", str(folder))
    return folder


def test_env_override_points_to_existing_folder(tools):
    assert defaults.bundled_tools_dir() == tools


def test_missing_folder_means_no_bundled_tools(tmp_path, monkeypatch):
    monkeypatch.setenv("DLPRIP_TOOLS_DIR", str(tmp_path / "nao-existe"))
    assert defaults.bundled_tools_dir() is None


def test_frozen_app_looks_next_to_the_executable(tmp_path, monkeypatch):
    monkeypatch.delenv("DLPRIP_TOOLS_DIR", raising=False)
    (tmp_path / "tools").mkdir()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "DLPRIP.exe"))
    assert defaults.bundled_tools_dir() == (tmp_path / "tools").resolve()


def test_bundled_tool_wins_over_path(tools, monkeypatch):
    monkeypatch.setattr(diagnostics, "which_with_fresh_path", lambda name: f"/usr/bin/{name}")
    assert find_tool("ffmpeg") == str(tools / "ffmpeg.exe")
    assert find_tool("node") == "/usr/bin/node"  # não incluído: cai no PATH


def test_without_bundled_folder_uses_path(tmp_path, monkeypatch):
    monkeypatch.setenv("DLPRIP_TOOLS_DIR", str(tmp_path / "nao-existe"))
    monkeypatch.setattr(diagnostics, "which_with_fresh_path", lambda name: f"/usr/bin/{name}")
    assert find_tool("ffmpeg") == "/usr/bin/ffmpeg"


def test_is_bundled(tools):
    assert is_bundled(str(tools / "deno.exe"))
    assert not is_bundled("/usr/bin/deno")
    assert not is_bundled(None)


def test_diagnostics_marks_bundled_tools(tools):
    outputs = {"ffmpeg": "ffmpeg version 9.1 Copyright", "ffprobe": "ffprobe version 9.1 Copyright",
               "deno": "deno 2.9.8 (stable)"}
    diag = DependencyDiagnostics(
        run_version=lambda path, args: outputs.get(path.rsplit("\\", 1)[-1].rsplit("/", 1)[-1]
                                                   .removesuffix(".exe")),
        package_version=lambda name: "1.0",
    )
    r = diag.inspect()
    assert r.js_runtime == "deno"
    for name in ("ffmpeg", "ffprobe", "runtime JS"):
        assert r.get(name).detail == BUNDLED_DETAIL, name
        assert is_bundled(r.get(name).path)


def test_js_runtime_path_is_passed_to_ytdlp():
    report = DependencyReport(items=[
        DependencyStatus(name="runtime JS", available=True, required=True,
                         version="deno 2.9.8", path=r"C:\DLPRIP\tools\deno.exe"),
    ], js_runtime="deno")
    tools = ToolPaths.from_report(report)
    assert tools.js_runtime_path == r"C:\DLPRIP\tools\deno.exe"
    assert base_options(tools)["js_runtimes"] == {"deno": {"path": r"C:\DLPRIP\tools\deno.exe"}}


def test_js_runtime_without_path_keeps_default_lookup():
    assert base_options(ToolPaths(js_runtime="node"))["js_runtimes"] == {"node": {}}
