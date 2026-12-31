"""Compare a metadata-only integration against the exact independently reviewed RC.
Run on local production outputs and the retrieved upstream release. No downloads.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hh.atlas import sha, EXPECTED, ROI
from hh.source_flags import object_label, source_props
from tools.receipt import verify

CLOUD = ROOT / "reports/claude/results/recheck"
RECEIPT = ROOT / "reports/codex/integration/release.json"
HOME = ROOT / "reports/codex/acceptance"
EXTENSION_COMMIT = "5382bd7a2a01b680b9788a8e6ee3e1b8eccd99e3"
CLOUD_COMMIT = "f9120139895d579c43e167a93b0e49e343232a4f"


def read(p):
    return json.loads(p.read_bytes())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def glb(path):
    with path.open("rb") as f:
        magic, v, size, n, typ = struct.unpack("<4sIII4s", f.read(20))
        require(magic == b"glTF" and v == 2 and size == path.stat().st_size and typ == b"JSON"
                and 0 < n <= min(10_000_000, size - 28), "GLB header")
        obj = json.loads(f.read(n))
        length, typ = struct.unpack("<I4s", f.read(8))
        require(typ == b"BIN\0" and size == 28+n+length and length > 0, "GLB buffer")
        return obj, hashlib.file_digest(f, "sha256").hexdigest()


def compare_metadata(before, after, items):
    old, old_binary = before
    new, new_binary = after
    require(old_binary == new_binary, "binary geometry changed")
    require({k: v for k, v in old.items() if k != "nodes"} ==
            {k: v for k, v in new.items() if k != "nodes"}, "changes outside nodes")
    changed = []
    seen = set()
    for a, b in zip(old["nodes"], new["nodes"], strict=True):
        fj = a["extras"]["hh_fj"]
        require(fj in items and fj not in seen, "GLB coverage or duplicate")
        seen.add(fj)
        expected = dict(a)
        extra = source_props(items[fj])
        if extra:
            require(not extra.keys() & a["extras"].keys(), "unexpected prior attributes")
            expected.update(name=object_label(items[fj]),
                            extras=dict(a["extras"], hh_zh=items[fj]["zh"], **extra))
            changed.append(fj)
        require(b == expected, "unexpected change in " + fj)
    require(seen == set(items), "missing GLB nodes")
    return dict(changed_fj=sorted(changed), identical_bin_sha256=old_binary, nodes=len(seen))


def same_scene_report(report, model, scope):
    require(report["scope"] == scope and report["scene"] == model.name == scope+".blend"
            and report["sha256"] == sha(model) and report["fixture"] is False
            and report["verdict"] == "PASS" and not report["problems"]
            and report["objects"] == (EXPECTED if scope == "body" else len(ROI))
            and report["frames"] == (0 if scope == "body" else 30)
            and report["blender"].startswith("5.3."), "wrong, stale or unsuccessful scene report")


def compare_audits(cloud, local, scope, folder, preflight=False):
    """Compare every independent check, even warnings and the known raw failure."""
    require(local["scope"] == cloud["scope"] == scope, "audit scope mismatch")
    require(cloud["checks"] and len(local["checks"]) == len(cloud["checks"]), "audit count mismatch")
    expect = "FAIL" if scope == "body" else "PASS"
    require(cloud["verdict"] == expect, "cloud report changed")
    require([row["code"] for row in cloud["checks"] if row["status"] == "FAIL"] ==
            (["G_PAIRS"] if scope == "body" else []), "unexpected cloud finding")
    require(all(i["status"] in {"PASS", "WARN", "FAIL", "NOT_APPLICABLE"} for i in cloud["checks"]),
            "incomplete independent checks")
    require(dict(Counter(r["status"] for r in local["checks"])) ==
            {k: v for k, v in local["counts"].items() if v}, "audit summary inconsistent")
    changed = []
    for a, b in zip(cloud["checks"], local["checks"], strict=True):
        code = a["code"]
        expected = dict(a)
        if code in {"S_BLEND", "L_PARSE"}:
            require(a["scope"] in {"renal.glb", "body.glb", scope+".blend"}, "wrong file type")
            expected["sha256"] = sha(folder/a["scope"])
        if code == "R_CHECKSUM":
            if preflight:
                require(b["code"] == "R_CHECKSUM" and b["status"] == "BLOCKED_ASSET"
                        and b["scope"] == "SHA256SUMS" and not (folder/"SHA256SUMS").exists(),
                        "preflight must be before packaging")
                changed.append("preflight: manifest not built")
                continue
            expected["files"] = len(verify(folder)) - 1
        require(expected == b, "unreviewed discrepancy for " + code + " " + a["scope"])
        if a != b:
            changed.append(code + " " + a["scope"])
    if not preflight:
        require(local["verdict"] == expect, "unexpected verdict")
    return dict(records=len(cloud["checks"]), counts=local["counts"], status=local["verdict"],
                differences=changed, failed=[v["code"] for v in local["checks"] if v["status"] == "FAIL"])


def compare_files(rc, build):
    old = read(RECEIPT)
    require(verify(rc) == {k: v["sha256"] for k, v in old["files"].items()},
            "use the reviewed public release")
    require(read(rc/"build.json")["source_commit"] == old["source_commit"], "commit mismatch")
    require(sha(rc/"renal.glb") == sha(build/"renal.glb"), "renal GLB changed")
    atlas = read(build/"atlas.json")
    items = {o["fj"]: o for o in atlas["items"]}
    delta = compare_metadata(glb(rc/"body.glb"), glb(build/"body.glb"), items)
    require(len(items) == EXPECTED and len(delta["changed_fj"]) == 21 and
            delta["changed_fj"] == sorted(atlas["audit"]["source_exceptions"]), "unreviewed warnings")
    identical = []
    with zipfile.ZipFile(rc/"HealthHub-reports.zip") as reports:
        for name in ("renal.csv", "summary.json", "experiments.json", "bindings.json", "renal.svg",
                     "body_build.json", "renal_build.json", "body_geometry.json", "renal_geometry.json",
                     "frames.json", "coordinates.json", "sources.lock.json"):
            require(reports.read(name) == (build/name).read_bytes(), "baseline changed: " + name)
            identical.append(name)
        for scope in ("body", "renal"):
            for ext in ("_verified.json", "_glb_verified.json"):
                name = scope + ext
                a, b = json.loads(reports.read(name)), read(build/name)
                for kind in ("blend", "glb"):
                    key = kind+"_sha256"
                    if key in a:
                        require(a[key] == sha(rc/(scope+"."+kind)), "stale old report")
                        a[key] = sha(build/(scope+"."+kind))
                require(a == b, "geometry, material or animation changed")
        original = json.loads(reports.read("atlas.json"))
        simple = read(build/"atlas.json")
        tips = simple["audit"].pop("source_exceptions")
        for a, b in zip(original["items"], simple["items"], strict=True):
            if a["fj"] in tips:
                require(b.pop("source_warning") == tips[a["fj"]], "wrong flag")
                b["zh"] = a["zh"]
        require(original == simple, "unreviewed atlas change")
    return dict(identical_files=identical+["renal.glb"], body_glb=delta,
                independent_candidate=old["tag"], independent_source=old["source_commit"],
                independent_review=CLOUD_COMMIT, independent_manifest=sha(rc/"SHA256SUMS"))


# Pinned module counts distinguish historical runs from the current reviewed suite.
# A new suite gets a separate profile after its source and tests have been inspected.
BASELINE = dict(atlas=31, conservation=18, cross_audit=2, fault_injection=12,
                identifiability=5, reference=27)
SUITES = {"cloud-rc": BASELINE, "v0.1.0": dict(BASELINE, regulation=16),
          "pr6": dict(BASELINE, regulation=20, self_intersection=4),
          "r2": dict(BASELINE, regulation=20, self_intersection=4, bayes=13),
          "r3": dict(BASELINE, regulation=20, self_intersection=4, bayes=13, artery=11, boileau=5),
          "r4": dict(BASELINE, regulation=20, self_intersection=4, bayes=13, artery=11, boileau=5, lumen=14)}
# Only the additional synthetic tests in the planning commit. No measured R5 stage.
SUITES["r5-pilot"] = dict(SUITES["r4"], renal_pulse=5)


def check_suite(obj, profile, *, preflight=False, complete=False):
    expected = {"unit/test_"+name: n for name, n in SUITES[profile].items()}
    stages = obj["stages"]
    core = {"atlas", "audit", "convergence", "cross_audit", "experiments",
            "faults", "identifiability", "scene"}
    if profile != "cloud-rc":
        core.add("r1")
    if profile in {"r2", "r3", "r4", "r5-pilot"}:
        core.add("r2")
    if profile in {"r3", "r4", "r5-pilot"}:
        core.add("r3")
    optional = {"svzerod": {"svzerod"}, "viewer": {"viewer/browser", "viewer/build", "viewer/unit"}}
    if profile in {"r3", "r4", "r5-pilot"}:
        optional["svoned"] = {"svoned"}
    if profile in {"r4", "r5-pilot"}:
        optional.update(r4={"r4"}, vmtk={"vmtk"})
    omissions = set(obj["not_run"])
    if profile in {"r4", "r5-pilot"}:
        require("r4" not in omissions or "vmtk" in omissions, "VMTK without CT study")
    require(omissions <= optional.keys() and not (complete and omissions), "missing independent stage")
    for task, group in optional.items():
        if task not in omissions:
            core.update(group)
    require(set(stages) == core | expected.keys(), "incorrect suite or missing stage")
    for module, count in expected.items():
        row = stages[module]
        require(row["tests"] == count and row["skipped"] == 0, "changed module: "+module)
    require(obj["unit_tests"] == sum(expected.values()) and obj["unit_tests_skipped"] == 0
            and obj["verdict"] == "PASS" and not obj["failed"], "incomplete regression")
    for name, row in stages.items():
        require((row["status"] == "PASS" and row["exit"] == 0) or
                (preflight and name == "atlas" and row["status"] == "INCOMPLETE" and row["exit"] == 3),
                "stage failed: "+name)
    require(obj["inputs"] == {name: sha(ROOT/name) for name in ("examples/renal.csv", "examples/summary.json")},
            "benchmark mismatch")


def check_r2_browser(report):
    """Require the reviewed 28 distinct cases on the real renal geometry."""
    require(report.get("schema") == "healthhub.claude.browser.v1"
            and report.get("passed") == 28 and report.get("failed") == 0
            and report.get("metrics", {}).get("assetTriangles") == 21062,
            "incomplete browser run or wrong asset")
    rows = report.get("results")
    require(isinstance(rows, list) and len(rows) == 28 and
            all(isinstance(r, dict) and isinstance(r.get("name"), str)
                and r.get("status") == "PASS" for r in rows),
            "missing or failed browser case")
    # Canonical names only. Timestamps and execution order may vary.
    ids = sorted(r["name"] for r in rows)
    raw = json.dumps(ids, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    require(len(set(ids)) == 28 and hashlib.sha256(raw).hexdigest() ==
            "d3e07cac8121245884214082d38ec33770714c94fc88a8ccdd92aa22af11b0aa",
            "browser case list changed: review required")


def audit_set(folder, body_dir, renal_dir, body_scene, preflight, profile, complete):
    result = {}
    for scope, local, report in (("body", body_dir, body_scene),
                                 ("renal", renal_dir/"atlas", renal_dir/"scene.json")):
        same_scene_report(read(report), folder/(scope+".blend"), scope)
        result[scope] = compare_audits(read(CLOUD/(scope+"_atlas.json")), read(local/"atlas_audit.json"),
                                       scope, folder, preflight)
    suite = read(renal_dir/"reproduction.json")
    reference = read(CLOUD/"reproduction.json")
    check_suite(reference, "cloud-rc", complete=True)
    check_suite(suite, profile, preflight=preflight, complete=complete)
    if profile in {"r2", "r3", "r4", "r5-pilot"} and "viewer" not in suite["not_run"]:
        check_r2_browser(read(renal_dir/"browser.json"))
    require(not reference["not_run"] and read(CLOUD/"browser.json")["passed"] == 28
            and not read(CLOUD/"body-viewer.json")["errors"], "cloud coverage")
    result["local_suite"] = profile
    result["local_tests"] = suite["unit_tests"]
    result["local_script_omissions"] = suite["not_run"]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ["rc", "build", "body", "renal", "body-scene", "out"]:
        parser.add_argument("--"+name, type=Path, required=True)
    parser.add_argument("--packaged", type=Path, help="Omit only during preflight, before SHA256SUMS exists")
    parser.add_argument("--suite", choices=("v0.1.0", "pr6", "r2", "r3", "r4", "r5-pilot"),
                        default="r2" if (ROOT/"validation/test_bayes.py").is_file() else "pr6",
                        help="Match a reviewed suite of 111, 119, 132, 148, 162 or 167 tests in order.")
    parser.add_argument("--complete", action="store_true", help="Require all optional stages including svoned from r3, plus r4/vmtk from r4")
    a = parser.parse_args()
    report = compare_files(a.rc, a.build)
    if a.packaged is not None:
        for model in ["body.blend", "renal.blend", "body.glb", "renal.glb"]:
            require(sha(a.packaged/model) == sha(a.build/model), "packaged model changed")
        report.update(manifest=sha(a.packaged/"SHA256SUMS"), files=len(verify(a.packaged)))
    report.update(
        preflight=a.packaged is None, raw_laterality="FAIL",
        local_replay=audit_set(a.packaged or a.build, a.body, a.renal, a.body_scene, a.packaged is None,
                               a.suite, a.complete))
    with a.out.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, indent=2, ensure_ascii=False, sort_keys=True)
        f.write("\n")
    print("Differences match the documented integration scope. Source G_PAIRS still fails.")


if __name__ == "__main__":
    main()
