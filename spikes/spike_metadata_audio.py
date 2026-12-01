"""Spike M0: metadados + download/conversão de áudio validados com ffprobe.

Uso (somente com conteúdo próprio, autorizado ou de licença livre):
    uv run python spikes/spike_metadata_audio.py <URL> <PASTA_SAIDA> [mp3_320|mp3_vbr|all]
"""

import sys
import time
from pathlib import Path

import yt_dlp

from youtube_audio_downloader.domain.models import PROFILES
from youtube_audio_downloader.infrastructure.diagnostics import DependencyDiagnostics, format_report
from youtube_audio_downloader.infrastructure.ffprobe import probe_audio
from youtube_audio_downloader.infrastructure.logging_setup import configure_logging, redact
from youtube_audio_downloader.infrastructure.ytdlp.gateway import YtDlpGateway
from youtube_audio_downloader.infrastructure.ytdlp.options import ToolPaths, download_options


class CommandCapture:
    """Captura a linha de comando gerada pelo pós-processador FFmpeg."""

    def __init__(self):
        self.ffmpeg_cmds: list[str] = []

    def debug(self, msg):
        if "ffmpeg command line" in msg:
            self.ffmpeg_cmds.append(redact(msg))

    def info(self, msg): ...
    def warning(self, msg): print("  [aviso]", redact(msg))
    def error(self, msg): print("  [erro]", redact(msg))


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    url, out_dir = sys.argv[1], Path(sys.argv[2]).resolve()
    which = sys.argv[3] if len(sys.argv) > 3 else "all"
    out_dir.mkdir(parents=True, exist_ok=True)
    configure_logging()

    print("== Diagnóstico ==")
    report = DependencyDiagnostics().inspect()
    print(format_report(report))
    if not report.ok:
        return 1

    print("\n== Metadados ==")
    t0 = time.perf_counter()
    video = YtDlpGateway(ToolPaths.from_report(report)).get_video(url)
    print(f"  id:       {video.id}\n  título:   {video.title}\n  canal:    {video.channel}")
    print(f"  duração:  {video.duration_seconds}s\n  thumb:    {redact(video.thumbnail_url or '-')}")
    print(f"  ({time.perf_counter() - t0:.1f}s)")

    profiles = PROFILES.values() if which == "all" else [PROFILES[which]]
    for profile in profiles:
        print(f"\n== Download: {profile.label} ==")
        target = out_dir / profile.id
        target.mkdir(exist_ok=True)
        capture = CommandCapture()
        last = [0.0]

        def hook(d):
            if d["status"] == "downloading" and time.monotonic() - last[0] > 1:
                last[0] = time.monotonic()
                print(f"  baixando {d.get('_percent_str', '?').strip()} {d.get('_speed_str', '').strip()}")
            elif d["status"] == "finished":
                print("  transferência concluída; convertendo...")

        opts = download_options(ToolPaths.from_report(report), profile, str(target))
        opts.update({"logger": capture, "verbose": True, "progress_hooks": [hook]})
        t0 = time.perf_counter()
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            final = Path(info["requested_downloads"][0]["filepath"])
        print(f"  ({time.perf_counter() - t0:.1f}s)  arquivo: {final.name}")
        for cmd in capture.ffmpeg_cmds:
            print("  ", cmd[:300])
        probe = probe_audio(final)
        kbps = lambda v: f"{v / 1000:.0f} kbps" if v else "-"
        print(f"  ffprobe: codec={probe.codec} stream={kbps(probe.stream_bitrate)} "
              f"média={kbps(probe.format_bitrate)} {probe.sample_rate} Hz "
              f"{probe.channels} ch {probe.duration_seconds:.1f}s "
              f"tamanho={final.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
