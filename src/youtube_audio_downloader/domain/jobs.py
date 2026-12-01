"""Jobs de download, estados e cancelamento (RF-015..017, §12.3)."""

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from youtube_audio_downloader.domain.errors import JobCancelledError
from youtube_audio_downloader.domain.models import AudioProfile, Video


class JobStatus(StrEnum):
    PENDING = "pending"
    INSPECTING = "inspecting"
    DOWNLOADING = "downloading"
    POSTPROCESSING = "postprocessing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


ACTIVE_ORDER = (JobStatus.PENDING, JobStatus.INSPECTING, JobStatus.DOWNLOADING, JobStatus.POSTPROCESSING)
TERMINAL = frozenset({JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED})

STATUS_LABELS = {
    JobStatus.PENDING: "Aguardando",
    JobStatus.INSPECTING: "Consultando",
    JobStatus.DOWNLOADING: "Baixando",
    JobStatus.POSTPROCESSING: "Convertendo",
    JobStatus.COMPLETED: "Concluído",
    JobStatus.FAILED: "Falhou",
    JobStatus.CANCELLED: "Cancelado",
}


class InvalidTransitionError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class ProgressEvent:
    phase: JobStatus
    fraction: float | None = None
    speed_bps: float | None = None
    eta_seconds: int | None = None
    detail: str = ""


class CancelToken:
    def __init__(self):
        self._event = threading.Event()

    def cancel(self) -> None:
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def raise_if_cancelled(self) -> None:
        if self._event.is_set():
            raise JobCancelledError()


@dataclass
class DownloadJob:
    """Um job por vídeo. Nunca guardar cookies ou URLs de mídia aqui (§18)."""

    video: Video
    output_dir: Path
    profile: AudioProfile
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    status: JobStatus = JobStatus.PENDING
    progress: float | None = None
    speed_bps: float | None = None
    eta_seconds: int | None = None
    phase_detail: str = ""
    error: str | None = None
    output_path: Path | None = None
    created_at: datetime = field(default_factory=datetime.now)
    batch_id: str | None = None

    @property
    def is_terminal(self) -> bool:
        return self.status in TERMINAL

    def transition(self, new: JobStatus) -> None:
        if self.is_terminal:
            raise InvalidTransitionError(f"job {self.id} já está em {self.status}")
        if new not in TERMINAL and ACTIVE_ORDER.index(new) < ACTIVE_ORDER.index(self.status):
            raise InvalidTransitionError(f"{self.status} → {new} não é permitido")
        if new == JobStatus.COMPLETED and self.status != JobStatus.POSTPROCESSING:
            raise InvalidTransitionError("COMPLETED exige passar por POSTPROCESSING (validação)")
        if new != self.status:
            self.progress = None
            self.speed_bps = None
            self.eta_seconds = None
            self.phase_detail = ""
        self.status = new

    def apply(self, event: ProgressEvent) -> None:
        if self.is_terminal:
            return
        if event.phase != self.status:
            self.transition(event.phase)
        self.progress = event.fraction
        self.speed_bps = event.speed_bps
        self.eta_seconds = event.eta_seconds
        self.phase_detail = event.detail


@dataclass
class DownloadBatch:
    """Lote de jobs criado a partir de uma seleção de playlist (§12.2)."""

    title: str
    output_dir: Path
    profile: AudioProfile
    job_ids: list[str] = field(default_factory=list)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    created_at: datetime = field(default_factory=datetime.now)


@dataclass(frozen=True, slots=True)
class BatchProgress:
    """Progresso agregado (§12.3): itens finalizados + fração do item em transferência.

    A fração do item atual só entra durante DOWNLOADING; nas demais fases a UI mostra a fase
    em texto, sem misturar percentuais de transferência e de pós-processamento.
    """

    total: int
    completed: int
    failed: int
    cancelled: int
    pending: int
    active: DownloadJob | None

    @property
    def finished(self) -> int:
        return self.completed + self.failed + self.cancelled

    @property
    def is_done(self) -> bool:
        return self.total > 0 and self.finished == self.total

    @property
    def fraction(self) -> float:
        if self.total == 0:
            return 0.0
        partial = 0.0
        if self.active and self.active.status == JobStatus.DOWNLOADING and self.active.progress:
            partial = self.active.progress
        return min((self.finished + partial) / self.total, 1.0)


def batch_progress(jobs: list[DownloadJob]) -> BatchProgress:
    count = lambda st: sum(1 for j in jobs if j.status == st)  # noqa: E731
    active = next((j for j in jobs if j.status in (JobStatus.INSPECTING, JobStatus.DOWNLOADING,
                                                     JobStatus.POSTPROCESSING)), None)
    return BatchProgress(
        total=len(jobs),
        completed=count(JobStatus.COMPLETED),
        failed=count(JobStatus.FAILED),
        cancelled=count(JobStatus.CANCELLED),
        pending=count(JobStatus.PENDING),
        active=active,
    )
