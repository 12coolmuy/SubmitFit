<p align="center">
  <img src="assets/banner.png" alt="SubmitFit: shrink files to fit any upload limit, with one shared size budget for the whole batch" width="100%">
</p>

<p align="center">
  <a href="https://github.com/12coolmuy/SubmitFit/releases/latest"><img alt="Download for Windows" src="https://img.shields.io/badge/Download-Windows-4F46E5?style=for-the-badge&logo=windows&logoColor=white"></a>
</p>

<p align="center">
  <a href="https://github.com/12coolmuy/SubmitFit/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/12coolmuy/SubmitFit/actions/workflows/ci.yml/badge.svg"></a>
  <a href="https://github.com/12coolmuy/SubmitFit/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/12coolmuy/SubmitFit"></a>
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-green"></a>
  <img alt="Offline" src="https://img.shields.io/badge/works-100%25%20offline-0F9F6E">
</p>

# SubmitFit

**A free desktop app that makes your files fit an upload limit.** Drop in photos, scans, PDFs,
slide decks, recordings or videos, enter the limit (say *"each file under 2 MB"* or *"all of
it under 25 MB"*) and SubmitFit compresses everything to fit while keeping as much quality
as it can.

Most compressors shrink one file at a time and leave the maths to you. SubmitFit takes the
whole batch and **shares one size budget across all the files**. Bigger and more important
files get more of the budget. A file that compresses better than expected passes its
leftover bytes to the files still waiting. Everything runs **on your computer**: no
uploads, accounts, ads or tracking.

<p align="center">
  <img src="docs/img/result-light.png" alt="SubmitFit after compressing seven files from 99 MB to 14.5 MB under a 15 MB limit" width="88%">
</p>

## Features

- **Drag and drop files or folders.** Folder structure is kept in the output.
- **Per-file and total limits** in KB, MB or GB, or both at once.
- **Smart budget sharing.** The combined limit is split by size and priority, then
  recalculated after every file so leftover bytes are never wasted.
- **Priorities.** Mark the signed form as *Critical* and the holiday photos as *Low*.
- **Images:** JPEG, PNG, WebP, BMP, TIFF and GIF. SubmitFit lowers quality before it lowers
  resolution, keeps transparency, fixes camera rotation, and can convert to JPEG, WebP or PNG.
- **Video:** two-pass H.264 sized to a byte target. Resolution and frame rate are picked
  automatically, and it retries at a lower bitrate if the result is too big.
- **Audio:** AAC or MP3 at exactly the bitrate the target allows.
- **PDF:** a lossless clean-up first, then embedded scans and photos are re-encoded only as
  much as needed. Text and vector graphics stay crisp.
- **Word, PowerPoint and Excel** (.docx, .pptx, .xlsx and OpenDocument): embedded pictures are
  recompressed.
- **Warnings before you start** when a target is unrealistic ("this 10-minute video can't fit
  in 2 MB").
- **Before/after statistics** for each file and for the whole batch, with a live budget meter.
- **Optional metadata removal:** GPS location, camera info, author names, document properties.
- **Rename templates:** `{n}_{name}` gives `01_essay.pdf`, `02_photo.jpg`, and so on.
- **Export** to a new folder, a single ZIP, or next to the originals.
- **Presets** for email attachments, Discord, university assignments and government portals.
- **Light and dark mode.** Follows your system by default.
- **Never overwrites anything.** Originals are read-only to SubmitFit, and outputs always go to
  new file names.

## Download and install (Windows)

1. Go to the [**latest release**](https://github.com/12coolmuy/SubmitFit/releases/latest).
2. Download **`SubmitFit-windows-x64-with-ffmpeg.zip`** (recommended; includes FFmpeg for video
   and audio). If you already have FFmpeg installed, `SubmitFit-windows-x64.exe` on its own is enough.
3. Unzip and double-click **`SubmitFit.exe`**. No installer and no Python needed.

> The app isn't code-signed yet, so Windows SmartScreen may say *"Windows protected your PC"*.
> Click **More info → Run anyway**. You can check the download against `SHA256SUMS.txt` from the
> release, and every build comes from the public [release workflow](.github/workflows/release.yml).

### Run from source (Windows, macOS, Linux)

```bash
git clone https://github.com/12coolmuy/SubmitFit.git
cd SubmitFit
python -m pip install -r requirements.txt     # Python 3.10+
python -m submitfit
```

Video and audio need `ffmpeg` and `ffprobe` on your `PATH` (`winget install Gyan.FFmpeg`,
`brew install ffmpeg`, `sudo apt install ffmpeg`).

## How it works

1. **Plan.** SubmitFit reads each file's size and, for media, its duration. It then splits the
   budget: each file's share is proportional to *size × priority weight*. A file never gets more
   than its own size or the per-file limit, and never less than a rough minimum it could
   realistically reach. Shares freed up by those caps go to the other files.
2. **Compress.** PDFs and documents are processed first because their quality comes in coarse
   steps. Images come next. Audio and video go last, because their bitrate can be tuned precisely
   to use whatever budget is left. Each compressor searches for the *highest* quality that fits:
   - images: binary search over encoder quality, then downscaling only if needed;
   - video and audio: bitrate = target bytes ÷ duration, two-pass encoding, retries if over;
   - PDF and Office: a ladder of quality and resolution steps, binary-searched.
3. **Verify and export.** Every output's real size is checked against its limit, the batch total
   is checked against the combined limit, and the results go to new files (or a ZIP) with clear
   status labels: **Fits**, **Kept**, **Over limit** or **Failed**.

Sizes use decimal units (1 MB = 1,000,000 bytes) and keep a 2% safety margin, so results also
fit sites that count 1 MB as 1,048,576 bytes.

### Example run

These are real numbers from the screenshot above, using the synthetic demo set made by
`scripts/sample_files.py` (generated photos, a 4-page scanned PDF, a slide deck with 6
photos, a 90-second WAV and a 25-second 1080p video): **99.0 MB → 14.5 MB, all 7 files under
a 15 MB combined limit** (about 97% of the budget used). Your results will depend on your files.

<p align="center">
  <img src="docs/img/plan-dark.png" alt="Dark mode, showing per-file targets and a warning before compressing" width="88%">
</p>

## Privacy

- **No network access at all.** SubmitFit never connects to the internet: no telemetry, update
  checks, crash reporting or analytics.
- **No accounts, ads or cloud services.**
- **Your files stay where they are.** Processing happens in a private temporary folder that is
  deleted afterwards. Cancelling a job leaves nothing behind.
- **Originals are never modified or overwritten.**
- The only things SubmitFit stores are your preferences (theme, last limits, output folder),
  kept in the normal per-user settings location for your OS.

## Limitations

SubmitFit aims to be honest about what it can't do:

- **Windows is the supported platform.** The source runs on macOS and Linux, and the tests run
  on Ubuntu in CI, but there are no packaged builds for those yet.
- **The executable is not code-signed**, so SmartScreen will show a warning the first time.
- **Video output is always MP4 (H.264 + AAC)** and audio output is M4A (AAC) or MP3. Long
  videos take a while because of the two-pass encoding, and very small targets for long videos
  will look poor. SubmitFit warns you, but it can't work miracles.
- **PDFs:** only embedded raster images are recompressed. PDFs that are mostly text, vector
  graphics or fonts may barely shrink. Password-protected PDFs aren't supported, and images
  with unusual colour spaces or masks are left untouched.
- **Office files:** only embedded JPEG and PNG pictures are recompressed. Legacy `.doc`/`.ppt`/`.xls`
  files and EMF/WMF graphics are copied as they are.
- **Not supported yet:** animated GIFs (copied as-is), HEIC/HEIF, AVIF, camera RAW, and other
  file types like archives or executables (copied unchanged and counted against the budget).
- **The budget split is a heuristic.** Targets are estimates, so the result can land a little
  under the limit, and in rare cases a file comes out over its target. When that happens it's
  marked **Over limit** rather than hidden.
- **Presets are typical values, not official rules.** Always check the exact limit of the site
  you're uploading to.
- The `-with-ffmpeg` download contains GPL-licensed FFmpeg programs. See
  [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Building the executable yourself

```powershell
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest
pyinstaller --noconfirm SubmitFit.spec        # -> dist\SubmitFit.exe
dist\SubmitFit.exe --self-test report.json    # headless end-to-end check, exit code 0 = pass
```

## Contributing

Bug reports, well-sourced presets and pull requests are welcome. See
[CONTRIBUTING.md](CONTRIBUTING.md). Security issues: [SECURITY.md](SECURITY.md).
Release notes: [CHANGELOG.md](CHANGELOG.md).

## License

SubmitFit is [MIT licensed](LICENSE). It is built on Qt for Python (LGPL-3.0), Pillow,
pikepdf/qpdf and FFmpeg. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for details.
