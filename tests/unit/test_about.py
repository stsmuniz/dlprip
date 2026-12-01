"""Seção “Sobre”: versões exibidas, links de licença e pasta de licenças incluídas."""

from types import SimpleNamespace

import flet as ft

from dlprip.config.defaults import APP_VERSION
from dlprip.infrastructure.diagnostics import BUNDLED_DETAIL, DependencyReport, DependencyStatus
from dlprip.ui.components.about_section import (
    TECHNOLOGIES,
    AboutSection,
    licenses_folder,
    technology_version,
)
from dlprip.ui.theme import DARK


def tech(name):
    return next(t for t in TECHNOLOGIES if t.name == name)


def report(**items):
    return DependencyReport(items=[
        DependencyStatus(name=n, available=v is not None, required=True, version=v, detail=d)
        for n, (v, d) in items.items()
    ])


def texts(control):
    """Todos os textos de uma árvore de controles (Text.value e rótulos de botões)."""
    found = []

    def walk(c):
        if isinstance(c, ft.Text):
            found.append(c.value)
        elif isinstance(c, ft.TextButton) and isinstance(c.content, str):
            found.append(c.content)
        for attr in ("content", "controls"):
            child = getattr(c, attr, None)
            for item in child if isinstance(child, list) else [child]:
                if isinstance(item, ft.Control):
                    walk(item)

    walk(control)
    return found


def test_every_technology_has_license_and_https_links():
    for t in TECHNOLOGIES:
        assert t.license and t.role
        assert t.license_url.startswith("https://") and t.homepage.startswith("https://")


def test_package_versions_come_from_installed_metadata():
    assert technology_version(tech("yt-dlp"), None) not in ("", "—")
    assert technology_version(tech("Python"), None).startswith("3.")


def test_external_tool_versions_come_from_diagnostics():
    ffmpeg, js = tech("FFmpeg / ffprobe"), tech("Runtime JavaScript")
    assert technology_version(ffmpeg, None) == "rode o diagnóstico"
    r = report(ffmpeg=("9.1", BUNDLED_DETAIL), **{"runtime JS": ("node 24.1.0", "")})
    assert technology_version(ffmpeg, r) == f"9.1 ({BUNDLED_DETAIL})"
    assert technology_version(js, r) == "node 24.1.0"
    assert technology_version(ffmpeg, report(ffmpeg=(None, "x"))) == "não encontrado"


def test_licenses_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("DLPRIP_TOOLS_DIR", str(tmp_path))
    assert licenses_folder() is None
    (tmp_path / "licencas").mkdir()
    assert licenses_folder() == tmp_path / "licencas"


def test_section_renders_version_platforms_and_technologies(tmp_path, monkeypatch):
    monkeypatch.setenv("DLPRIP_TOOLS_DIR", str(tmp_path / "nao-existe"))
    ctx = SimpleNamespace(palette=DARK, services=SimpleNamespace(last_report=None))
    section = AboutSection(ctx)
    shown = texts(section.control)
    assert f"Versão {APP_VERSION}" in shown
    assert any(s.startswith("Windows 10 e 11") for s in shown)
    for t in TECHNOLOGIES:
        assert t.name in shown and t.license in shown
    assert any("docs/LICENCAS_TERCEIROS.md" in s for s in shown)  # sem pasta de licenças local


def test_section_offers_bundled_licenses_when_present(tmp_path, monkeypatch):
    (tmp_path / "licencas").mkdir()
    monkeypatch.setenv("DLPRIP_TOOLS_DIR", str(tmp_path))
    ctx = SimpleNamespace(palette=DARK, services=SimpleNamespace(last_report=None))
    assert "Abrir licenças incluídas no app" in texts(AboutSection(ctx).control)


def test_update_report_refreshes_versions(tmp_path, monkeypatch):
    monkeypatch.setenv("DLPRIP_TOOLS_DIR", str(tmp_path / "nao-existe"))
    ctx = SimpleNamespace(palette=DARK, services=SimpleNamespace(last_report=None))
    section = AboutSection(ctx)
    section.update_report(report(ffmpeg=("9.1", BUNDLED_DETAIL), **{"runtime JS": ("deno 2.9.8", BUNDLED_DETAIL)}))
    shown = texts(section.control)
    assert f"9.1 ({BUNDLED_DETAIL})" in shown and f"deno 2.9.8 ({BUNDLED_DETAIL})" in shown


def test_ffmpeg_license_depends_on_where_it_comes_from():
    from dlprip.ui.components.about_section import technology_license

    ffmpeg = tech("FFmpeg / ffprobe")
    assert technology_license(ffmpeg, None) == "LGPL-3.0"
    assert technology_license(ffmpeg, report(ffmpeg=("9.1", BUNDLED_DETAIL))) == "LGPL-3.0"
    assert technology_license(ffmpeg, report(ffmpeg=("9.1-full_build", ""))) == "LGPL ou GPL, conforme o build"
    assert technology_license(tech("yt-dlp"), None) == "Unlicense"


def test_app_license_is_mit_everywhere():
    import tomllib
    from pathlib import Path

    from dlprip.config.defaults import APP_COPYRIGHT, APP_LICENSE

    root = Path(__file__).resolve().parents[2]
    project = tomllib.loads((root / "pyproject.toml").read_text("utf-8"))["project"]
    text = (root / "LICENSE").read_text("utf-8")
    assert APP_LICENSE == project["license"] == "MIT"
    assert project["license-files"] == ["LICENSE"]
    assert text.startswith("MIT License") and APP_COPYRIGHT.removeprefix("© ") in text


def test_section_shows_app_license(tmp_path, monkeypatch):
    from dlprip.config.defaults import APP_COPYRIGHT

    monkeypatch.setenv("DLPRIP_TOOLS_DIR", str(tmp_path / "nao-existe"))
    ctx = SimpleNamespace(palette=DARK, services=SimpleNamespace(last_report=None))
    shown = texts(AboutSection(ctx).control)
    assert f"Software livre sob a licença MIT · {APP_COPYRIGHT}" in shown
    assert "Licença MIT" in shown
