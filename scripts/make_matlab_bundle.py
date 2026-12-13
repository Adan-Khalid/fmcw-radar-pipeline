"""Pack everything the MATLAB run needs into one zip, for a single upload to MATLAB Drive.

Writes data/export/fmcw_matlab_bundle.zip (git ignores data/ and *.zip). Inside, one top
folder fmcw-radar-pipeline/ keeps the repository's folder names:
  matlab/            the +fmcw package, studies, tests and run_all.m
  configs/           the radar, pipeline, interference and link-budget settings
  data/export/       matlab_crosscheck.mat, interference_crosscheck.mat and the recorded
                     frame with its label file (from export_for_matlab.py and
                     export_interference_for_matlab.py)
  reports/limits/    the Python limits that study_requirements compares with
  bundle_manifest.json   commit, date and a SHA-256 for every file, so
                         import_matlab_results.py can tell whether the results came
                         from the code that is in the repository now

In MATLAB Online: upload the zip to MATLAB Drive, then run it in tempdir (files written
inside MATLAB Drive can come out empty) and copy the results zip back:
  cd(tempdir); unzip('/MATLAB Drive/fmcw_matlab_bundle.zip'); cd fmcw-radar-pipeline/matlab;
  run_all; copyfile('../matlab_results.zip', '/MATLAB Drive/')

Usage: python scripts/make_matlab_bundle.py [--out data/export/fmcw_matlab_bundle.zip]
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TOP = "fmcw-radar-pipeline"
BUNDLE_NAME = "fmcw_matlab_bundle.zip"
REQUIRED_EXPORTS = ("matlab_crosscheck.mat", "interference_crosscheck.mat")
# The frame read by matlab/studies/study_real_frame.m
REAL_FRAME = ("2019_04_30_mlms000", "000100")
SKIP_CONFIGS = {"paths.yaml", "paths.local.yaml"}  # local folders, not needed by MATLAB
SKIP_SUFFIXES = {".asv", ".zip"}
TEXT_SUFFIXES = {".m", ".md", ".yaml", ".csv", ".json", ".txt"}


def sha256(path: Path) -> str:
    """SHA-256 of a file; text files with LF line ends, so a CRLF checkout matches too."""
    data = path.read_bytes()
    if path.suffix.lower() in TEXT_SUFFIXES:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def git_commit(root: Path) -> str:
    """Short commit of the repository, with '+changes' when tracked files differ from it."""
    try:
        head = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "-C", str(root), "status", "--porcelain", "--untracked-files=no"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return head + ("+changes" if dirty else "")


def collect_files(root: Path) -> list[Path]:
    """Files to pack, as paths relative to the repository root. Raises if data is missing."""
    export = root / "data" / "export"
    missing = [name for name in REQUIRED_EXPORTS if not (export / name).is_file()]
    seq, frame = REAL_FRAME
    frame_file = export / seq / "radar_raw_frame" / f"{frame}.mat"
    label_file = export / seq / "text_labels" / f"{int(frame):010d}.csv"
    missing += [str(p.relative_to(root)) for p in (frame_file, label_file) if not p.is_file()]
    if missing:
        raise FileNotFoundError(
            "missing in data/export: " + ", ".join(missing) + ". Run "
            "scripts/export_for_matlab.py and scripts/export_interference_for_matlab.py first."
        )

    files: list[Path] = []
    for p in sorted((root / "matlab").rglob("*")):
        if p.is_file() and p.suffix not in SKIP_SUFFIXES:
            files.append(p)
    for p in sorted((root / "configs").glob("*.yaml")):
        if p.name not in SKIP_CONFIGS:
            files.append(p)
    files += [export / name for name in REQUIRED_EXPORTS]
    for p in sorted(export.glob("*/radar_raw_frame/*.mat")):
        files.append(p)
    for p in sorted(export.glob("*/text_labels/*.csv")):
        files.append(p)
    files += sorted(p for p in (root / "reports" / "limits").glob("*.csv"))
    return [p.relative_to(root) for p in files]


def manifest(root: Path, rel_files: list[Path]) -> dict:
    return {
        "commit": git_commit(root),
        "created": dt.datetime.now().isoformat(timespec="seconds"),
        "files": {
            p.as_posix(): {"sha256": sha256(root / p), "bytes": (root / p).stat().st_size}
            for p in rel_files
        },
    }


def build_bundle(root: Path, out: Path) -> dict:
    """Write the zip and return its manifest."""
    rel_files = collect_files(root)
    info = manifest(root, rel_files)
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for rel in rel_files:
            z.write(root / rel, f"{TOP}/{rel.as_posix()}")
        z.writestr(f"{TOP}/bundle_manifest.json", json.dumps(info, indent=2))
    return info


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=REPO_ROOT / "data" / "export" / BUNDLE_NAME)
    args = ap.parse_args()
    try:
        info = build_bundle(REPO_ROOT, args.out)
    except FileNotFoundError as err:
        print(f"Not written: {err}")
        return 1
    size_mb = args.out.stat().st_size / 1e6
    print(
        f"Wrote {args.out} ({size_mb:.1f} MB, {len(info['files'])} files, commit {info['commit']})"
    )
    if info["commit"].endswith("+changes"):
        print(
            "Note: tracked files differ from the last commit; commit first if these "
            "results should match the repository."
        )
    print("Upload this one file to MATLAB Drive, then in MATLAB Online run (one line):")
    print(
        f"  cd(tempdir); unzip('/MATLAB Drive/{BUNDLE_NAME}'); cd {TOP}/matlab; run_all; "
        "copyfile('../matlab_results.zip', '/MATLAB Drive/')"
    )
    print("It runs in tempdir, because files written inside MATLAB Drive can come out empty.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
