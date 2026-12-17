import hashlib
import zipfile
from pathlib import Path

from submitfit.core import engine
from submitfit.core.common import CancelToken
from submitfit.core.models import ExportMode, InputFile, Priority, Settings, Status

from .conftest import make_photo, needs_ffmpeg


def _digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _photos(tmp_path: Path, n=3):
    src = tmp_path / "in"
    src.mkdir()
    return [make_photo(src / f"img{i}.jpg", seed=i) for i in range(n)]


def test_total_budget_respected_and_originals_untouched(tmp_path: Path):
    files = _photos(tmp_path)
    before = {p: _digest(p) for p in files}
    total = 900_000
    s = Settings(total_limit=total, output_dir=tmp_path / "out")
    rep = engine.run([InputFile(p) for p in files], s)
    assert not rep.cancelled
    assert all(r.status == Status.FITS for r in rep.results), [r.status for r in rep.results]
    assert rep.total_after <= total
    assert rep.total_after > total * 0.7, "budget should be used, not wasted"
    assert rep.all_fit
    out_files = list(rep.output_path.iterdir())
    assert len(out_files) == 3
    assert sum(f.stat().st_size for f in out_files) == rep.total_after
    assert {p: _digest(p) for p in files} == before


def test_priority_affects_share(tmp_path: Path):
    files = _photos(tmp_path, 2)
    s = Settings(total_limit=500_000, output_dir=tmp_path / "out")
    rep = engine.run([InputFile(files[0], Priority.CRITICAL), InputFile(files[1], Priority.LOW)], s)
    a, b = rep.results
    assert a.after > b.after * 2


def test_per_file_limit(tmp_path: Path):
    files = _photos(tmp_path, 2)
    s = Settings(per_file_limit=200_000, output_dir=tmp_path / "out")
    rep = engine.run([InputFile(p) for p in files], s)
    assert all(r.after <= 200_000 for r in rep.results)


def test_zip_export_fits_total(tmp_path: Path):
    files = _photos(tmp_path)
    s = Settings(total_limit=700_000, export_mode=ExportMode.ZIP, output_dir=tmp_path / "out",
                 rename_template="{n}_{name}", archive_name="Submission")
    rep = engine.run([InputFile(p) for p in files], s)
    assert rep.output_path.name == "Submission.zip"
    assert rep.archive_size <= 700_000
    with zipfile.ZipFile(rep.output_path) as zf:
        assert sorted(zf.namelist()) == ["01_img0.jpg", "02_img1.jpg", "03_img2.jpg"]
        assert zf.testzip() is None


def test_never_overwrites_existing_outputs(tmp_path: Path):
    files = _photos(tmp_path, 1)
    out = tmp_path / "out"
    s = Settings(per_file_limit=300_000, output_dir=out, export_mode=ExportMode.ZIP, archive_name="x")
    r1 = engine.run([InputFile(files[0])], s)
    marker = r1.output_path.read_bytes()
    r2 = engine.run([InputFile(files[0])], s)
    assert r1.output_path != r2.output_path
    assert r1.output_path.read_bytes() == marker
    s.export_mode = ExportMode.FOLDER
    r3 = engine.run([InputFile(files[0])], s)
    r4 = engine.run([InputFile(files[0])], s)
    assert r3.output_path != r4.output_path


def test_beside_mode_adds_suffix(tmp_path: Path):
    files = _photos(tmp_path, 1)
    original = _digest(files[0])
    rep = engine.run([InputFile(files[0])], Settings(per_file_limit=300_000, export_mode=ExportMode.BESIDE))
    out = Path(rep.results[0].output_name)
    assert out.name == "img0_submitfit.jpg" and out.exists()
    assert _digest(files[0]) == original


def test_folder_structure_preserved(tmp_path: Path):
    files = _photos(tmp_path, 2)
    s = Settings(per_file_limit=400_000, output_dir=tmp_path / "out")
    rep = engine.run([InputFile(files[0], rel_dir="Trip"), InputFile(files[1], rel_dir="Trip/Day 2")], s)
    assert (rep.output_path / "Trip" / "img0.jpg").exists()
    assert (rep.output_path / "Trip" / "Day 2" / "img1.jpg").exists()


def test_uncompressible_file_copied_and_counted(tmp_path: Path):
    files = _photos(tmp_path, 1)
    txt = tmp_path / "in" / "notes.txt"
    txt.write_text("hello " * 20000)
    s = Settings(total_limit=400_000, output_dir=tmp_path / "out")
    rep = engine.run([InputFile(files[0]), InputFile(txt)], s)
    by_name = {r.source.name: r for r in rep.results}
    assert by_name["notes.txt"].status == Status.KEPT
    assert by_name["notes.txt"].after == txt.stat().st_size
    assert rep.total_after <= 400_000


def test_plan_warns_when_impossible(tmp_path: Path):
    big = tmp_path / "blob.bin"
    big.write_bytes(b"\0" * 3_000_000)
    p = engine.plan([InputFile(big)], Settings(per_file_limit=1_000_000))
    assert not p.feasible
    assert p.entries[0].warnings


def test_missing_and_broken_files_reported(tmp_path: Path):
    bad = tmp_path / "broken.jpg"
    bad.write_bytes(b"garbage")
    good = _photos(tmp_path, 1)[0]
    rep = engine.run([InputFile(bad), InputFile(tmp_path / "gone.pdf"), InputFile(good)],
                     Settings(per_file_limit=300_000, output_dir=tmp_path / "out"))
    st = {r.source.name: r.status for r in rep.results}
    assert st == {"broken.jpg": Status.FAILED, "gone.pdf": Status.FAILED, "img0.jpg": Status.FITS}


def test_cancel_exports_nothing(tmp_path: Path):
    files = _photos(tmp_path, 3)
    tok = CancelToken()

    class CB(engine.Callbacks):
        def file_finished(self, result):
            tok.cancel()

    out = tmp_path / "out"
    rep = engine.run([InputFile(p) for p in files], Settings(total_limit=500_000, output_dir=out), tok, CB())
    assert rep.cancelled and rep.output_path is None
    assert not out.exists() or not any(out.iterdir())


@needs_ffmpeg
def test_mixed_collection_under_shared_budget(tmp_path: Path, make_video, make_pdf, make_docx):
    files = [make_video(seconds=5), make_pdf(pages=2), make_docx(), _photos(tmp_path, 1)[0]]
    total = 1_500_000
    rep = engine.run([InputFile(p) for p in files], Settings(total_limit=total, export_mode=ExportMode.ZIP,
                                                            output_dir=tmp_path / "out"))
    assert all(r.status in (Status.FITS, Status.KEPT) for r in rep.results), [(r.source.name, r.status, r.error) for r in rep.results]
    assert rep.archive_size <= total
