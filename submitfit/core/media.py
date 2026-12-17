"""Video and audio compression via FFmpeg.

Bitrate is derived from the byte target and the duration. Video uses two-pass H.264 for
accurate sizes; if the result still overshoots, the bitrate is scaled down and the encode
retried (up to three times).
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

from . import ffmpeg
from .common import CancelToken, CompressionError, ProgressFn, report
from .models import CompressOutcome, ProbeInfo

CONTAINER_OVERHEAD = 0.035     # fraction of the bitrate lost to MP4/M4A framing
MIN_VIDEO_KBPS = 40
MIN_AUDIO_KBPS = 8
MAX_ATTEMPTS = 4


def video_floor_bytes(info: ProbeInfo) -> int:
    kbps = MIN_VIDEO_KBPS + (24 if info.has_audio else 0)
    return int(info.duration * kbps * 1000 / 8 * (1 + CONTAINER_OVERHEAD)) + 16_000


def audio_floor_bytes(info: ProbeInfo) -> int:
    return int(info.duration * 12 * 1000 / 8 * (1 + CONTAINER_OVERHEAD)) + 4_000


def plan_video(info: ProbeInfo, target: int) -> dict:
    total_kbps = target * 8 / max(info.duration, 0.1) / 1000 * (1 - CONTAINER_OVERHEAD)
    if info.has_audio:
        if total_kbps > 2500:
            a = 128
        elif total_kbps > 1000:
            a = 96
        elif total_kbps > 400:
            a = 64
        elif total_kbps > 160:
            a = 48
        else:
            a = 32
        a = min(a, max(24, int(total_kbps * 0.3)))
    else:
        a = 0
    v = max(total_kbps - a, 1)
    if v >= 2500:
        max_h = 1080
    elif v >= 1200:
        max_h = 720
    elif v >= 600:
        max_h = 540
    elif v >= 300:
        max_h = 360
    else:
        max_h = 240
    height = info.height
    if height and height > max_h:
        height = max_h
    fps_cap = 30 if v < 1500 and info.fps > 31 else None
    return {"video_kbps": v, "audio_kbps": a, "height": height, "fps_cap": fps_cap, "total_kbps": total_kbps}


def video_quality_warning(info: ProbeInfo, target: int) -> str | None:
    if info.duration <= 0:
        return None
    p = plan_video(info, target)
    if p["video_kbps"] < MIN_VIDEO_KBPS:
        return "Target is too small for this video's length — it cannot realistically fit."
    if p["video_kbps"] < 250:
        return f"Very low bitrate (~{int(p['video_kbps'])} kbps): expect heavy blur. Consider trimming the video."
    if info.height and p["height"] < info.height:
        return f"Will be downscaled to {p['height']}p to fit."
    return None


def audio_quality_warning(info: ProbeInfo, target: int) -> str | None:
    if info.duration <= 0:
        return None
    kbps = target * 8 / info.duration / 1000 * (1 - CONTAINER_OVERHEAD)
    if kbps < MIN_AUDIO_KBPS:
        return "Target is too small for this audio's length — it cannot realistically fit."
    if kbps < 32:
        return f"Very low bitrate (~{int(kbps)} kbps): speech only, music will sound poor."
    return None


def _video_codec() -> tuple[str, list[str]]:
    enc = ffmpeg.encoders()
    if "libx264" in enc:
        return "libx264", ["-preset", "fast"]
    if "libopenh264" in enc:
        return "libopenh264", []
    return "mpeg4", []


def compress_video(src: Path, dst_stem: Path, target: int, info: ProbeInfo, *, strip_metadata: bool = True,
                   cancel: CancelToken | None = None, progress: ProgressFn = None) -> CompressOutcome:
    cancel = cancel or CancelToken()
    if not info.has_video:
        return compress_audio(src, dst_stem, target, info, strip_metadata=strip_metadata, cancel=cancel, progress=progress)
    if info.duration <= 0:
        raise CompressionError("Could not determine the video's duration.")
    size = Path(src).stat().st_size
    if size <= target and not strip_metadata:
        out = dst_stem.with_suffix(Path(src).suffix.lower())
        shutil.copyfile(src, out)
        report(progress, 1.0)
        return CompressOutcome(out, out.suffix, "Already within limit — original kept", kept_original=True)
    if size <= target and strip_metadata:
        out = dst_stem.with_suffix(Path(src).suffix.lower())
        try:
            ffmpeg.run(["-i", str(src), "-map", "0", "-c", "copy", "-map_metadata", "-1", "-map_chapters", "-1", str(out)],
                       duration=info.duration, cancel=cancel, on_progress=progress)
            if out.stat().st_size <= target:
                return CompressOutcome(out, out.suffix, "Metadata removed, streams copied without re-encoding")
        except CompressionError:
            pass
        out.unlink(missing_ok=True)

    codec, codec_opts = _video_codec()
    plan = plan_video(info, target)
    v_kbps = plan["video_kbps"]
    out = dst_stem.with_suffix(".mp4")
    best_note = ""
    with tempfile.TemporaryDirectory(prefix="submitfit-pass-") as tmp:
        passlog = str(Path(tmp) / "pass")
        for attempt in range(MAX_ATTEMPTS):
            cancel.check()
            v = max(int(v_kbps), 12)
            vf = []
            if plan["height"] and info.height and plan["height"] < info.height:
                vf.append(f"scale=-2:{plan['height']}")
            if plan["fps_cap"]:
                vf.append(f"fps={plan['fps_cap']}")
            vf.append("format=yuv420p")
            common = ["-i", str(src), "-map", "0:v:0", "-c:v", codec, *codec_opts, "-b:v", f"{v}k",
                      "-maxrate", f"{int(v * 1.5)}k", "-bufsize", f"{int(v * 2)}k", "-vf", ",".join(vf)]
            if strip_metadata:
                common += ["-map_metadata", "-1", "-map_chapters", "-1"]
            span0 = attempt / MAX_ATTEMPTS
            span1 = (attempt + 1) / MAX_ATTEMPTS if attempt else 0.9

            def prog(a: float, lo: float, hi: float) -> None:
                report(progress, lo + (hi - lo) * a)

            two_pass = codec in ("libx264", "mpeg4")
            if two_pass:
                null = os.devnull
                ffmpeg.run([*common, "-pass", "1", "-passlogfile", passlog, "-an", "-f", "mp4", null],
                           duration=info.duration, cancel=cancel,
                           on_progress=lambda a: prog(a, span0, span0 + (span1 - span0) / 2))
            audio = ["-map", "0:a:0?", "-c:a", "aac", "-b:a", f"{plan['audio_kbps']}k", "-ac", "2" if plan["audio_kbps"] >= 64 else "1"] \
                if info.has_audio else ["-an"]
            pass2 = ["-pass", "2", "-passlogfile", passlog] if two_pass else []
            ffmpeg.run([*common, *pass2, *audio, "-movflags", "+faststart", str(out)],
                       duration=info.duration, cancel=cancel,
                       on_progress=lambda a: prog(a, span0 + ((span1 - span0) / 2 if two_pass else 0), span1))
            actual = out.stat().st_size
            h = plan["height"] or info.height
            best_note = f"H.264 · {v} kbps video · {plan['audio_kbps']} kbps audio · {h}p" if info.has_audio \
                else f"H.264 · {v} kbps · {h}p"
            if actual <= target:
                break
            v_kbps = v * (target / actual) * 0.94
    report(progress, 1.0)
    return CompressOutcome(out, ".mp4", best_note)


def compress_audio(src: Path, dst_stem: Path, target: int, info: ProbeInfo, *, strip_metadata: bool = True,
                   cancel: CancelToken | None = None, progress: ProgressFn = None) -> CompressOutcome:
    cancel = cancel or CancelToken()
    if info.duration <= 0:
        raise CompressionError("Could not determine the audio duration.")
    src = Path(src)
    size = src.stat().st_size
    if size <= target and not strip_metadata:
        out = dst_stem.with_suffix(src.suffix.lower())
        shutil.copyfile(src, out)
        report(progress, 1.0)
        return CompressOutcome(out, out.suffix, "Already within limit — original kept", kept_original=True)

    is_mp3 = src.suffix.lower() == ".mp3"
    ext = ".mp3" if is_mp3 else ".m4a"
    codec = ["-c:a", "libmp3lame"] if is_mp3 and "libmp3lame" in ffmpeg.encoders() else ["-c:a", "aac"]
    if codec[1] == "aac":
        ext = ".m4a"
    kbps = target * 8 / info.duration / 1000 * (1 - CONTAINER_OVERHEAD)
    out = dst_stem.with_suffix(ext)
    note = ""
    for attempt in range(MAX_ATTEMPTS):
        cancel.check()
        k = int(min(max(kbps, MIN_AUDIO_KBPS), 320))
        if codec[1] == "libmp3lame":
            # MP3 only allows specific bitrates; pick the highest allowed <= k.
            allowed = [8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320]
            k = max([a for a in allowed if a <= k] or [8])
        extra = []
        if k < 48:
            extra += ["-ac", "1"]
        if k < 24:
            extra += ["-ar", "22050"]
        args = ["-i", str(src), "-map", "0:a:0", "-vn", *codec, "-b:a", f"{k}k", *extra]
        if strip_metadata:
            args += ["-map_metadata", "-1"]
        if ext == ".m4a":
            args += ["-movflags", "+faststart"]
        lo, hi = attempt / MAX_ATTEMPTS, (attempt + 1) / MAX_ATTEMPTS if attempt else 0.9
        ffmpeg.run([*args, str(out)], duration=info.duration, cancel=cancel,
                   on_progress=lambda a: report(progress, lo + (hi - lo) * a))
        actual = out.stat().st_size
        note = f"{'MP3' if ext == '.mp3' else 'AAC'} · {k} kbps" + (" · mono" if k < 48 else "")
        if actual <= target or k <= MIN_AUDIO_KBPS:
            break
        kbps = k * (target / actual) * 0.95
    if size <= target and out.stat().st_size > size:
        # Re-encoding only to drop metadata made it bigger; keep original instead.
        out.unlink(missing_ok=True)
        out = dst_stem.with_suffix(src.suffix.lower())
        shutil.copyfile(src, out)
        return CompressOutcome(out, out.suffix, "Already within limit — original kept", kept_original=True)
    report(progress, 1.0)
    return CompressOutcome(out, ext, note)
