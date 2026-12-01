"""Autoteste sem interface (§24: diagnóstico na inicialização; §21.1: empacotamento).

Uso:
    dlprip --self-test [--online] [--report CAMINHO]
    "DLPRIP.exe" --self-test --report relatorio.txt

Verifica dependências (no executável, que FFmpeg/ffprobe/Deno vêm da pasta tools incluída),
uma conversão MP3 real com FFmpeg (áudio sintético, sem rede), a presença dos dados do
yt-dlp/yt-dlp-ejs, do logo e dos ícones no pacote e as pastas do app. Com --online, consulta
os metadados de um vídeo de licença livre (Blender Foundation, CC-BY).
"""

import logging
import subprocess
import sys
import tempfile
import time
from importlib import resources
from pathlib import Path

from dlprip.config.defaults import (
    APP_NAME,
    APP_VERSION,
    ASSET_FILES,
    ASSETS_DIR,
    bundled_tools_dir,
    config_dir,
    log_dir,
    temp_dir,
)
from dlprip.infrastructure.diagnostics import DependencyDiagnostics, format_report, is_bundled
from dlprip.infrastructure.ffprobe import probe_audio
from dlprip.infrastructure.logging_setup import configure_logging, ensure_std_streams

log = logging.getLogger("dlprip.selftest")

ONLINE_SAMPLE = "https://www.youtube.com/watch?v=aqz-KE-bpKQ"  # Big Buck Bunny (CC-BY)
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Report:
    def __init__(self):
        self.lines: list[str] = []
        self.failures = 0

    def check(self, name: str, ok: bool, detail: str = "") -> None:
        self.failures += 0 if ok else 1
        self.lines.append(f"[{'OK ' if ok else 'FALHA'}] {name}{': ' + detail if detail else ''}")

    def text(self) -> str:
        verdict = "AUTOTESTE OK" if self.failures == 0 else f"AUTOTESTE FALHOU ({self.failures})"
        return "\n".join([*self.lines, "", verdict])


def _check_ffmpeg(report: Report, ffmpeg: str | None, ffprobe: str | None) -> None:
    if not ffmpeg:
        report.check("conversão MP3 (FFmpeg)", False, "FFmpeg não encontrado")
        return
    with tempfile.TemporaryDirectory(prefix="dlprip-selftest-") as tmp:
        out = Path(tmp) / "tom.mp3"
        cmd = [ffmpeg, "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
               "-c:a", "libmp3lame", "-b:a", "320k", str(out)]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60,
                                creationflags=_NO_WINDOW, encoding="utf-8", errors="replace")
        if result.returncode != 0:
            report.check("conversão MP3 (FFmpeg)", False, result.stderr.strip()[-200:])
            return
        try:
            probe = probe_audio(out, ffprobe)
        except Exception as exc:  # noqa: BLE001 - relatório
            report.check("conversão MP3 (FFmpeg)", False, f"ffprobe: {exc}")
            return
        ok = probe.codec == "mp3" and abs((probe.duration_seconds or 0) - 2) < 0.5
        report.check("conversão MP3 (FFmpeg + ffprobe)", ok,
                     f"codec={probe.codec} {(probe.stream_bitrate or 0) // 1000} kbps "
                     f"{probe.duration_seconds:.1f}s")


def _check_packages(report: Report) -> None:
    try:
        import yt_dlp
        from yt_dlp.extractor import gen_extractor_classes

        count = sum(1 for _ in gen_extractor_classes())
        report.check("yt-dlp", count > 1000, f"{yt_dlp.version.__version__}, {count} extratores")
    except Exception as exc:  # noqa: BLE001
        report.check("yt-dlp", False, repr(exc))
    try:
        files = [p for p in resources.files("yt_dlp_ejs").rglob("*") if p.is_file() and p.suffix == ".js"]
        report.check("yt-dlp-ejs (scripts JS)", bool(files), f"{len(files)} arquivos .js")
    except Exception as exc:  # noqa: BLE001
        report.check("yt-dlp-ejs (scripts JS)", False, repr(exc))
    try:
        import flet_video  # noqa: F401

        report.check("flet-video", True)
    except Exception as exc:  # noqa: BLE001
        report.check("flet-video", False, repr(exc))


def _check_bundled_tools(report: Report, diag) -> None:
    """No executável, FFmpeg, ffprobe e o runtime JS devem vir da pasta tools/ do próprio app."""
    folder = bundled_tools_dir()
    frozen = getattr(sys, "frozen", False)
    if folder is None:
        if frozen:
            report.check("ferramentas incluídas", False, "pasta tools ausente ao lado do executável")
        return
    names = ("ffmpeg", "ffprobe", "runtime JS")
    outside = [n for n in names if not is_bundled((diag.get(n) and diag.get(n).path) or None)]
    report.check("ferramentas incluídas", not outside,
                 f"fora de {folder}: {', '.join(outside)}" if outside else str(folder))


def _check_assets(report: Report) -> None:
    missing = [name for name in ASSET_FILES if not (ASSETS_DIR / name).is_file()]
    report.check("logo e ícones", not missing,
                 f"faltando: {', '.join(missing)}" if missing else f"{len(ASSET_FILES)} arquivos")


def _check_dirs(report: Report) -> None:
    for name, folder in (("configurações", config_dir()), ("logs", log_dir()), ("temporários", temp_dir())):
        try:
            folder.mkdir(parents=True, exist_ok=True)
            probe = folder / ".dlprip-selftest"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            report.check(f"pasta de {name}", True, str(folder))
        except OSError as exc:
            report.check(f"pasta de {name}", False, f"{folder}: {exc}")


def _check_online(report: Report, diag) -> None:
    from dlprip.infrastructure.ytdlp.gateway import YtDlpGateway
    from dlprip.infrastructure.ytdlp.options import ToolPaths

    started = time.monotonic()
    try:
        video = YtDlpGateway(ToolPaths.from_report(diag)).get_video(ONLINE_SAMPLE)
        report.check("consulta online (YouTube)", bool(video.title),
                     f"“{video.title}” em {time.monotonic() - started:.1f}s")
    except Exception as exc:  # noqa: BLE001
        report.check("consulta online (YouTube)", False, getattr(exc, "user_message", repr(exc)))


def run_self_test(argv: list[str]) -> int:
    ensure_std_streams()
    configure_logging(log_dir())
    report = Report()
    report.lines += [f"{APP_NAME} {APP_VERSION} — autoteste",
                     f"Python {sys.version.split()[0]} {'(empacotado)' if getattr(sys, 'frozen', False) else ''}",
                     ""]
    diag = DependencyDiagnostics().inspect()
    report.lines += [format_report(diag), ""]
    report.check("dependências obrigatórias", diag.ok)
    ffmpeg = diag.get("ffmpeg")
    ffprobe = diag.get("ffprobe")
    _check_ffmpeg(report, ffmpeg.path if ffmpeg and ffmpeg.available else None,
                  ffprobe.path if ffprobe and ffprobe.available else None)
    _check_bundled_tools(report, diag)
    _check_packages(report)
    _check_assets(report)
    _check_dirs(report)
    if "--online" in argv:
        _check_online(report, diag)

    text = report.text()
    log.info("autoteste: %s", text.splitlines()[-1])
    if "--report" in argv:
        idx = argv.index("--report")
        if idx + 1 < len(argv):
            Path(argv[idx + 1]).write_text(text, encoding="utf-8")
    print(text)
    return 0 if report.failures == 0 else 1


def main() -> None:
    sys.exit(run_self_test(sys.argv[1:]))
