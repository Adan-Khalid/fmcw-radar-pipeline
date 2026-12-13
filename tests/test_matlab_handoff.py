"""The MATLAB upload bundle and the import of the MATLAB results, on small synthetic files."""

import csv
import hashlib
import importlib.util
import json
import sys
import zipfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bundle = _load("make_matlab_bundle")
imr = _load("import_matlab_results")
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


def _write(path: Path, data: bytes | str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        data = data.encode("utf-8")
    path.write_bytes(data)


def _fake_repo(root: Path) -> None:
    _write(root / "matlab" / "run_all.m", "function run_all()\nend\n")
    _write(root / "matlab" / "+fmcw" / "rangeAxis.m", "function r = rangeAxis()\nend\n")
    _write(root / "matlab" / "run_all.asv", "autosave")
    _write(root / "configs" / "radar.yaml", "adc_samples: 128\n")
    _write(root / "configs" / "paths.local.yaml", "data_root: D:/private\n")
    export = root / "data" / "export"
    _write(export / "matlab_crosscheck.mat", b"mat1")
    _write(export / "interference_crosscheck.mat", b"mat2")
    _write(export / "2019_04_30_mlms000" / "radar_raw_frame" / "000100.mat", b"frame")
    _write(export / "2019_04_30_mlms000" / "text_labels" / "0000000100.csv", "uid,cls\n")
    _write(root / "reports" / "limits" / "radar_limits.csv", "quantity,value\nx,1\n")


def test_bundle_keeps_folder_names_and_skips_private_files(tmp_path):
    _fake_repo(tmp_path)
    out = tmp_path / "data" / "export" / bundle.BUNDLE_NAME
    info = bundle.build_bundle(tmp_path, out)
    with zipfile.ZipFile(out) as z:
        names = set(z.namelist())
        manifest = json.loads(z.read("fmcw-radar-pipeline/bundle_manifest.json"))
    top = "fmcw-radar-pipeline/"
    assert all(n.startswith(top) for n in names)
    for rel in (
        "matlab/run_all.m",
        "matlab/+fmcw/rangeAxis.m",
        "configs/radar.yaml",
        "data/export/matlab_crosscheck.mat",
        "data/export/interference_crosscheck.mat",
        "data/export/2019_04_30_mlms000/radar_raw_frame/000100.mat",
        "data/export/2019_04_30_mlms000/text_labels/0000000100.csv",
        "reports/limits/radar_limits.csv",
    ):
        assert top + rel in names
        sha = hashlib.sha256((tmp_path / rel).read_bytes()).hexdigest()
        assert manifest["files"][rel]["sha256"] == sha
    assert top + "configs/paths.local.yaml" not in names
    assert top + "matlab/run_all.asv" not in names
    assert not any(n.endswith(".zip") for n in names)
    assert info["files"] == manifest["files"]


def test_bundle_refuses_without_the_exported_frames(tmp_path):
    _fake_repo(tmp_path)
    (tmp_path / "data" / "export" / "interference_crosscheck.mat").unlink()
    with pytest.raises(FileNotFoundError, match="interference_crosscheck.mat"):
        bundle.build_bundle(tmp_path, tmp_path / "out.zip")


def _csv(rows: list[dict]) -> str:
    out = [",".join(rows[0])]
    out += [",".join(f'"{v}"' if "," in str(v) else str(v) for v in r.values()) for r in rows]
    return "\n".join(out) + "\n"


def _results(fail_study: str | None = None, toolbox: str = "SKIP") -> dict[str, bytes | str]:
    """What run_all.m writes to reports/matlab/, with numbers that agree with Python."""
    summary = [
        {
            "name": "test TestFmcwChain/limitsMatchHandCalculation",
            "status": "PASS",
            "key_number": "0.1",
            "unit": "s",
            "reason": "",
        },
        {
            "name": "test TestInterference/zeroRepair",
            "status": "PASS",
            "key_number": "0.2",
            "unit": "s",
            "reason": "",
        },
    ]
    for name in imr.REQUIRED_STUDIES:
        status = "FAIL" if name == fail_study else "PASS"
        summary.append(
            {
                "name": name,
                "status": status,
                "key_number": "1",
                "unit": "",
                "reason": "checked, all good",
            }
        )
    summary.append(
        {
            "name": "study_toolbox_crosscheck",
            "status": toolbox,
            "key_number": "",
            "unit": "",
            "reason": "toolbox not licensed",
        }
    )
    limits = imr.read_csv(REPO_ROOT / "reports" / "limits" / "radar_limits.csv")
    files: dict[str, bytes | str] = {
        "summary.csv": _csv(summary),
        "radar_limits_matlab.csv": _csv(
            [{"quantity": r["quantity"], "value": r["value"], "unit": r["unit"]} for r in limits]
        ),
        "crosscheck_python.csv": _csv(
            [
                {
                    "power_rel_diff": "2e-07",
                    "points_matlab": "2",
                    "points_python": "2",
                    "only_matlab": "0",
                    "only_python": "0",
                    "range_diff_m": "1e-06",
                    "speed_diff_mps": "1e-06",
                    "angle_diff_deg": "1e-05",
                    "pass": "1",
                }
            ]
        ),
        "real_frame_points.csv": _csv(
            [
                {
                    "frame": "100",
                    "rangeM": "5.0",
                    "azimuthDeg": "10.0",
                    "speedMps": "1.0",
                    "xM": "0",
                    "yM": "0",
                    "snrDb": "20",
                    "rangeBin": "23",
                    "dopplerBin": "140",
                },
                {
                    "frame": "100",
                    "rangeM": "9.0",
                    "azimuthDeg": "-5.0",
                    "speedMps": "-2.0",
                    "xM": "0",
                    "yM": "0",
                    "snrDb": "18",
                    "rangeBin": "41",
                    "dopplerBin": "60",
                },
            ]
        ),
        "sim_targets.csv": _csv(
            [
                {
                    "range_true_m": "6",
                    "range_est_m": "6.01",
                    "speed_true_mps": "-2",
                    "speed_est_mps": "-2.005",
                    "angle_true_deg": "-25",
                    "angle_est_deg": "-24.6",
                    "pass": "1",
                }
            ]
        ),
        "interference_crosscheck.csv": _csv(
            [
                {"check": "crossings, largest time difference (s)", "value": "0", "pass": "true"},
                {"check": "AR repair, relative difference", "value": "1e-07", "pass": "true"},
            ]
        ),
        "environment.csv": _csv(
            [
                {
                    "product": "MATLAB",
                    "version": "25.2.0.1 (R2025b)",
                    "release": "R2025b",
                    "available": "yes",
                    "used_by": "every test and study",
                },
                {
                    "product": "Phased Array System Toolbox",
                    "version": "",
                    "release": "",
                    "available": "no",
                    "used_by": "study_toolbox_crosscheck (records SKIP without it)",
                },
            ]
        ),
        "run_log.txt": "FMCW radar pipeline, MATLAB run\n",
        "bundle_manifest.json": json.dumps(
            {
                "commit": "abc1234",
                "files": {
                    # the bundle's checksum, which is the same for LF and CRLF checkouts
                    "matlab/run_all.m": {
                        "sha256": bundle.sha256(REPO_ROOT / "matlab" / "run_all.m")
                    }
                },
            }
        ),
    }
    for fig in imr.FIGURES:
        files[fig] = PNG
    return files


def _zip(path: Path, files: dict[str, bytes | str], prefix: str = "reports/matlab/") -> Path:
    with zipfile.ZipFile(path, "w") as z:
        for name, data in files.items():
            z.writestr(prefix + name, data)
        z.writestr("../outside.csv", "should not be written")
        z.writestr("matlab/run_all.m", "not a result file")
    return path


PY_POINTS = {
    "sequence": "2019_04_30_mlms000",
    "frame": 100,
    "settings": "final",
    "points": {(23, 140): (5.0, 1.0, 10.0), (41, 60): (9.0, -2.0, -5.0)},
}


def test_import_unpacks_only_result_files_and_passes(tmp_path, monkeypatch):
    monkeypatch.setattr(imr, "python_points", lambda: PY_POINTS)
    dest = tmp_path / "reports" / "matlab"
    _write(dest / "stale.png", PNG)
    names = imr.unpack(_zip(tmp_path / "r.zip", _results()), dest)
    assert "summary.csv" in names and "stale.png" not in names
    assert not (dest / "stale.png").exists()
    assert not (tmp_path / "outside.csv").exists()
    assert not (dest / "run_all.m").exists()
    c = imr.run_checks(dest)
    assert not c.failed, c.failed
    statuses = {r["check"]: r["status"] for r in c.rows}
    assert statuses["study_toolbox_crosscheck"] == "SKIP"
    assert statuses["real-frame points against Python"] == "PASS"
    assert statuses["run used the code in the repository"] == "PASS"


def test_import_flags_a_failed_study_moved_points_and_changed_code(tmp_path, monkeypatch):
    moved = dict(PY_POINTS, points={(23, 140): (5.01, 1.0, 10.0), (41, 61): (9.0, -2.0, -5.0)})
    monkeypatch.setattr(imr, "python_points", lambda: moved)
    files = _results(fail_study="study_interference")
    files["bundle_manifest.json"] = json.dumps(
        {"commit": "old", "files": {"matlab/run_all.m": {"sha256": "0" * 64}}}
    )
    dest = tmp_path / "res"
    imr.unpack(_zip(tmp_path / "r.zip", files, prefix="fmcw-radar-pipeline/reports/matlab/"), dest)
    failed = {r["check"] for r in imr.run_checks(dest).failed}
    assert failed == {
        "study_interference",
        "real-frame points against Python",
        "run used the code in the repository",
    }


def test_import_report_is_written(tmp_path, monkeypatch):
    monkeypatch.setattr(imr, "python_points", lambda: None)
    dest = tmp_path / "res"
    imr.unpack(_zip(tmp_path / "r.zip", _results()), dest)
    c = imr.run_checks(dest)
    imr.write_report(c, dest / "python_comparison.csv")
    with (dest / "python_comparison.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert {r["status"] for r in rows} <= {"PASS", "SKIP"}
    assert any(
        r["check"] == "real-frame points against Python" and r["status"] == "SKIP" for r in rows
    )


VER_OUTPUT = (
    "MATLAB Version: 25.2.0.1 (R2025b)\n"
    "MATLAB License Number: 1234567\n"
    "Operating System: Some OS 1.0\n"
    "MATLAB                         Version 25.2        (R2025b)\n"
    "Simulink                       Version 25.2        (R2025b)\n"
)


def test_import_refuses_licence_details_before_unpacking(tmp_path, monkeypatch):
    files = _results()
    files["run_log.txt"] = "FMCW radar pipeline, MATLAB run\n" + VER_OUTPUT
    rows = [
        {"product": name, "version": "25.2", "release": "R2025b", "available": "yes", "used_by": ""}
        for name in ("MATLAB", "Simulink", "Some Other Toolbox")
    ]
    files["environment.csv"] = _csv(rows)
    zip_path = _zip(tmp_path / "r.zip", files)
    dest = tmp_path / "res"
    with pytest.raises(imr.PrivateDetails) as err:
        imr.unpack(zip_path, dest)
    found = err.value.problems
    assert "run_log.txt: licence number" in found
    assert "run_log.txt: operating system or Java line of ver" in found
    assert "run_log.txt: list of installed products (output of ver)" in found
    assert any(p.startswith("environment.csv: 2 products besides MATLAB") for p in found)
    assert not any("1234567" in p for p in found)  # the number itself is never repeated
    assert not dest.exists()

    # The command line refuses the zip and leaves reports/matlab/ untouched.
    monkeypatch.setattr(imr, "RESULTS", tmp_path / "reports" / "matlab")
    monkeypatch.setattr(sys, "argv", ["import_matlab_results.py", str(zip_path)])
    assert imr.main() == 1
    assert not (tmp_path / "reports" / "matlab").exists()


def test_import_flags_licence_server_and_home_folders_on_disk(tmp_path, monkeypatch):
    monkeypatch.setattr(imr, "python_points", lambda: PY_POINTS)
    dest = tmp_path / "res"
    imr.unpack(_zip(tmp_path / "r.zip", _results()), dest)
    with (dest / "summary.csv").open("a", encoding="utf-8") as f:
        f.write(
            'note,SKIP,,,"checkout failed for 27000@licence-host.example, see /home/someone/x"\n'
        )
    problems = imr.private_details({"summary.csv": (dest / "summary.csv").read_bytes()})
    assert problems == [
        "summary.csv: licence file or licence server",
        "summary.csv: home-folder path",
    ]
    failed = {r["check"] for r in imr.run_checks(dest).failed}
    assert "no licence or private details" in failed


def test_checksums_ignore_line_endings_of_text_files(tmp_path):
    lf, crlf = tmp_path / "a.m", tmp_path / "b.m"
    lf.write_bytes(b"x = 1;\nend\n")
    crlf.write_bytes(b"x = 1;\r\nend\r\n")
    assert bundle.sha256(lf) == bundle.sha256(crlf) == imr.file_sha256(crlf)
    mat_lf, mat_crlf = tmp_path / "a.mat", tmp_path / "b.mat"
    mat_lf.write_bytes(b"\x00\n")
    mat_crlf.write_bytes(b"\x00\r\n")
    assert bundle.sha256(mat_lf) != bundle.sha256(mat_crlf)


def test_import_reports_empty_figures(tmp_path, monkeypatch):
    monkeypatch.setattr(imr, "python_points", lambda: PY_POINTS)
    files = _results()
    files[imr.FIGURES[0]] = b""
    dest = tmp_path / "res"
    imr.unpack(_zip(tmp_path / "r.zip", files), dest)
    c = imr.run_checks(dest)
    row = next(r for r in c.rows if r["check"] == "figures")
    assert row["status"] == "FAIL"
    assert f"empty (0 bytes): {imr.FIGURES[0]}" in row["detail"]
