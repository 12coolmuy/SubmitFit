"""Size units.

SubmitFit uses *decimal* units (1 KB = 1,000 bytes, 1 MB = 1,000,000 bytes) for limits.
Upload portals disagree on whether "MB" means 1,000,000 or 1,048,576 bytes; the decimal
value is the smaller of the two, so a file that fits a decimal limit fits either one.
"""

from __future__ import annotations

UNITS = {"B": 1, "KB": 1000, "MB": 1000 ** 2, "GB": 1000 ** 3}


def to_bytes(value: float, unit: str) -> int:
    unit = unit.upper()
    if unit not in UNITS:
        raise ValueError(f"Unknown unit: {unit}")
    if value < 0:
        raise ValueError("Size cannot be negative")
    return int(round(value * UNITS[unit]))


def human_size(num_bytes: int | float, precision: int = 1) -> str:
    """Format a byte count, e.g. 1530000 -> '1.5 MB'."""
    n = float(num_bytes)
    sign = "-" if n < 0 else ""
    n = abs(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1000 or unit == "GB":
            if unit == "B":
                return f"{sign}{int(n)} B"
            text = f"{n:.{precision}f}".rstrip("0").rstrip(".")
            return f"{sign}{text} {unit}"
        n /= 1000
    return f"{sign}{n:.{precision}f} GB"  # pragma: no cover


def percent_saved(before: int, after: int) -> float:
    if before <= 0:
        return 0.0
    return (1 - after / before) * 100
