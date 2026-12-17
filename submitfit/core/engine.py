"""Job planning, execution and export.

The engine never modifies source files: every output is produced in a private temporary
folder and then written to a destination that is guaranteed not to exist yet (exclusive
create). If a job is cancelled, nothing is exported.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Callable, Optional

from . import ffmpeg, media
from .budget import BudgetItem, allocate
from .common import CancelToken, Cancelled, CompressionError
from .detect import detect_kind
from .image import compress_image
from .models import (CompressOutcome, ExportMode, FileResult, InputFile, Kind, Plan, PlanEntry, Report,
                     Settings, Status)
from .naming import render_template, sanitize, unique_dir, unique_path
from .office import compress_office, floor_bytes as office_floor
from .pdf import compress_pdf
from .units import human_size

STORED_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".mp4", ".m4a", ".mp3", ".mov", ".mkv", ".webm",
              ".docx", ".pptx", ".xlsx", ".odt", ".odp", ".ods", ".zip", ".7z", ".rar", ".ogg", ".opus"}


class Callbacks:
    """Override any of these to observe a running job (the UI forwards them as Qt signals)."""

    def file_started(self, index: int, target: int) -> None: ...
    def file_progress(self, index: int, fraction: float) -> None: ...
    def file_finished(self, result: FileResult) -> None: ...
    def stage(self, text: str) -> None: ...


def _zip_overhead(entries: list[PlanEntry], settings: Settings) -> int:
    total = 22 + 64
    for e in entries:
        name = (e.source.rel_dir + "/" if e.source.rel_dir else "") + e.source.path.name + "xxxx"
        total += 30 + 46 + 2 * len(name.encode("utf-8")) + 24
    return total


def _effective(limit: int | None, margin: float) -> int | None:
    if limit is None:
        return None
    return max(1, int(limit * (1 - margin)))


def _floor_for(entry: PlanEntry) -> int:
    size = entry.size
    if entry.kind == Kind.IMAGE:
        return min(size, 6_000)
    if entry.kind == Kind.VIDEO and entry.probe:
        return min(size, media.video_floor_bytes(entry.probe)) if entry.probe.has_video else min(size, media.audio_floor_bytes(entry.probe))
    if entry.kind == Kind.AUDIO and entry.probe:
        return min(size, media.audio_floor_bytes(entry.probe))
    if entry.kind == Kind.PDF:
        return min(size, 20_000 + int(size * 0.03))
    if entry.kind == Kind.OFFICE:
        return min(size, office_floor(entry.source.path))
    return size


def plan(files: list[InputFile], settings: Settings, probe: bool = True) -> Plan:
    entries: list[PlanEntry] = []
    for i, f in enumerate(files):
        try:
            size = f.path.stat().st_size
        except OSError:
            entries.append(PlanEntry(i, f, Kind.OTHER, 0, 0, 0, False, error="File not found or not readable."))
            continue
        kind = detect_kind(f.path)
        e = PlanEntry(i, f, kind, size, size, size, kind != Kind.OTHER)
        if kind in (Kind.VIDEO, Kind.AUDIO):
            if not ffmpeg.available():
                e.error = "FFmpeg is required for audio and video but was not found."
                e.compressible = False
            elif probe:
                try:
                    e.probe = ffmpeg.probe(f.path)
                    if e.probe.duration <= 0:
                        e.error = "Could not determine the media duration."
                        e.compressible = False
                except CompressionError as exc:
                    e.error = str(exc)
                    e.compressible = False
        if e.error is None:
            e.floor = _floor_for(e)
        entries.append(e)

    ok = [e for e in entries if e.error is None]
    budget = _effective(settings.total_limit, settings.safety_margin)
    if budget is not None and settings.export_mode == ExportMode.ZIP:
        budget -= _zip_overhead(ok, settings)
    per_file = _effective(settings.per_file_limit, settings.safety_margin)

    items = [BudgetItem(e.index, e.size, e.source.priority.weight, e.floor, e.compressible) for e in ok]
    alloc = allocate(items, budget, per_file)
    for e in ok:
        e.target = alloc.targets[e.index]

    warnings: list[str] = []
    for e in ok:
        if not e.compressible and per_file is not None and e.size > per_file:
            e.warnings.append("This file type cannot be compressed and is larger than the per-file limit.")
        if e.compressible and e.target < e.size:
            if e.floor > e.target:
                e.warnings.append(f"Target {human_size(e.target)} is probably below what this file can reach "
                                  f"(~{human_size(e.floor)}).")
            elif e.kind == Kind.VIDEO and e.probe and e.probe.has_video:
                w = media.video_quality_warning(e.probe, e.target)
                if w:
                    e.warnings.append(w)
            elif e.kind in (Kind.AUDIO, Kind.VIDEO) and e.probe:
                w = media.audio_quality_warning(e.probe, e.target)
                if w:
                    e.warnings.append(w)
            elif e.kind == Kind.IMAGE and e.target < e.size * 0.04:
                e.warnings.append("Needs over 96% reduction — the image will be heavily downscaled.")
    if not alloc.feasible:
        if budget is not None and alloc.shortfall > 0:
            warnings.append(f"The combined limit is too small for these files — roughly {human_size(alloc.shortfall)} "
                            f"more would be needed. Remove files, raise the limit, or expect some files to stay over.")
        else:
            warnings.append("Some files cannot be compressed and are larger than the per-file limit.")
    errors = [e for e in entries if e.error]
    if errors:
        warnings.append(f"{len(errors)} file(s) cannot be processed and will be skipped.")
    total_before = sum(e.size for e in entries)
    return Plan(entries, total_before, budget, warnings, alloc.feasible and not errors)


def _compress_one(entry: PlanEntry, target: int, stem: Path, settings: Settings, cancel: CancelToken,
                  progress: Callable[[float], None]) -> CompressOutcome:
    src = entry.source.path
    if entry.kind == Kind.IMAGE:
        return compress_image(src, stem, target, image_format=settings.image_format,
                              strip_metadata=settings.strip_metadata, cancel=cancel, progress=progress)
    if entry.kind == Kind.VIDEO:
        assert entry.probe is not None
        return media.compress_video(src, stem, target, entry.probe, strip_metadata=settings.strip_metadata,
                                    cancel=cancel, progress=progress)
    if entry.kind == Kind.AUDIO:
        assert entry.probe is not None
        return media.compress_audio(src, stem, target, entry.probe, strip_metadata=settings.strip_metadata,
                                    cancel=cancel, progress=progress)
    if entry.kind == Kind.PDF:
        return compress_pdf(src, stem, target, strip_metadata=settings.strip_metadata, cancel=cancel, progress=progress)
    if entry.kind == Kind.OFFICE:
        return compress_office(src, stem, target, strip_metadata=settings.strip_metadata, cancel=cancel, progress=progress)
    out = stem.with_suffix(src.suffix)
    shutil.copyfile(src, out)
    progress(1.0)
    return CompressOutcome(out, src.suffix, "Copied as-is (format not compressible)", kept_original=True)


def run(files: list[InputFile], settings: Settings, cancel: Optional[CancelToken] = None,
        callbacks: Optional[Callbacks] = None) -> Report:
    cancel = cancel or CancelToken()
    cb = callbacks or Callbacks()
    cb.stage("Analysing files…")
    the_plan = plan(files, settings)
    per_file = _effective(settings.per_file_limit, settings.safety_margin)
    results: dict[int, FileResult] = {}
    for e in the_plan.entries:
        results[e.index] = FileResult(e.index, e.source.path, e.kind, e.size, e.target)
        if e.error:
            results[e.index].status = Status.FAILED
            results[e.index].error = e.error

    workdir = Path(tempfile.mkdtemp(prefix="submitfit-"))
    outcomes: dict[int, CompressOutcome] = {}
    cancelled = False
    try:
        runnable = [e for e in the_plan.entries if e.error is None]
        fixed = [e for e in runnable if not e.compressible]
        # Formats with coarse quality steps (documents, PDFs) go first; images next; audio and
        # video last, because their bitrate can be tuned precisely to soak up any bytes left over.
        rank = {Kind.OFFICE: 0, Kind.PDF: 1, Kind.IMAGE: 2, Kind.AUDIO: 3, Kind.VIDEO: 4}
        flexible = sorted((e for e in runnable if e.compressible), key=lambda e: (rank.get(e.kind, 2), e.target))
        used = 0
        queue = fixed + flexible
        for pos, e in enumerate(queue):
            cancel.check()
            # Re-allocate the remaining budget among the files still waiting.
            target = e.target
            if the_plan.budget is not None and e.compressible:
                waiting = [x for x in queue[pos:] if x.compressible]
                items = [BudgetItem(x.index, x.size, x.source.priority.weight, x.floor, True) for x in waiting]
                alloc = allocate(items, max(the_plan.budget - used, 1), per_file)
                target = alloc.targets[e.index]
            res = results[e.index]
            res.target = target
            res.status = Status.WORKING
            cb.file_started(e.index, target)
            stem = workdir / f"{e.index:04d}"
            try:
                outcome = _compress_one(e, target, stem, settings, cancel,
                                        lambda f, i=e.index: cb.file_progress(i, f))
                outcomes[e.index] = outcome
                res.after = outcome.path.stat().st_size
                res.note = outcome.note
                res.temp_path = outcome.path
                limit_ok = settings.per_file_limit is None or res.after <= settings.per_file_limit
                if not e.compressible:
                    res.status = Status.KEPT if limit_ok else Status.OVER
                elif not limit_ok or res.after > target * 1.05 + 1024:
                    res.status = Status.OVER
                    res.note = (res.note + " · " if res.note else "") + "could not reach the target"
                else:
                    res.status = Status.KEPT if outcome.kept_original else Status.FITS
                used += res.after
            except Cancelled:
                raise
            except CompressionError as exc:
                res.status = Status.FAILED
                res.error = str(exc)
            except Exception as exc:  # unexpected: never crash the whole batch
                res.status = Status.FAILED
                res.error = f"Unexpected error: {exc.__class__.__name__}: {exc}"
            cb.file_finished(res)
    except Cancelled:
        cancelled = True
        for r in results.values():
            if r.status in (Status.PENDING, Status.WORKING):
                r.status = Status.CANCELLED
                cb.file_finished(r)

    output_path = None
    archive_size = None
    try:
        if not cancelled:
            cb.stage("Saving…")
            output_path, archive_size = _export(the_plan, results, settings)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    ordered = [results[i] for i in sorted(results)]
    total_after = sum(r.after for r in ordered if r.status in (Status.FITS, Status.KEPT, Status.OVER))
    return Report(ordered, the_plan.total_before, total_after, output_path, settings.total_limit,
                  cancelled=cancelled, archive_size=archive_size)


def _exclusive_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with open(src, "rb") as fin, open(dst, "xb") as fout:  # 'x' = fail if it exists: never overwrite
        shutil.copyfileobj(fin, fout, 1024 * 1024)


def _export(the_plan: Plan, results: dict[int, FileResult], settings: Settings) -> tuple[Path | None, int | None]:
    done = [results[e.index] for e in the_plan.entries
            if results[e.index].status in (Status.FITS, Status.KEPT, Status.OVER) and results[e.index].temp_path]
    if not done:
        return None, None
    entries = {e.index: e for e in the_plan.entries}
    count = len(the_plan.entries)
    base_dir = Path(settings.output_dir) if settings.output_dir else done[0].source.parent
    sources = {os.path.normcase(str(e.source.path.resolve())) for e in the_plan.entries}

    def out_name(r: FileResult) -> str:
        e = entries[r.index]
        stem = render_template(settings.rename_template, stem=e.source.path.stem, index=r.index, count=count,
                               kind=e.kind.label)
        return stem + (r.temp_path.suffix if r.temp_path else e.source.path.suffix)

    if settings.export_mode == ExportMode.ZIP:
        base_dir.mkdir(parents=True, exist_ok=True)
        zpath = unique_path(base_dir / (sanitize(settings.archive_name or "SubmitFit") + ".zip"))
        used: set[str] = set()
        with open(zpath, "xb") as fh, zipfile.ZipFile(fh, "w") as zf:
            for r in done:
                rel = entries[r.index].source.rel_dir
                arc = out_name(r)
                arc = (rel + "/" + arc) if rel else arc
                arc = _unique_arc(arc, used)
                r.output_name = arc
                ct = zipfile.ZIP_STORED if Path(arc).suffix.lower() in STORED_EXT else zipfile.ZIP_DEFLATED
                zf.write(r.temp_path, arc, compress_type=ct)
        return zpath, zpath.stat().st_size

    if settings.export_mode == ExportMode.BESIDE:
        taken: set[str] = set()
        for r in done:
            name = out_name(r)
            dest = r.source.parent / name
            if Path(name).stem == r.source.stem:
                dest = r.source.parent / f"{r.source.stem}_submitfit{Path(name).suffix}"
            dest = unique_path(dest, taken)
            if os.path.normcase(str(dest.resolve())) in sources:  # belt and braces
                dest = unique_path(dest.with_name(dest.stem + "_submitfit" + dest.suffix), taken)
            _exclusive_copy(r.temp_path, dest)
            r.output_name = str(dest)
        return done[0].source.parent, None

    root = unique_dir(base_dir / sanitize(settings.archive_name or "SubmitFit"))
    root.mkdir(parents=True)
    taken = set()
    for r in done:
        rel = entries[r.index].source.rel_dir
        dest = unique_path(root / rel / out_name(r) if rel else root / out_name(r), taken)
        _exclusive_copy(r.temp_path, dest)
        r.output_name = str(dest.relative_to(root))
    return root, None


def _unique_arc(name: str, used: set[str]) -> str:
    candidate = name
    p = Path(name)
    i = 2
    while candidate.lower() in used:
        candidate = str(p.with_name(f"{p.stem} ({i}){p.suffix}")).replace("\\", "/")
        i += 1
    used.add(candidate.lower())
    return candidate
