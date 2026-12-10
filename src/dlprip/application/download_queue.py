"""Fila de downloads com concorrência 1 (§12.2, RF-015..017, RNF-001/003).

Roda no event loop da UI; cada download executa em uma thread via asyncio.to_thread.
Eventos de progresso vindos da thread são reencaminhados ao loop com call_soon_threadsafe (§15).
"""

import asyncio
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from dlprip.domain.errors import AppError, JobCancelledError
from dlprip.domain.jobs import (
    CancelToken,
    DownloadBatch,
    DownloadJob,
    JobStatus,
    ProgressEvent,
)
from dlprip.domain.models import AudioProfile, Video

log = logging.getLogger("dlprip.queue")

JobListener = Callable[[DownloadJob], None]


class AudioDownloader(Protocol):
    def download(self, video_url: str, output_dir: Path, profile: AudioProfile,
                 progress_callback: Callable[[ProgressEvent], None],
                 cancel_token: CancelToken, file_stem: str | None = None): ...


class DownloadQueue:
    def __init__(self, downloader_factory: Callable[[], AudioDownloader]):
        self._factory = downloader_factory
        self.jobs: list[DownloadJob] = []
        self.batches: dict[str, DownloadBatch] = {}
        self._tokens: dict[str, CancelToken] = {}
        self._listeners: list[JobListener] = []
        self._worker: asyncio.Task | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    # --- observação --------------------------------------------------------------
    def add_listener(self, listener: JobListener) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener) if listener in self._listeners else None

    def _notify(self, job: DownloadJob) -> None:
        for listener in list(self._listeners):
            try:
                listener(job)
            except Exception:  # um listener com defeito não pode derrubar a fila
                log.exception("listener da fila falhou")

    @property
    def active_count(self) -> int:
        return sum(1 for j in self.jobs if not j.is_terminal)

    def get(self, job_id: str) -> DownloadJob | None:
        return next((j for j in self.jobs if j.id == job_id), None)

    def latest_for(self, video_key: str) -> DownloadJob | None:
        """Último job do vídeo, por `Video.key` (site + id)."""
        return next((j for j in reversed(self.jobs) if j.video.key == video_key), None)

    # --- comandos (sempre chamados no event loop) ----------------------------------
    def enqueue(self, video: Video, output_dir: Path, profile: AudioProfile,
                batch_id: str | None = None) -> DownloadJob:
        self._loop = asyncio.get_running_loop()
        job = DownloadJob(video=video, output_dir=output_dir, profile=profile, batch_id=batch_id)
        self.jobs.append(job)
        self._tokens[job.id] = CancelToken()
        log.info("job %s enfileirado (vídeo %s, perfil %s)", job.id, video.id, profile.id)
        self._notify(job)
        if self._worker is None or self._worker.done():
            self._worker = self._loop.create_task(self._run())
        return job

    def enqueue_batch(self, title: str, videos: list[Video], output_dir: Path,
                      profile: AudioProfile) -> DownloadBatch:
        """Um job independente por vídeo, todos ligados ao mesmo lote (§12.2)."""
        batch = DownloadBatch(title=title, output_dir=output_dir, profile=profile)
        self.batches[batch.id] = batch
        for video in videos:
            job = self.enqueue(video, output_dir, profile, batch_id=batch.id)
            batch.job_ids.append(job.id)
        log.info("lote %s enfileirado com %d itens", batch.id, len(batch.job_ids))
        return batch

    def batch_jobs(self, batch_id: str) -> list[DownloadJob]:
        batch = self.batches.get(batch_id)
        if batch is None:
            return []
        by_id = {j.id: j for j in self.jobs}
        return [by_id[jid] for jid in batch.job_ids if jid in by_id]

    def cancel_batch(self, batch_id: str) -> None:
        """Cancela pendentes e o item em execução; concluídos são mantidos."""
        for job in self.batch_jobs(batch_id):
            self.cancel(job.id)

    def retry(self, job_id: str) -> DownloadJob | None:
        old = self.get(job_id)
        if old is None or old.status not in (JobStatus.FAILED, JobStatus.CANCELLED):
            return None
        job = self.enqueue(old.video, old.output_dir, old.profile, batch_id=old.batch_id)
        if old.batch_id in self.batches:  # o novo job substitui o antigo no lote
            ids = self.batches[old.batch_id].job_ids
            ids[ids.index(old.id)] = job.id
        return job

    def cancel_all(self) -> int:
        """Cancela todos os jobs não finalizados; devolve quantos foram afetados."""
        active = [j for j in self.jobs if not j.is_terminal]
        for job in active:
            self.cancel(job.id)
        return len(active)

    def cancel(self, job_id: str) -> None:
        job = self.get(job_id)
        if job is None or job.is_terminal:
            return
        self._tokens[job.id].cancel()
        if job.status == JobStatus.PENDING:  # ainda não começou: cancela na hora
            job.transition(JobStatus.CANCELLED)
            self._notify(job)
        log.info("cancelamento solicitado para job %s", job.id)

    async def wait_idle(self) -> None:
        if self._worker is not None:
            await self._worker

    # --- execução ------------------------------------------------------------------
    async def _run(self) -> None:
        while True:
            job = next((j for j in self.jobs if j.status == JobStatus.PENDING), None)
            if job is None:
                return
            await self._execute(job)

    async def _execute(self, job: DownloadJob) -> None:
        loop = asyncio.get_running_loop()
        token = self._tokens[job.id]

        def on_progress(event: ProgressEvent) -> None:  # chamado na thread de trabalho
            loop.call_soon_threadsafe(self._apply_progress, job, event)

        try:
            downloader = self._factory()
            # nome próprio só quando a origem define (ex.: faixa de catálogo → "Artista - Título")
            extra = {"file_stem": job.video.file_stem} if job.video.file_stem else {}
            result = await asyncio.to_thread(
                downloader.download, job.video.webpage_url, job.output_dir, job.profile,
                on_progress, token, **extra,
            )
        except JobCancelledError:
            self._finish(job, JobStatus.CANCELLED)
        except AppError as exc:
            log.warning("job %s falhou (%s): %s", job.id, type(exc).__name__, exc.detail)
            self._finish(job, JobStatus.FAILED, error=exc.user_message)
        except Exception:
            log.exception("job %s falhou com erro inesperado", job.id)
            self._finish(job, JobStatus.FAILED, error="Erro inesperado. Consulte o log para detalhes.")
        else:
            job.output_path = result.output_path
            self._finish(job, JobStatus.COMPLETED)

    def _apply_progress(self, job: DownloadJob, event: ProgressEvent) -> None:
        if job.is_terminal:
            return
        try:
            job.apply(event)
        except Exception:
            log.exception("evento de progresso inválido para job %s", job.id)
            return
        self._notify(job)

    def _finish(self, job: DownloadJob, status: JobStatus, error: str | None = None) -> None:
        if job.is_terminal:
            return
        if status == JobStatus.COMPLETED and job.status != JobStatus.POSTPROCESSING:
            job.transition(JobStatus.POSTPROCESSING)
        job.transition(status)
        job.error = error
        if status == JobStatus.COMPLETED:
            job.progress = 1.0
        log.info("job %s → %s", job.id, status)
        self._notify(job)
