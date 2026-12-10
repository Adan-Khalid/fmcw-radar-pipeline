"""Unpack the MATLAB results zip into reports/matlab/ and check it against the Python numbers.

matlab/run_all.m ends by writing matlab_results.zip (reports/matlab/ of the MATLAB run).
This script
  1. replaces the files in reports/matlab/ with the ones in the zip (CSV, PNG, TXT, JSON
     only; nothing outside reports/matlab/ is written),
  2. checks that every test and study passed (the toolbox CFAR study may be skipped),
  3. compares the MATLAB numbers with the Python ones: the radar limits, the cross-check
     frame's points (also against the real-frame study, which uses the same frame and
     settings), the simulated targets and the interference steps,
  4. checks that the run used the code that is in the repository now (bundle_manifest.json),
  5. writes reports/matlab/python_comparison.csv and prints PASS or FAIL.

Usage: python scripts/import_matlab_results.py [path/to/matlab_results.zip]
       python scripts/import_matlab_results.py --check-only   (reports/matlab/ as it is)
Without a path it looks for matlab_results.zip in Downloads, then in data/export/.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
import zipfile
from pathlib import Path, PurePosixPath

REPO_ROOT = Path(__file__).resolve().parents[1]
RESULTS = REPO_ROOT / "reports" / "matlab"
ALLOWED = {".csv", ".png", ".txt", ".json"}
REQUIRED_STUDIES = (
    "study_requirements",
    "study_simulated_frame",
    "study_real_frame",
    "study_crosscheck_python",
    "study_interference",
)
OPTIONAL_STUDIES = ("study_toolbox_crosscheck",)  # needs the Phased Array System Toolbox
FIGURES = (
    "link_budget_matlab.png",
    "sim_range_doppler.png",
    "real_range_doppler.png",
    "real_point_cloud.png",
    "interference_chirp_matlab.png",
)
# Tolerances, the same as in the MATLAB studies and the Python tests
LIMITS_REL = 1e-5
POINT_TOL = {"range_m": 1e-3, "speed_mps": 1e-3, "azimuth_deg": 0.05}
SIM_TOL = {"range": 0.05, "speed": 0.02, "angle": 1.5}
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class Checks:
    """Collects (check, status, value, limit, detail) rows."""

    def __init__(self) -> None:
        self.rows: list[dict] = []

    def add(self, check: str, ok: bool | None, value="", limit="", detail: str = "") -> None:
        status = "SKIP" if ok is None else ("PASS" if ok else "FAIL")
        self.rows.append(
            {
                "check": check,
                "status": status,
                "value": fmt(value),
                "limit": fmt(limit),
                "detail": detail,
            }
        )
        print(f"  {status:4}  {check}: {detail}")

    @property
    def failed(self) -> list[dict]:
        return [r for r in self.rows if r["status"] == "FAIL"]


def fmt(v) -> str:
    if isinstance(v, float):
        return "inf" if math.isinf(v) else f"{v:.6g}"
    return str(v)


def is_true(text: str) -> bool:
    return str(text).strip().lower() in {"1", "true", "yes"}


def read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def find_zip(arg: str | None) -> Path | None:
    if arg:
        return Path(arg)
    for p in (
        Path.home() / "Downloads" / "matlab_results.zip",
        REPO_ROOT / "data" / "export" / "matlab_results.zip",
    ):
        if p.is_file():
            return p
    return None


def unpack(zip_path: Path, dest: Path) -> list[str]:
    """Replace dest's result files with the zip's reports/matlab/ files. Returns the names."""
    with zipfile.ZipFile(zip_path) as z:
        members = []
        for info in z.infolist():
            parts = PurePosixPath(info.filename.replace("\\", "/")).parts
            if info.is_dir() or ".." in parts:
                continue
            # Keep the part after reports/matlab/ (the zip may have a folder above it).
            idx = [i for i in range(len(parts) - 1) if parts[i : i + 2] == ("reports", "matlab")]
            name_parts = parts[idx[-1] + 2 :] if idx else parts
            if len(name_parts) != 1 or Path(name_parts[0]).suffix.lower() not in ALLOWED:
                continue
            members.append((info, name_parts[0]))
        if not members:
            raise ValueError(f"{zip_path} holds no reports/matlab files")
        dest.mkdir(parents=True, exist_ok=True)
        for old in dest.iterdir():
            if old.is_file() and old.suffix.lower() in ALLOWED:
                old.unlink()
        for info, name in members:
            (dest / name).write_bytes(z.read(info))
    return sorted(name for _, name in members)


def check_summary(res: Path, c: Checks) -> None:
    f = res / "summary.csv"
    if not f.is_file():
        c.add("summary.csv", False, detail="missing: run_all did not finish")
        return
    rows = read_csv(f)
    status = {r["name"]: r["status"].strip().upper() for r in rows}
    tests = [r for r in rows if r["name"].startswith("test ")]
    failed_tests = [r["name"] for r in tests if r["status"].strip().upper() == "FAIL"]
    c.add(
        "MATLAB unit tests",
        bool(tests) and not failed_tests,
        len(tests),
        detail=f"{len(tests)} tests, failed: {', '.join(failed_tests) or 'none'}",
    )
    for name in REQUIRED_STUDIES:
        s = status.get(name, "missing")
        reason = next((r["reason"] for r in rows if r["name"] == name), "")
        c.add(name, s == "PASS", s, "PASS", reason)
    for name in OPTIONAL_STUDIES:
        s = status.get(name, "missing")
        reason = next((r["reason"] for r in rows if r["name"] == name), "")
        c.add(name, None if s == "SKIP" else s == "PASS", s, "PASS or SKIP", reason)
    others = [
        n
        for n, s in status.items()
        if s == "FAIL"
        and not n.startswith("test ")
        and n not in REQUIRED_STUDIES + OPTIONAL_STUDIES
    ]
    if others:
        c.add("other summary rows", False, detail="FAIL: " + ", ".join(others))


def check_limits(res: Path, c: Checks) -> None:
    mine, theirs = (
        res / "radar_limits_matlab.csv",
        REPO_ROOT / "reports" / "limits" / "radar_limits.csv",
    )
    if not mine.is_file():
        c.add("radar limits against Python", False, detail="radar_limits_matlab.csv missing")
        return
    py = {r["quantity"]: float(r["value"]) for r in read_csv(theirs)}
    worst, compared = 0.0, 0
    for r in read_csv(mine):
        if r["quantity"] in py:
            p = py[r["quantity"]]
            worst = max(worst, abs(float(r["value"]) - p) / max(abs(p), 1e-300))
            compared += 1
    c.add(
        "radar limits against Python",
        compared > 0 and worst < LIMITS_REL,
        worst,
        LIMITS_REL,
        f"{compared} limits, largest relative difference {worst:.2g}",
    )


def python_points() -> dict | None:
    """Points of the Python run stored in data/export/matlab_crosscheck.mat, if present."""
    f = REPO_ROOT / "data" / "export" / "matlab_crosscheck.mat"
    if not f.is_file():
        return None
    import scipy.io  # only needed here; the zip checks work without the data

    d = scipy.io.loadmat(f, squeeze_me=True, struct_as_record=False)
    p = d["python_points"]
    return {
        "sequence": str(d["sequence"]).strip(),
        "frame": int(d["frame_number"]),
        "settings": str(getattr(d["settings"], "name", "")).strip(),
        "points": {
            (int(rb) + 1, int(db) + 1): (float(r), float(v), float(a))
            for rb, db, r, v, a in zip(
                p.range_bin.ravel(),
                p.doppler_bin.ravel(),
                p.range_m.ravel(),
                p.speed_mps.ravel(),
                p.azimuth_deg.ravel(),
                strict=True,
            )
        },
    }


def compare_points(label: str, rows: list[dict], py: dict, c: Checks) -> None:
    mine = {
        (int(float(r["rangeBin"])), int(float(r["dopplerBin"]))): (
            float(r["rangeM"]),
            float(r["speedMps"]),
            float(r["azimuthDeg"]),
        )
        for r in rows
    }
    both = mine.keys() & py.keys()
    only_m, only_p = len(mine.keys() - both), len(py.keys() - both)
    d = [max((abs(mine[k][i] - py[k][i]) for k in both), default=math.inf) for i in range(3)]
    ok = only_m == 0 and only_p == 0 and all(d[i] < tol for i, tol in enumerate(POINT_TOL.values()))
    c.add(
        label,
        ok,
        len(mine),
        len(py),
        f"MATLAB {len(mine)} points, Python {len(py)}, only MATLAB {only_m}, only Python "
        f"{only_p}; largest differences {d[0]:.2g} m, {d[1]:.2g} m/s, {d[2]:.2g} deg",
    )


def check_crosscheck(res: Path, c: Checks, py: dict | None) -> None:
    f = res / "crosscheck_python.csv"
    if not f.is_file():
        c.add("cross-check frame", False, detail="crosscheck_python.csv missing")
    else:
        r = read_csv(f)[0]
        detail = (
            f"power map difference {float(r['power_rel_diff']):.2g} of the strongest "
            f"cell; points MATLAB {r['points_matlab']}, Python {r['points_python']}"
        )
        ok = is_true(r["pass"])
        if py is not None and int(float(r["points_python"])) != len(py["points"]):
            ok = False
            detail += f"; the export here has {len(py['points'])} Python points"
        c.add("cross-check frame (MATLAB study)", ok, float(r["power_rel_diff"]), 1e-4, detail)
    real = res / "real_frame_points.csv"
    if py is None:
        c.add(
            "real-frame points against Python",
            None,
            detail="data/export/matlab_crosscheck.mat not here, comparison skipped",
        )
    elif not real.is_file():
        c.add("real-frame points against Python", False, detail="real_frame_points.csv missing")
    elif (py["sequence"], py["frame"], py["settings"]) != ("2019_04_30_mlms000", 100, "final"):
        c.add(
            "real-frame points against Python",
            None,
            detail=f"the export is {py['sequence']} frame {py['frame']} with "
            f"{py['settings']}, not the real-frame study's frame",
        )
    else:
        compare_points("real-frame points against Python", read_csv(real), py["points"], c)


def check_simulated(res: Path, c: Checks) -> None:
    f = res / "sim_targets.csv"
    if not f.is_file():
        c.add("simulated targets", False, detail="sim_targets.csv missing")
        return
    rows = read_csv(f)
    err = {
        k: max(abs(float(r[f"{k}_est{u}"]) - float(r[f"{k}_true{u}"])) for r in rows)
        for k, u in (("range", "_m"), ("speed", "_mps"), ("angle", "_deg"))
    }
    ok = (
        bool(rows)
        and all(is_true(r["pass"]) for r in rows)
        and all(err[k] < SIM_TOL[k] for k in SIM_TOL)
    )
    c.add(
        "simulated targets",
        ok,
        err["range"],
        SIM_TOL["range"],
        f"{len(rows)} targets; largest errors {err['range']:.3g} m, {err['speed']:.3g} m/s, "
        f"{err['angle']:.3g} deg",
    )


def check_interference(res: Path, c: Checks) -> None:
    f = res / "interference_crosscheck.csv"
    if not f.is_file():
        c.add("interference steps", False, detail="interference_crosscheck.csv missing")
        return
    rows = read_csv(f)
    bad = [r["check"] for r in rows if not is_true(r["pass"])]
    c.add(
        "interference steps",
        bool(rows) and not bad,
        len(rows) - len(bad),
        len(rows),
        f"{len(rows) - len(bad)} of {len(rows)} steps agree with Python"
        + (f"; differ: {', '.join(bad)}" if bad else ""),
    )


def check_toolbox(res: Path, c: Checks) -> None:
    f = res / "toolbox_crosscheck.csv"
    if f.is_file():
        r = read_csv(f)[0]
        c.add(
            "toolbox CFAR (phased.CFARDetector2D)",
            is_true(r["pass"]),
            float(r["same_decision_share"]),
            1.0,
            f"same decision in {100 * float(r['same_decision_share']):.4f} % of {r['cells']} cells",
        )


def check_files(res: Path, c: Checks) -> None:
    missing = [n for n in FIGURES if not (res / n).is_file()]
    broken = [
        n for n in FIGURES if (res / n).is_file() and (res / n).read_bytes()[:8] != PNG_SIGNATURE
    ]
    c.add(
        "figures",
        not missing and not broken,
        len(FIGURES) - len(missing) - len(broken),
        len(FIGURES),
        "missing: "
        + (", ".join(missing) or "none")
        + "; not PNG: "
        + (", ".join(broken) or "none"),
    )
    log = res / "run_log.txt"
    c.add("run log", log.is_file() and log.stat().st_size > 0, detail="run_log.txt")
    env = res / "environment.csv"
    if env.is_file():
        rows = read_csv(env)
        c.add("MATLAB version recorded", bool(rows), detail=rows[0]["version"] if rows else "")
    else:
        c.add("MATLAB version recorded", False, detail="environment.csv missing")


def file_sha256(path: Path) -> str:
    """The same checksum as make_matlab_bundle.py: text files with LF line ends."""
    data = path.read_bytes()
    if path.suffix.lower() in {".m", ".md", ".yaml", ".csv", ".json", ".txt"}:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def check_manifest(res: Path, c: Checks) -> None:
    f = res / "bundle_manifest.json"
    if not f.is_file():
        c.add(
            "run used the code in the repository",
            None,
            detail="no bundle_manifest.json: files were not uploaded as the bundle",
        )
        return
    info = json.loads(f.read_text(encoding="utf-8"))
    changed = []
    for rel, meta in info["files"].items():
        if not rel.startswith(("matlab/", "configs/")):
            continue
        p = REPO_ROOT / rel
        if not p.is_file() or file_sha256(p) != meta["sha256"]:
            changed.append(rel)
    c.add(
        "run used the code in the repository",
        not changed,
        len(changed),
        0,
        f"bundle from commit {info.get('commit', '?')}; changed since: "
        + (", ".join(changed[:5]) or "none"),
    )


def run_checks(res: Path) -> Checks:
    c = Checks()
    check_summary(res, c)
    check_limits(res, c)
    check_crosscheck(res, c, python_points())
    check_simulated(res, c)
    check_interference(res, c)
    check_toolbox(res, c)
    check_files(res, c)
    check_manifest(res, c)
    return c


def write_report(c: Checks, path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["check", "status", "value", "limit", "detail"])
        w.writeheader()
        w.writerows(c.rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("zip", nargs="?", help="matlab_results.zip from the MATLAB run")
    ap.add_argument(
        "--check-only",
        action="store_true",
        help="check reports/matlab/ as it is, without unpacking",
    )
    args = ap.parse_args()

    if not args.check_only:
        zip_path = find_zip(args.zip)
        if zip_path is None or not zip_path.is_file():
            print(
                "matlab_results.zip not found in Downloads or data/export; pass its path:\n"
                "  uv run python scripts/import_matlab_results.py <folder>/matlab_results.zip"
            )
            return 2
        names = unpack(zip_path, RESULTS)
        print(f"Unpacked {len(names)} files from {zip_path} into {RESULTS}")

    print("Checks:")
    c = run_checks(RESULTS)
    write_report(c, RESULTS / "python_comparison.csv")
    n_pass = sum(r["status"] == "PASS" for r in c.rows)
    n_skip = sum(r["status"] == "SKIP" for r in c.rows)
    verdict = "FAIL" if c.failed else "PASS"
    print(f"\nMATLAB RESULTS: {verdict}  ({n_pass} pass, {len(c.failed)} fail, {n_skip} skipped)")
    print(f"Written: {RESULTS / 'python_comparison.csv'}")
    if c.failed:
        print("Failed: " + "; ".join(r["check"] for r in c.failed))
        print("The reasons are in reports/matlab/summary.csv and run_log.txt.")
    return 1 if c.failed else 0


if __name__ == "__main__":
    sys.exit(main())
