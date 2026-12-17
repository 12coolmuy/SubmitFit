# Security policy

## Supported versions

Security fixes go into the latest release. Please update before reporting.

## Reporting a vulnerability

Please **do not open a public issue** for security problems. Use GitHub's private
[security advisory form](https://github.com/12coolmuy/SubmitFit/security/advisories/new) instead.
Include steps to reproduce and, if possible, a sample file.

You can expect an acknowledgement within 7 days and a fix or mitigation plan within 30 days for
confirmed issues.

## Scope and design notes

SubmitFit processes files that may come from untrusted sources, so the things we care most about are:

- **Malicious input files:** crashes, hangs or memory exhaustion from crafted images, PDFs, Office
  files or media. Image decoding is limited by Pillow's decompression-bomb protection
  (`MAX_IMAGE_PIXELS` = 300 MP).
- **File-system safety:** SubmitFit must never overwrite or modify an existing file. Outputs are
  written with exclusive-create semantics to paths that don't exist yet, and names are sanitised
  (reserved Windows names and path separators are stripped).
- **Subprocesses:** FFmpeg is started with an argument list (no shell), so file names can't inject commands.
- **No network:** SubmitFit makes no network connections. Any code that does is a bug.

Out of scope: vulnerabilities in third-party components (Qt, Pillow, qpdf, FFmpeg). Please report
those upstream, though we're glad to hear about them so we can update the bundled versions.

## Verifying downloads

Every release includes `SHA256SUMS.txt`. On Windows:

```powershell
Get-FileHash .\SubmitFit-windows-x64-with-ffmpeg.zip -Algorithm SHA256
```

The executables are built by the public GitHub Actions workflow in `.github/workflows/release.yml`.
