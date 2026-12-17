from __future__ import annotations

import enum
from dataclasses import dataclass, field
from pathlib import Path


class Kind(str, enum.Enum):
    IMAGE = "image"
    VIDEO = "video"
    AUDIO = "audio"
    PDF = "pdf"
    OFFICE = "office"
    OTHER = "other"

    @property
    def label(self) -> str:
        return {
            Kind.IMAGE: "Image",
            Kind.VIDEO: "Video",
            Kind.AUDIO: "Audio",
            Kind.PDF: "PDF",
            Kind.OFFICE: "Document",
            Kind.OTHER: "Other",
        }[self]


class Priority(enum.IntEnum):
    LOW = 0
    NORMAL = 1
    HIGH = 2
    CRITICAL = 3

    @property
    def weight(self) -> float:
        # How strongly a file pulls on the shared budget, relative to its size.
        return {0: 0.6, 1: 1.0, 2: 1.7, 3: 2.6}[int(self)]

    @property
    def label(self) -> str:
        return ("Low", "Normal", "High", "Critical")[int(self)]


class ExportMode(str, enum.Enum):
    FOLDER = "folder"  # new output folder
    ZIP = "zip"        # single .zip archive
    BESIDE = "beside"  # next to each original, with a suffix


class ImageFormat(str, enum.Enum):
    AUTO = "auto"
    JPEG = "jpeg"
    WEBP = "webp"
    PNG = "png"


class Status(str, enum.Enum):
    PENDING = "pending"
    WORKING = "working"
    FITS = "fits"          # compressed (or kept) and within its target
    KEPT = "kept"          # already small enough, original bytes kept
    OVER = "over"          # best effort still above target
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class InputFile:
    path: Path
    priority: Priority = Priority.NORMAL
    rel_dir: str = ""  # sub-folder to recreate in the output (when a folder was added)

    def __post_init__(self) -> None:
        self.path = Path(self.path)


@dataclass
class Settings:
    per_file_limit: int | None = None   # bytes
    total_limit: int | None = None      # bytes
    safety_margin: float = 0.02         # keep this fraction of every limit free
    image_format: ImageFormat = ImageFormat.AUTO
    strip_metadata: bool = True
    rename_template: str = "{name}"
    export_mode: ExportMode = ExportMode.FOLDER
    output_dir: Path | None = None      # defaults to the first file's folder
    archive_name: str = "SubmitFit"


@dataclass
class ProbeInfo:
    duration: float = 0.0
    width: int = 0
    height: int = 0
    has_video: bool = False
    has_audio: bool = False
    fps: float = 0.0


@dataclass
class PlanEntry:
    index: int
    source: InputFile
    kind: Kind
    size: int
    target: int
    floor: int                      # rough lowest size we expect to reach
    compressible: bool
    probe: ProbeInfo | None = None
    warnings: list[str] = field(default_factory=list)
    error: str | None = None


@dataclass
class Plan:
    entries: list[PlanEntry]
    total_before: int
    budget: int | None               # effective total budget (after margins / overhead)
    warnings: list[str] = field(default_factory=list)
    feasible: bool = True


@dataclass
class CompressOutcome:
    """What a compressor returns: a finished file in the work dir."""
    path: Path
    ext: str                 # output extension including dot, e.g. ".jpg"
    note: str = ""           # human summary, e.g. "JPEG q78, 2400×1600"
    kept_original: bool = False


@dataclass
class FileResult:
    index: int
    source: Path
    kind: Kind
    before: int
    target: int
    after: int = 0
    status: Status = Status.PENDING
    note: str = ""
    output_name: str = ""
    error: str | None = None
    temp_path: Path | None = None


@dataclass
class Report:
    results: list[FileResult]
    total_before: int
    total_after: int
    output_path: Path | None
    total_limit: int | None
    cancelled: bool = False
    archive_size: int | None = None

    @property
    def all_fit(self) -> bool:
        return all(r.status in (Status.FITS, Status.KEPT) for r in self.results) and (
            self.total_limit is None or self.final_total <= self.total_limit
        )

    @property
    def final_total(self) -> int:
        return self.archive_size if self.archive_size is not None else self.total_after
