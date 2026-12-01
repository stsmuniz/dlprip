"""Integração M2: fila + downloader real (somente conteúdo autorizado/licença livre).

Uso:
    uv run python spikes/integration_download.py <URL> <PASTA_SAIDA>
Cenários: download completo, cancelamento durante a transferência, nome duplicado sem sobrescrita.
"""

import asyncio
import sys
from pathlib import Path

from youtube_audio_downloader.application.download_queue import DownloadQueue
from youtube_audio_downloader.config.defaults import temp_dir
from youtube_audio_downloader.domain.jobs import JobStatus
from youtube_audio_downloader.domain.models import MP3_320
from youtube_audio_downloader.infrastructure.diagnostics import DependencyDiagnostics
from youtube_audio_downloader.infrastructure.ffprobe import probe_audio
from youtube_audio_downloader.infrastructure.logging_setup import configure_logging
from youtube_audio_downloader.infrastructure.ytdlp.downloader import YtDlpAudioDownloader
from youtube_audio_downloader.infrastructure.ytdlp.gateway import YtDlpGateway
from youtube_audio_downloader.infrastructure.ytdlp.options import ToolPaths


async def main(url: str, out: Path) -> int:
    configure_logging()
    tools = ToolPaths.from_report(DependencyDiagnostics().inspect())
    video = await asyncio.to_thread(YtDlpGateway(tools).get_video, url)
    print(f"vídeo: {video.title} ({video.duration_seconds}s)")
    queue = DownloadQueue(lambda: YtDlpAudioDownloader(tools, temp_dir()))
    last = {}

    def listener(job):
        key = (job.status, round((job.progress or 0) * 10))
        if last.get(job.id) != key:
            last[job.id] = key
            print(f"  [{job.id}] {job.status:<15} {job.progress or 0:5.0%} {job.phase_detail}")

    queue.add_listener(listener)

    print("\n1) download completo")
    j1 = queue.enqueue(video, out, MP3_320)
    await queue.wait_idle()

    print("\n2) cancelamento durante a transferência")
    j2 = queue.enqueue(video, out, MP3_320)
    while j2.status != JobStatus.DOWNLOADING or (j2.progress or 0) < 0.2:
        if j2.is_terminal:
            break
        await asyncio.sleep(0.05)
    queue.cancel(j2.id)
    await queue.wait_idle()

    print("\n3) mesmo vídeo de novo na mesma pasta (não sobrescrever)")
    j3 = queue.enqueue(video, out, MP3_320)
    await queue.wait_idle()

    print("\n== resultados ==")
    ok = True
    for name, job, expected in (("completo", j1, JobStatus.COMPLETED), ("cancelado", j2, JobStatus.CANCELLED),
                                ("duplicado", j3, JobStatus.COMPLETED)):
        good = job.status == expected
        ok &= good
        print(f"  {name:<10} {job.status:<10} {'OK' if good else 'ESPERADO ' + expected} "
              f"{job.output_path.name if job.output_path else job.error or ''}")
    for f in sorted(out.iterdir()):
        p = probe_audio(f, tools.ffprobe)
        print(f"  arquivo: {f.name}  {p.codec} {p.stream_bitrate // 1000} kbps {p.duration_seconds:.1f}s")
    leftovers = list(temp_dir().glob("*")) if temp_dir().exists() else []
    print(f"  temporários restantes: {len(leftovers)}")
    ok &= not leftovers and j1.output_path != j3.output_path and len(list(out.iterdir())) == 2
    print("\nINTEGRAÇÃO OK" if ok else "\nINTEGRAÇÃO FALHOU")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(2)
    target = Path(sys.argv[2]).resolve()
    target.mkdir(parents=True, exist_ok=True)
    sys.exit(asyncio.run(main(sys.argv[1], target)))
