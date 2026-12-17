from pathlib import Path

import pytest

from submitfit.core.detect import detect_kind, expand_paths
from submitfit.core.models import Kind
from submitfit.core.naming import render_template, sanitize, unique_path
from submitfit.core.units import human_size, percent_saved, to_bytes


def test_to_bytes_decimal_units():
    assert to_bytes(1, "KB") == 1000
    assert to_bytes(2.5, "MB") == 2_500_000
    assert to_bytes(500, "kb") == 500_000
    with pytest.raises(ValueError):
        to_bytes(1, "XB")
    with pytest.raises(ValueError):
        to_bytes(-1, "MB")


def test_human_size():
    assert human_size(999) == "999 B"
    assert human_size(1500) == "1.5 KB"
    assert human_size(2_000_000) == "2 MB"
    assert human_size(12_345_678) == "12.3 MB"


def test_percent_saved():
    assert percent_saved(1000, 250) == 75
    assert percent_saved(0, 10) == 0


def test_template_tokens():
    assert render_template("{name}", stem="essay", index=0, count=3, kind="PDF") == "essay"
    assert render_template("{n}_{name}", stem="essay", index=4, count=12, kind="PDF") == "05_essay"
    assert render_template("Doc-{kind}", stem="x", index=0, count=1, kind="PDF") == "Doc-pdf"
    # Unknown tokens are kept literally, invalid characters replaced.
    assert render_template("{oops}:{name}", stem="a", index=0, count=1, kind="x") == "{oops}_a"


def test_sanitize_reserved_and_empty():
    assert sanitize("CON") == "_CON"
    assert sanitize("  ...  ") == "file"
    assert sanitize('a<b>c|d') == "a_b_c_d"


def test_unique_path(tmp_path: Path):
    p = tmp_path / "a.jpg"
    p.write_bytes(b"x")
    assert unique_path(p).name == "a (2).jpg"
    taken: set[str] = set()
    first = unique_path(tmp_path / "b.jpg", taken)
    second = unique_path(tmp_path / "b.jpg", taken)
    assert first.name == "b.jpg" and second.name == "b (2).jpg"


def test_detect_kind(tmp_path: Path):
    assert detect_kind(Path("a.JPG")) == Kind.IMAGE
    assert detect_kind(Path("a.mov")) == Kind.VIDEO
    assert detect_kind(Path("a.flac")) == Kind.AUDIO
    assert detect_kind(Path("a.pdf")) == Kind.PDF
    assert detect_kind(Path("a.docx")) == Kind.OFFICE
    assert detect_kind(Path("a.txt")) == Kind.OTHER


def test_expand_paths_walks_folders(tmp_path: Path):
    root = tmp_path / "Assignment"
    (root / "figures").mkdir(parents=True)
    (root / "essay.pdf").write_bytes(b"%PDF")
    (root / "figures" / "fig1.png").write_bytes(b"x")
    (root / ".hidden").write_bytes(b"x")
    single = tmp_path / "cover.jpg"
    single.write_bytes(b"x")
    out = expand_paths([root, single, single])
    rels = {p.name: rel for p, rel in out}
    assert rels == {"essay.pdf": "Assignment", "fig1.png": "Assignment/figures", "cover.jpg": ""}
