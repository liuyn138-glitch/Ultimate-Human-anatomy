"""Pinned offline research packaging and readback. No publication or network code."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
import argparse
import hashlib
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hh.atlas import CREDIT, LICENCE, sha
from research.renal_lumen.ports import read, record
from research.renal_lumen.surfaces import require
from tools.bundle_ports import source_guard, PROJECT, TAG as INPUT_TAG, LUMEN
from tools.privacy import scan
from tools.receipt import verify
from tools.audit_volume import NAMES, RESULTS, checked_paths, review
from tools.pack_volume_page import PAGE

TAG = "healthhub-renal-mesh-v0.2.0-alpha.1"
PACKAGE = "HealthHub-Tetrahedra.zip"
MANIFEST = "SHA256SUMS"
CREDIT_FILE = "ATTRIBUTION.txt"
PUBLIC = {PACKAGE, PAGE, MANIFEST, CREDIT_FILE, "batch.json"}
EVIDENCE = {"ports.json": LUMEN/"ports.json",
            **{key: RESULTS/key for key in ("FORMAT.txt","volumes.json","audit.json","face-flux.csv")}}
MEMBERS = NAMES | set(EVIDENCE) | {CREDIT_FILE}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def json_bytes(obj):
    return (json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False)+"\n").encode()


def provenance(source):
    evidence = list(EVIDENCE.values())+[RESULTS/"browser.json", LUMEN/"release.json"]
    for path in evidence:
        require(not path.is_symlink(), "unexpected link")
        blob = subprocess.check_output(["git","cat-file","blob",source+":"+path.relative_to(ROOT).as_posix()],
                                       cwd=ROOT)
        require(blob == path.read_bytes(), "working evidence differs from stated commit")
    summary, browser = read(RESULTS/"volumes.json"), read(RESULTS/"browser.json")
    require(sha(RESULTS/"volumes.json") == read(RESULTS/"audit.json")["source_sha256"]
            == browser["volume_report_sha256"] and sha(LUMEN/"ports.json") == summary["ports_sha256"]
            and browser["csv_sha256"] == sha(RESULTS/"face-flux.csv")
            and browser["faces_activated"] == 5952 and browser["phase_samples"] == 3840 and
            browser["errors_or_network_requests"] == [], "incomplete review")
    changes = ("IS-A 4.0. HealthHub changes: select, clip and resample four short segments, shrink\n"
               "section radii to 85% about section centroids, tetrahedralize, label external faces,\n"
               "project synthetic 2D fields, compare assignments and visualize. No endorsement implied.\n"
               "Unreviewed synthetic geometry. No patient data, physiological boundaries, 3D flow or medical use.\n")
    credit = (CREDIT+"\n"+LICENCE+"\nhttps://creativecommons.org/licenses/by/4.0/\n"
              "https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html\n"+changes+
              PROJECT+"/tree/"+source+"\n").encode()
    batch = dict(schema="healthhub.tetrahedra.v1", tag=TAG, source_commit=source,
                 source_url=PROJECT+"/tree/"+source, prerelease=True, upstream=INPUT_TAG,
                 upstream_files=summary["archives"], publication_scope=summary["status"],
                 exterior_triangles=24384, cap_triangles=5952, tetrahedra=214272, frame="BP3D-mm",
                 assets={PAGE:browser["page_sha256"], CREDIT_FILE:digest(credit)},
                 zip_members={**summary["files"], CREDIT_FILE:digest(credit),
                              **{k:sha(p) for k,p in EVIDENCE.items()}})
    require(set(batch["zip_members"]) == MEMBERS, "unapproved file names")
    return batch, credit


def read_zip(path, expected):
    """Validate the complete inventory and all member hashes before any extraction."""
    require(set(expected) == MEMBERS and not path.is_symlink(), "wrong profile")
    with ZipFile(path) as z:
        rows = z.infolist()
        require(len(rows) == len(MEMBERS) and {r.filename for r in rows} == MEMBERS
                and all(0 < r.file_size < 16*1024**2 and not r.is_dir() and
                        r.external_attr >> 28 == 8 and not r.flag_bits&1 for r in rows)
                and sum(r.file_size for r in rows) < 32*1024**2, "unexpected ZIP layout")
        data = {r.filename:z.read(r) for r in rows}
    require({k:digest(v) for k,v in data.items()} == expected, "altered ZIP contents")
    return data


def write_zip(path, contents):
    require(set(contents) == MEMBERS, "archive scope")
    with ZipFile(path, "x") as z:
        for key, raw in sorted(contents.items()):
            scan([raw])
            item = ZipInfo(key, (2026,12,31,0,0,0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            z.writestr(item, raw, compress_type=ZIP_DEFLATED, compresslevel=6)


def inspect(folder, source, manifest):
    require(sha(folder/MANIFEST) == manifest and set(verify(folder)) == PUBLIC, "batch mismatch")
    batch, credit = provenance(source)
    require((folder/"batch.json").read_bytes() == json_bytes(batch)
            and (folder/CREDIT_FILE).read_bytes() == credit and sha(folder/PAGE) == batch["assets"][PAGE],
            "receipt, source or app changed")
    return read_zip(folder/PACKAGE, batch["zip_members"])


def pack(src, meshes, app, dest):
    source_guard(src)
    batch, credit = provenance(src)
    checked_paths(meshes, read(RESULTS/"volumes.json"))
    require(app.name == PAGE and not app.is_symlink() and sha(app) == batch["assets"][PAGE],
            "page not reviewed")
    dest.mkdir(parents=True)
    write_zip(dest/PACKAGE, {CREDIT_FILE:credit, **{k:p.read_bytes() for k,p in EVIDENCE.items()},
                             **{k:(meshes/k).read_bytes() for k in NAMES}})
    for k, raw in [(CREDIT_FILE,credit), ("batch.json",json_bytes(batch)), (PAGE,app.read_bytes())]:
        scan([raw])
        with (dest/k).open("xb") as fp:
            fp.write(raw)
    with (dest/MANIFEST).open("x",encoding="ascii",newline="\n") as fp:
        for name in sorted(PUBLIC-{MANIFEST}):
            fp.write(sha(dest/name)+"  "+name+"\n")
    digest_file = sha(dest/MANIFEST)
    inspect(dest,src,digest_file)
    source_guard(src)
    print(TAG, len(PUBLIC), "assets", sum(p.stat().st_size for p in dest.iterdir()), "bytes")
    print(MANIFEST, digest_file)


def replay(src, download, trusted, assets, dest):
    items = inspect(download,src,trusted)
    meshes = dest/"meshes"
    meshes.mkdir(parents=True)
    for name in sorted(NAMES):
        with (meshes/name).open("xb") as f:
            f.write(items[name])
    with (dest/"face-flux.csv").open("xb") as f:
        f.write(items["face-flux.csv"])
    # Page is available for headless replay only after the pinned digest check.
    with (dest/PAGE).open("xb") as f:
        f.write((download/PAGE).read_bytes())
    require(sha(dest/PAGE) == read(RESULTS/"browser.json")["page_sha256"], "page changed")
    reviewed = review(meshes, assets, dest/"audit")
    require(reviewed == read(RESULTS/"audit.json"), "numeric replay differs from recorded build")
    result = dict(tag=TAG, commit=src, manifest=trusted, files=len(PUBLIC), members=len(items),
                  reviewed_faces=sum(f["faces"] for x in reviewed["segments"]
                                     for f in x["port_checks"].values()),
                  checked_cells=sum(x["topology"]["cells"] for x in reviewed["segments"]),
                  audit=sha(dest/"audit/audit.json"), page=sha(dest/PAGE))
    record(dest/"replay.json", result)
    print("Replay", sha(dest/"replay.json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest="action")
    build, check = sub.add_parser("pack"), sub.add_parser("check")
    for mode in (build, check):
        mode.add_argument("--source", required=True)
        mode.add_argument("--out", type=Path, required=True)
    for key in ("meshes", "app"):
        build.add_argument("--"+key, type=Path, required=True)
    for key in ("download", "assets"):
        check.add_argument("--"+key, type=Path, required=True)
    check.add_argument("--manifest", required=True)
    args = parser.parse_args()
    if args.action == "pack":
        pack(args.source, args.meshes, args.app, args.out)
    else:
        replay(args.source, args.download, args.manifest, args.assets, args.out)
