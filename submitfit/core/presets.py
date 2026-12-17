"""Built-in presets.

These are *typical* limits, not official ones — portals change their rules, so the UI always
reminds people to check the exact limit of the site they are uploading to.
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import ExportMode, ImageFormat
from .units import UNITS


@dataclass(frozen=True)
class Preset:
    key: str
    name: str
    description: str
    per_file: int | None
    total: int | None
    image_format: ImageFormat = ImageFormat.AUTO
    export_mode: ExportMode = ExportMode.FOLDER


MB = UNITS["MB"]
KB = UNITS["KB"]

PRESETS: list[Preset] = [
    Preset("custom", "Custom", "Set your own limits.", None, None),
    Preset("email", "Email attachment", "Fits common 20–25 MB mail limits after attachment encoding overhead (~18 MB of files).",
           None, 18 * MB, ImageFormat.AUTO, ExportMode.FOLDER),
    Preset("discord", "Discord (free)", "10 MB per file, the default upload limit without Nitro.",
           10 * MB, None, ImageFormat.AUTO, ExportMode.FOLDER),
    Preset("university", "University assignment", "10 MB per file and 50 MB in total — common learning-platform settings.",
           10 * MB, 50 * MB, ImageFormat.JPEG, ExportMode.FOLDER),
    Preset("government", "Government portal", "2 MB per file, 10 MB in total — typical for online applications.",
           2 * MB, 10 * MB, ImageFormat.JPEG, ExportMode.FOLDER),
    Preset("government_strict", "Government portal (strict)", "500 KB per file — typical for ID photos and scanned documents.",
           500 * KB, None, ImageFormat.JPEG, ExportMode.FOLDER),
]


def get(key: str) -> Preset:
    for p in PRESETS:
        if p.key == key:
            return p
    raise KeyError(key)
