"""Run the reviewed body audit with a bound on worker count and the correct Blender report.

An upstream anatomical discrepancy stays a nonzero exit status. Inspect the JSON
with compare_release.py before drawing a conclusion. Only pass trusted local inputs.
"""
import argparse
import os
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/"validation"))
from tools.compare_release import read, same_scene_report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--candidate", required=True, type=Path)
    p.add_argument("--scene-report", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--sources", type=Path)
    p.add_argument("--workers", type=int, choices=range(1, 9), default=4)
    opt = p.parse_args()
    same_scene_report(read(opt.scene_report), opt.candidate/"body.blend", "body")
    if opt.out.exists():
        raise ValueError("choose a new audit directory")
    import atlas_check
    # Limit private archive copies in spawned Windows processes. No changes to
    # the OS, evidence, checks, thresholds, verdicts or the independent source.
    count = min(opt.workers, os.cpu_count() or 1)
    atlas_check.os = SimpleNamespace(cpu_count=lambda: count)
    args = ["--scope", "body", "--candidate", str(opt.candidate), "--csv", str(ROOT/"examples/renal.csv"),
            "--scene-report", str(opt.scene_report), "--out", str(opt.out)]
    if opt.sources is not None:
        args += ["--sources", str(opt.sources)]
    return atlas_check.main(args)


if __name__ == "__main__":
    raise SystemExit(main())
