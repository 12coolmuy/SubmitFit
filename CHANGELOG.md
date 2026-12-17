# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-12-17

First public release.

### Added
- Drag and drop files and whole folders (sub-folder structure is kept in the output).
- Per-file and combined size limits in KB, MB or GB, using decimal units with a 2% safety margin.
- **Shared budget allocation:** a combined limit is split across files by size and priority.
  The split is recalculated after each file, so bytes one file doesn't need go to the files
  still waiting.
- Per-file priority (Low, Normal, High, Critical): higher priority keeps more quality.
- Images (JPEG, PNG, WebP, BMP, TIFF, static GIF) via Pillow. Highest-quality-first search,
  downscaling only when quality alone can't reach the target. Transparency kept, EXIF
  orientation applied, optional JPEG/WebP/PNG conversion.
- Video via FFmpeg: two-pass H.264/AAC MP4, automatic resolution and frame-rate choice,
  automatic retries at lower bitrates if a result overshoots.
- Audio via FFmpeg: AAC (M4A) or MP3 at a bitrate calculated from the target.
- PDFs via pikepdf/qpdf: a lossless structural pass, then embedded raster images are
  re-encoded at the gentlest setting that fits. Text and vector graphics are never touched.
- Word, PowerPoint and Excel (.docx/.pptx/.xlsx) and OpenDocument files: embedded pictures
  re-encoded and the package re-zipped.
- Optional metadata removal: EXIF/GPS, PDF document info and XMP, media tags, Office author fields.
- Renaming templates (`{name}`, `{n}`, `{date}`, `{kind}`).
- Export to a new folder, a ZIP archive, or next to the originals. Existing files are never
  overwritten, and originals are never modified.
- Presets: Email attachment, Discord, University assignment, Government portal (2 MB and 500 KB).
- Live plan preview with per-file targets and warnings when a target is unrealistic.
- Before/after statistics and a budget meter. Progress for each file, and cancellation that
  leaves nothing half-written.
- Light and dark themes (follows the system theme by default).
- Headless `--self-test` mode used to verify release builds.
- Standalone Windows executable, with and without bundled FFmpeg.
