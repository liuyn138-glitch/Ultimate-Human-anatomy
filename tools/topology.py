"""Read-only per-FJ topology on exactly coincident OBJ positions. No geometric tolerance."""
import argparse
import csv
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hh.atlas import ARCHIVE, EXPECTED, ROI, members, read_obj, sha


def topology(vertices, faces):
    # Use Python floats from the source OBJ, before conversion to Blender float32.
    positions = {}
    ids = [positions.setdefault(tuple(xyz), len(positions)) for xyz in vertices]
    parent = list(range(len(positions)))

    def root(i):
        while i != parent[i]:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    counts, orientation = {}, {}
    used = set()
    collapsed = 0
    for face in faces:
        ring = [ids[i] for i in face]
        if len(set(ring)) != len(ring):
            collapsed += 1
            continue
        used.update(ring)
        a = ring[-1]
        for b in ring:
            edge = (a, b) if a < b else (b, a)
            counts[edge] = counts.get(edge, 0) + 1
            orientation[edge] = orientation.get(edge, 0) + (1 if a < b else -1)
            parent[root(b)] = root(a)
            a = b
    return dict(unique_positions=len(positions), edges=len(counts),
                unreferenced=len(positions) - len(used),
                components=sum(i == parent[i] for i in used),
                boundary_edges=sum(n == 1 for n in counts.values()),
                multi_face_edges=sum(n > 2 for n in counts.values()),
                misoriented_pairs=sum(n == 2 and orientation[k] != 0 for k, n in counts.items()),
                collapsed_faces=collapsed,
                euler=len(used) - len(counts) + len(faces) - collapsed)


def audit(build, raw):
    inventory = json.loads((build / "body_geometry.json").read_text(encoding="utf-8"))
    lock = json.loads((build / "sources.lock.json").read_text(encoding="utf-8"))
    if sha(raw / ARCHIVE) != lock[ARCHIVE]["sha256"]:
        raise ValueError("source digest mismatch")
    with zipfile.ZipFile(raw / ARCHIVE) as z:
        entries = members(z)
        if len(entries) != EXPECTED or entries.keys() != inventory.keys() or not ROI.keys() <= entries.keys():
            raise ValueError("unexpected geometry inventory")
        for fj, path in sorted(entries.items()):
            with z.open(path) as stream:
                vertices, faces = read_obj(stream)
            ref = inventory[fj]
            if (len(vertices), len(faces)) != (ref["vertices"], ref["faces"]):
                raise ValueError(f"source/scene counts differ for {fj}")
            yield dict(fj=fj, role=ROI[fj][1] if fj in ROI else "",
                       vertices=len(vertices), faces=len(faces),
                       index_components=ref["vertex_components"], index_boundary_edges=ref["boundary_edges"],
                       **topology(vertices, faces))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--raw", type=Path, default=Path("data/raw"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("choose a new file")
    rows = list(audit(args.build, args.raw))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for label, group in (("body", rows), ("renal", [r for r in rows if r["role"]])):
        print(label, len(group), {k: sum(r[k] for r in group) for k in list(rows[0])[2:]})


if __name__ == "__main__":
    main()
