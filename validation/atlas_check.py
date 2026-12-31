"""Independent audit of anatomical metadata, geometry, exchange files and bindings.

    python validation/atlas_check.py --candidate DIR [--sources DIR] --out build/claude/atlas-01

DIR holds files from one GitHub release or one source commit; --sources holds the
official BodyParts3D archive and tables when the release lacks them. Without
--candidate only the checks that need no asset are run. Exit status: 0 all
checks passed, 1 at least one FAIL, 3 no failure but something is BLOCKED,
2 unusable arguments.

Statuses: PASS, FAIL, WARN (a property worth knowing that breaks no contract),
BLOCKED_ASSET, BLOCKED_TOOL, NOT_RUN, NOT_APPLICABLE. Evidence is "independent"
when recomputed here from primary data and "producer" when it only repeats a
statement made by the pipeline that built the asset.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import os
import sys
import zipfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path, PurePosixPath

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from check import prepare_output, write_json
from dataset import InputError
from mesh import Mesh, MeshError, audit_mesh, bounds, read_glb, read_obj

HERE = Path(__file__).resolve().parent
PASS, FAIL, WARN = "PASS", "FAIL", "WARN"
BLOCKED_ASSET, BLOCKED_TOOL = "BLOCKED_ASSET", "BLOCKED_TOOL"
NOT_RUN, NOT_APPLICABLE = "NOT_RUN", "NOT_APPLICABLE"

# Transcribed from docs/MODEL.md section 4, not from hh/atlas.py.
CONTRACT: dict[str, tuple[str, tuple[str, ...], str | None, str | None]] = {
    # role: (FMA concept, FJ components, side, bound CSV column)
    "abdominal_aorta": ("FMA3789", ("FJ1932",), None, None),
    "inferior_vena_cava": ("FMA10951", ("FJ3441", "FJ3659"), None, None),
    "kidney_L": ("FMA7205", ("FJ3145",), "L", "qin_ml_s"),
    "kidney_R": ("FMA7204", ("FJ3147",), "R", "qin_ml_s"),
    "renal_artery_L": ("FMA14753", ("FJ2046",), "L", "qin_ml_s"),
    "renal_artery_R": ("FMA14752", ("FJ2038",), "R", "qin_ml_s"),
    "renal_vein_L": ("FMA14336", ("FJ3477", "FJ3478"), "L", "qout_ml_s"),
    "renal_vein_R": ("FMA14335", ("FJ3577", "FJ3578"), "R", "qout_ml_s"),
}
ROLE_OF = {fj: role for role, (_, parts, _, _) in CONTRACT.items() for fj in parts}
SIDE_WORD = {"L": "left", "R": "right"}
WHOLE_BODY_COUNT = 2234
ARCHIVE = "isa_BP3D_4.0_obj_99.zip"
TABLES = ("isa_element_parts.txt", "isa_parts_list_e.txt", "isa_inclusion_relation_list.txt")
MAX_MEMBER = 1 << 31
GLB_TOLERANCE_MM = 1e-3  # float32 metres resolve about 1e-4 mm at body scale

CODES = {
    "A_UBERON": "合同中的 FMA 编号、名称、侧别与 UBERON 不符",
    "A_CONTRACT": "合同自身不是 8 结构 / 11 部件",
    "A_SCHEMA": "atlas.json 结构不符",
    "A_FIXTURE": "资产是合成夹具，不是参考解剖",
    "A_COUNT": "网格数量不符",
    "A_DUPLICATE_ID": "FJ 编号或成员路径重复",
    "A_MISSING_PART": "缺少肾区部件",
    "A_UNEXPECTED_PART": "合同外的部件带有肾区角色",
    "A_MAPPING": "FJ、FMA、角色对应关系不符",
    "A_LATERALITY_NAME": "名称中的侧别与角色不符",
    "A_AMBIGUOUS": "同一部件映射到多个目标概念",
    "A_COMPOSITE": "上级概念被当作额外几何",
    "A_ISA_GRAPH": "IS-A 关系有环或悬空",
    "A_UNMAPPED": "存在未映射的几何",
    "T_MAPPING": "官方表中的 FMA→FJ 与合同不符",
    "T_ATLAS": "atlas.json 的别名与官方表不符",
    "T_CHECKSUM": "官方输入的摘要与锁文件不符",
    "G_COVERAGE": "压缩包缺少目标网格",
    "G_PARSE": "网格无法解析",
    "G_HEADER": "OBJ 头中的编号与合同不符",
    "G_QUALITY": "退化面、重复面、零面积或孤立顶点",
    "G_NONMANIFOLD": "非流形边",
    "G_ORIENTATION": "面朝向不一致或整体朝内",
    "G_CLOSED": "表面不封闭",
    "G_SEAMS": "重复顶点造成的接缝与真实开口的区分",
    "G_DUPLICATE": "两个部件几何完全相同",
    "G_SIDE": "左右部件的几何位置与标签矛盾",
    "G_VOLUME": "网格体积与官方文件头所列体积相差超过 5%",
    "G_PAIRS": "全身左右成对结构的位置与标签矛盾",
    "G_MIRROR": "左右网格互为镜像，不是独立的解剖观察",
    "G_LUMEN": "外表面不能作为血管管腔",
    "L_PARSE": "GLB 无法解析",
    "L_COVERAGE": "GLB 部件集合不符",
    "L_IDENTITY": "节点名、FJ、FMA、角色不一致",
    "L_TRANSFORM": "节点变换含镜像或退化",
    "L_BOUNDS": "GLB 坐标与源网格不符",
    "L_SIDE": "GLB 中左右位置与标签矛盾",
    "L_INVENTORY": "GLB 的面数或包围盒与生产方几何清单不符",
    "L_SURFACE": "GLB 表面的开口、连通块与非流形边",
    "B_MAPPING": "信号绑定的部件或概念不符",
    "B_FIELD": "流入 / 流出字段或侧别绑定错误",
    "B_CONTEXT": "腹主动脉或下腔静脉被赋予流量",
    "B_FRAMES": "30 帧与采样步的映射错误",
    "F_FRAMES": "导出的逐帧数值与 CSV 不符",
    "F_COLOR": "逐帧颜色不等于规定色标",
    "P_BOUNDS": "生产方几何清单中的左右位置与标签矛盾",
    "P_GEOMETRY": "生产方几何清单的开口与连通性统计",
    "P_INDEX": "全身检索表的编号、侧别或肾区映射不符",
    "R_RECORD": "构建或回读记录不合要求",
    "R_CHECKSUM": "SHA256SUMS 不符",
    "S_BLEND": "独立检查 .blend 场景",
    "C_CONNECTIVITY": "血流连接关系",
}


class Audit:
    def __init__(self) -> None:
        self.records: list[dict] = []

    def add(self, code: str, status: str, scope: str = "", detail: object = None,
            evidence: str = "independent", **extra: object) -> None:
        record: dict = {"code": code, "status": status, "scope": scope, "evidence": evidence}
        if detail:
            record["detail"] = [str(d) for d in detail][:20] if isinstance(detail, (list, tuple)) else [str(detail)]
        record.update(extra)
        self.records.append(record)

    def verdict(self, code: str, problems: list[str], scope: str = "", bad: str = FAIL, **extra: object) -> None:
        self.add(code, bad if problems else PASS, scope, problems, **extra)


class Candidate:
    """Read-only view of a candidate directory and the bundles inside it.

    Archive members are read in memory by base name; nothing is ever extracted.
    """

    BUNDLES = ("HealthHub-reports.zip", "HealthHub-evidence.zip", "HealthHub-atlas.zip", "BodyParts3D-IS-A-inputs.zip")

    def __init__(self, root: Path, sources: Path | None = None) -> None:
        self.sources = {p.name: p for p in sources.iterdir() if p.name in (ARCHIVE, *TABLES)} if sources else {}
        if not root.is_dir():
            raise InputError(f"candidate directory {root} does not exist")
        self.root = root
        self.files = {p.name: p for p in sorted(root.rglob("*")) if p.is_file() and not p.is_symlink()}
        self.bundled: dict[str, tuple[Path, str]] = {}
        for name in self.BUNDLES:
            if name in self.files:
                with zipfile.ZipFile(self.files[name]) as archive:
                    for info in archive.infolist():
                        if not info.is_dir() and info.file_size < MAX_MEMBER:
                            self.bundled.setdefault(PurePosixPath(info.filename).name, (self.files[name], info.filename))

    def read(self, name: str) -> bytes | None:
        if name in self.files:
            return self.files[name].read_bytes()
        if name in self.bundled:
            path, member = self.bundled[name]
            with zipfile.ZipFile(path) as archive:
                return archive.read(member)
        return self.sources[name].read_bytes() if name in self.sources else None

    def json(self, name: str) -> dict | None:
        data = self.read(name)
        return None if data is None else json.loads(data.decode("utf-8"))


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def frame_step(frame: int, steps: int) -> int:
    """Frame f shows phase (f-1)/30; phase zero is the last sample of the cycle."""
    if not 1 <= frame <= 30 or steps % 30:
        raise ValueError("frame 1..30 and a step count divisible by 30 required")
    return (frame - 1) * steps // 30 or steps


# --------------------------------------------------------------------------
# Checks without assets
# --------------------------------------------------------------------------

def audit_contract(audit: Audit) -> None:
    parts = [fj for _, fjs, _, _ in CONTRACT.values() for fj in fjs]
    problems = []
    if len(CONTRACT) != 8 or len(parts) != 11 or len(set(parts)) != 11:
        problems.append(f"{len(CONTRACT)} structures, {len(set(parts))} distinct components")
    audit.verdict("A_CONTRACT", problems, "docs/MODEL.md", structures=len(CONTRACT), components=len(parts))

    evidence = json.loads((HERE / "data" / "uberon_renal.json").read_text(encoding="utf-8"))
    problems, links = [], []
    for role, (fma, _, side, _) in CONTRACT.items():
        term = evidence["terms"].get(fma)
        if term is None:
            problems.append(f"{fma} has no UBERON cross-reference")
            continue
        words = role.replace("_L", "").replace("_R", "").split("_")
        if not all(word in term["name"] for word in words):
            problems.append(f"{role}: {fma} is '{term['name']}' in UBERON")
        if side and not term["name"].startswith(SIDE_WORD[side]):
            problems.append(f"{role}: UBERON name '{term['name']}' is not on side {side}")
        for relation, _, target in term["relations"]:
            if relation in ("vessel_supplies_blood_to", "vessel_drains_blood_from"):
                links.append(f"{term['name']} {relation} {target}")
                if side and target != f"{SIDE_WORD[side]} kidney":
                    problems.append(f"{role}: {relation} {target}")
    for term in evidence["parents"].values():
        links += [f"{term['name']} {relation} {target}" for relation, _, target in term["relations"]]
    audit.verdict("A_UBERON", problems, f"UBERON {evidence['commit'][:10]}")
    audit.add("C_CONNECTIVITY", NOT_APPLICABLE, "geometry",
              ["血流连接只引用本体中的陈述，不由网格距离推断；BodyParts3D 网格不含拓扑"] + links)


# --------------------------------------------------------------------------
# atlas.json and official tables
# --------------------------------------------------------------------------

ATLAS_CODES = ("A_FIXTURE", "A_COUNT", "A_DUPLICATE_ID", "A_MISSING_PART", "A_UNEXPECTED_PART", "A_MAPPING",
               "A_LATERALITY_NAME", "A_AMBIGUOUS", "A_COMPOSITE", "A_UNMAPPED", "A_ISA_GRAPH")


def audit_atlas(audit: Audit, atlas: dict) -> bool:
    """Returns False when the index is too malformed for any dependent check."""
    items = atlas.get("items")
    required = {"fj", "member", "name", "fma", "role", "focus"}
    if atlas.get("schema") != "healthhub.atlas.v1" or not isinstance(items, list) or any(
            not isinstance(i, dict) or not required <= set(i) or not isinstance(i["fma"], list) for i in items):
        audit.add("A_SCHEMA", FAIL, "atlas.json", "schema or item fields differ from the contract")
        for code in ATLAS_CODES:
            audit.add(code, NOT_RUN, "atlas.json", "index malformed")
        return False
    audit.add("A_SCHEMA", PASS, "atlas.json")
    fixture = atlas.get("fixture") is not False
    audit.add("A_FIXTURE", WARN if fixture else PASS, "atlas.json",
              "synthetic fixture: results below say nothing about human anatomy" if fixture else None)
    count = len(items)
    problems = [] if atlas.get("mesh_count") == count else [f"mesh_count {atlas.get('mesh_count')}, {count} items"]
    if not fixture and count != WHOLE_BODY_COUNT:
        problems.append(f"{count} meshes, the locked IS-A 4.0 archive has {WHOLE_BODY_COUNT}")
    audit.verdict("A_COUNT", problems, "atlas.json", items=count)
    problems = []
    for name in ("fj", "member"):
        values = [i[name] for i in items]
        problems += [f"{name} {v} appears {values.count(v)} times" for v in sorted({v for v in values if values.count(v) > 1})]
    audit.verdict("A_DUPLICATE_ID", problems, "atlas.json")

    by_fj = {i["fj"]: i for i in items}
    missing = [f"{role}: {fj}" for role, (_, parts, _, _) in CONTRACT.items() for fj in parts if fj not in by_fj]
    audit.verdict("A_MISSING_PART", missing, "renal")
    audit.verdict("A_UNEXPECTED_PART", [f"{i['fj']} has role {i['role']}" for i in items
                                        if i["role"] and i["fj"] not in ROLE_OF], "renal")
    mapping, naming, ambiguous = [], [], []
    concepts = atlas.get("concepts", {})
    targets = {fma for fma, _, _, _ in CONTRACT.values()}
    for fj, role in ROLE_OF.items():
        item = by_fj.get(fj)
        if item is None:
            continue
        fma, _, side, _ = CONTRACT[role]
        if (item["role"], item["focus"]) != (role, fma) or fma not in item["fma"]:
            mapping.append(f"{fj}: role {item['role']}, focus {item['focus']}, aliases {item['fma']}; expected {role}/{fma}")
        if side:
            other = SIDE_WORD["R" if side == "L" else "L"]
            for label in {item["name"], str(concepts.get(fma, item["name"]))}:
                if SIDE_WORD[side] not in label.lower().split() or other in label.lower().split():
                    naming.append(f"{fj}: label '{label}' for role {role}")
        if len(targets & set(item["fma"])) > 1:
            ambiguous.append(f"{fj}: {sorted(targets & set(item['fma']))}")
    audit.verdict("A_MAPPING", mapping, "renal")
    audit.verdict("A_LATERALITY_NAME", naming, "renal")
    audit.verdict("A_AMBIGUOUS", ambiguous, "renal")
    # Parent concepts may appear as aliases, never as additional items.
    extra = [f"{i['fj']} duplicates {i['focus']}" for i in items
             if i["focus"] in targets and i["fj"] not in ROLE_OF]
    audit.verdict("A_COMPOSITE", extra, "renal")
    audit.verdict("A_UNMAPPED", [str(v) for v in atlas.get("unmapped", ["field missing"])], "atlas.json")
    audit_isa(audit, atlas.get("isa_edges", []), concepts)
    return True


def audit_isa(audit: Audit, edges: list, concepts: dict) -> None:
    children: dict[str, list[str]] = defaultdict(list)
    indegree: dict[str, int] = defaultdict(int)
    problems = []
    for parent, child in edges:
        children[parent].append(child)
        indegree[child] += 1
        indegree.setdefault(parent, 0)
    problems += [f"{node} is used in an edge but has no name" for node in indegree if node not in concepts][:5]
    ready, visited = [n for n, d in indegree.items() if d == 0], 0
    while ready:
        node = ready.pop()
        visited += 1
        for child in children[node]:
            indegree[child] -= 1
            if indegree[child] == 0:
                ready.append(child)
    if visited != len(indegree):
        problems.append(f"cycle among {len(indegree) - visited} concepts")
    audit.verdict("A_ISA_GRAPH", problems, "atlas.json", concepts=len(indegree), edges=len(edges))


def parse_table(data: bytes) -> list[list[str]]:
    rows = [line.split("\t") for line in data.decode("utf-8-sig").splitlines() if line.strip()]
    return [[cell.strip() for cell in row] for row in rows[1:]]


def audit_tables(audit: Audit, candidate: Candidate, atlas: dict | None) -> None:
    raw = {name: candidate.read(name) for name in TABLES}
    absent = [name for name, data in raw.items() if data is None]
    if absent:
        for code in ("T_MAPPING", "T_ATLAS"):
            audit.add(code, BLOCKED_ASSET, ", ".join(absent))
        return
    by_fma: dict[str, set[str]] = defaultdict(set)
    by_fj: dict[str, set[str]] = defaultdict(set)
    for fma, _, fj, *_ in parse_table(raw[TABLES[0]]):
        by_fma[fma].add(fj)
        by_fj[fj].add(fma)
    problems = [f"{fma}: table lists {sorted(by_fma.get(fma, ()))}, contract {sorted(parts)}"
                for fma, parts, _, _ in CONTRACT.values() if by_fma.get(fma, set()) != set(parts)]
    names = {row[0]: row[2] for row in parse_table(raw[TABLES[1]])}
    for role, (fma, _, side, _) in CONTRACT.items():
        if side and SIDE_WORD[side] not in names.get(fma, "").lower().split():
            problems.append(f"{fma} is named '{names.get(fma)}' in the parts list")
    many = sum(len(v) > 1 for v in by_fj.values())
    audit.verdict("T_MAPPING", problems, TABLES[0], geometry_ids=len(by_fj), concepts=len(by_fma),
                  geometry_with_several_concepts=many,
                  concepts_with_several_geometries=sum(len(v) > 1 for v in by_fma.values()))
    if atlas is None:
        audit.add("T_ATLAS", BLOCKED_ASSET, "atlas.json")
        return
    items = {i["fj"]: set(i["fma"]) for i in atlas.get("items", [])}
    problems = [f"{fj}: atlas {sorted(items.get(fj, ()))[:4]}, table {sorted(by_fj.get(fj, ()))[:4]}"
                for fj in sorted(set(items) | set(by_fj)) if items.get(fj) != by_fj.get(fj)]
    audit.verdict("T_ATLAS", problems, "atlas.json", compared=len(by_fj))


def audit_checksums(audit: Audit, candidate: Candidate) -> None:
    lock = candidate.json("sources.lock.json")
    if lock is None:
        audit.add("T_CHECKSUM", BLOCKED_ASSET, "sources.lock.json")
    else:
        for name in (ARCHIVE, *TABLES):
            data = candidate.read(name)
            if data is None:
                audit.add("T_CHECKSUM", BLOCKED_ASSET, name)
            elif name not in lock:
                audit.add("T_CHECKSUM", FAIL, name, "not listed in the lock file")
            else:
                same = digest(data) == lock[name]["sha256"]
                audit.add("T_CHECKSUM", PASS if same else FAIL, name, None if same else "digest differs", sha256=digest(data))
    sums = candidate.read("SHA256SUMS")
    if sums is None:
        audit.add("R_CHECKSUM", BLOCKED_ASSET, "SHA256SUMS")
        return
    problems, listed, absent = [], set(), []
    for line in sums.decode("ascii").splitlines():
        value, _, name = line.partition("  ")
        listed.add(name)
        path = candidate.files.get(name)
        if path is None:
            absent.append(f"{name} is listed but not available")
        elif digest(path.read_bytes()) != value:
            problems.append(f"{name} digest differs")
    problems += [f"{n} is not listed" for n in candidate.files if n not in listed and n != "SHA256SUMS"]
    audit.verdict("R_CHECKSUM", problems, "available files", files=len(listed) - len(absent))
    if absent:
        audit.add("R_CHECKSUM", BLOCKED_ASSET, "missing files", absent)


# --------------------------------------------------------------------------
# Geometry
# --------------------------------------------------------------------------

def center(box: list[list[float]]) -> list[float]:
    return [(a + b) / 2 for a, b in zip(*box)]


def side_problems(boxes: dict[str, list[list[float]]]) -> list[str]:
    """Laterality from geometry, using a landmark independent of L/R labels.

    In usual anatomy the abdominal aorta lies to the left of the inferior vena
    cava. That fixes the left direction along X, and every paired structure must
    agree. The documented +X = left convention is then checked separately.
    """
    def x_of(role: str) -> float | None:
        parts = [boxes[fj] for fj in CONTRACT[role][1] if fj in boxes]
        return sum(center(b)[0] for b in parts) / len(parts) if parts else None

    aorta, cava = x_of("abdominal_aorta"), x_of("inferior_vena_cava")
    problems = []
    if aorta is None or cava is None or aorta == cava:
        problems.append("aorta/vena cava landmark unavailable")
        left = 1.0
    else:
        left = math.copysign(1.0, aorta - cava)
        if left < 0:
            problems.append("aorta lies at smaller X than the vena cava, against +X = left")
    for organ in ("kidney", "renal_artery", "renal_vein"):
        a, b = x_of(f"{organ}_L"), x_of(f"{organ}_R")
        if a is not None and b is not None and (a - b) * left <= 0:
            problems.append(f"{organ}: left at X={a:.2f}, right at X={b:.2f} contradicts the aorta/vena cava landmark")
    return problems


_archive: zipfile.ZipFile | None = None


def _open_archive(data: bytes) -> None:
    global _archive
    _archive = zipfile.ZipFile(io.BytesIO(data))


def _measure(item: tuple[str, str]) -> tuple[str, dict | None, dict | str]:
    """Metrics and header of one member, or None and the reason it cannot be read."""
    fj, member = item
    try:
        mesh = read_obj(_archive.read(member))  # type: ignore[union-attr]
        return fj, audit_mesh(mesh), mesh.header
    except (MeshError, UnicodeDecodeError) as error:
        return fj, None, str(error)


def measure_all(data: bytes, members: list[tuple[str, str]]) -> list[tuple[str, dict | None, dict | str]]:
    """Large archives are analysed in parallel; the order of results is fixed."""
    if len(members) < 50:
        _open_archive(data)
        return [_measure(m) for m in members]
    with ProcessPoolExecutor(os.cpu_count(), initializer=_open_archive, initargs=(data,)) as pool:
        return list(pool.map(_measure, members, chunksize=8))


def audit_geometry(audit: Audit, candidate: Candidate, scope: str) -> dict[str, dict]:
    """Renal source meshes by default; every mesh of the archive with scope body."""
    codes = ("G_COVERAGE", "G_PARSE", "G_HEADER", "G_QUALITY", "G_NONMANIFOLD", "G_ORIENTATION",
             "G_CLOSED", "G_DUPLICATE", "G_SIDE")
    data = candidate.read(ARCHIVE)
    if data is None:
        for code in codes:
            audit.add(code, BLOCKED_ASSET, ARCHIVE)
        return {}
    metrics: dict[str, dict] = {}
    parse, header = [], []
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members: dict[str, list[str]] = defaultdict(list)
        for info in archive.infolist():
            path = PurePosixPath(info.filename)
            if path.suffix.lower() == ".obj" and "__MACOSX" not in path.parts and info.file_size < MAX_MEMBER:
                members[path.stem].append(info.filename)
        problems = [f"{fj} absent" for fj in ROLE_OF if fj not in members]
        problems += [f"{fj} stored {len(v)} times" for fj, v in members.items() if len(v) > 1]
        if scope == "body" and candidate.json("atlas.json"):
            listed = {i["fj"] for i in candidate.json("atlas.json")["items"]}  # type: ignore[index]
            problems += [f"{fj} is in the archive but not in atlas.json" for fj in sorted(set(members) - listed)]
            problems += [f"{fj} is in atlas.json but not in the archive" for fj in sorted(listed - set(members))]
    wanted = sorted(members if scope == "body" else set(ROLE_OF) & set(members))
    for fj, measured, found in measure_all(data, [(fj, members[fj][0]) for fj in wanted]):
        if measured is None:
            parse.append(f"{fj}: {found}")
            continue
        metrics[fj] = measured
        try:
            measured["stated_volume_cm3"] = float(found.get("Volume(cm3)", ""))
        except ValueError:
            measured["stated_volume_cm3"] = None
        stated = found.get("Concept ID"), found.get("File ID")
        if stated[1] not in (None, "", fj) or (fj in ROLE_OF and stated[0] and stated[0] != CONTRACT[ROLE_OF[fj]][0]):
            header.append(f"{fj}: header says {stated}")
    audit.verdict("G_COVERAGE", problems, ARCHIVE, meshes=len(members))
    audit.verdict("G_PARSE", parse, scope, parsed=len(metrics))
    audit.verdict("G_HEADER", header, scope)

    def listing(test) -> list[str]:
        return [text for fj, m in metrics.items() if (text := test(m)) and (text := f"{fj}: {text}")]

    audit.verdict("G_QUALITY", listing(lambda m: ", ".join(
        f"{k}={m[k]}" for k in ("degenerate_faces", "duplicate_faces", "zero_area_triangles", "unreferenced_vertices") if m[k])),
        scope, bad=WARN)
    audit.verdict("G_NONMANIFOLD", listing(lambda m: m["nonmanifold_edges"] and f"{m['nonmanifold_edges']} edges"), scope, bad=WARN)
    audit.verdict("G_CLOSED", listing(lambda m: m["boundary_edges"] and f"{m['boundary_edges']} boundary edges"), scope, bad=WARN)
    audit.verdict("G_ORIENTATION", listing(
        lambda m: (m["misoriented_edges"] and f"{m['misoriented_edges']} misoriented edges")
        or (m["inward_components"] and f"{m['inward_components']} of {m['components']} components face inwards")), scope, bad=WARN)
    if metrics:
        audit.add("G_SEAMS", PASS, scope, [
            f"{sum(m['boundary_edges_stored'] > 0 for m in metrics.values())} meshes with "
            f"{sum(m['boundary_edges_stored'] for m in metrics.values())} boundary edges as stored; "
            f"{sum(m['boundary_edges'] > 0 for m in metrics.values())} meshes with "
            f"{sum(m['boundary_edges'] for m in metrics.values())} after merging identical coordinates"],
            meshes=len(metrics), closed=sum(m["closed"] for m in metrics.values()))
    seen: dict[str, str] = {}
    twins = []
    for fj, m in metrics.items():
        if m["digest"] in seen:
            twins.append(f"{fj} equals {seen[m['digest']]}")
        seen.setdefault(m["digest"], fj)
    stated = {fj: abs(abs(m["signed_volume"]) / 1000 / m["stated_volume_cm3"] - 1) for fj, m in metrics.items() if m["stated_volume_cm3"]}
    if stated:
        far = sorted((gap, fj) for fj, gap in stated.items() if gap > 0.05)[::-1]
        audit.add("G_VOLUME", WARN if far else PASS, scope, [f"{fj}: {100 * gap:.1f}%" for gap, fj in far], compared=len(stated),
                  within_0_1_percent=sum(g < 1e-3 for g in stated.values()), within_1_percent=sum(g < 1e-2 for g in stated.values()),
                  over_5_percent=len(far), renal={fj: stated[fj] for fj in ROLE_OF if fj in stated})
    # Shared geometry inside the renal contract would double count a structure.
    renal = [t for t in twins if any(word in ROLE_OF for word in t.split())]
    audit.verdict("G_DUPLICATE", renal or twins, scope, bad=FAIL if renal else WARN)
    if scope == "body":
        audit_pairs(audit, candidate, metrics)
    audit.verdict("G_SIDE", side_problems({fj: metrics[fj]["bounds"] for fj in ROLE_OF if fj in metrics}), "renal")
    return metrics


def audit_pairs(audit: Audit, candidate: Candidate, metrics: dict[str, dict]) -> None:
    """Whole-body laterality: each left part must lie to the left of its right twin.

    Names come from the official element table: the most specific concept that
    states a side. A pair fails only when both parts lie clearly (over 2 mm) on the
    opposite side of the midline; other reversals near the midline are inconclusive.
    """
    raw = candidate.read(TABLES[0])
    if raw is None:
        audit.add("G_PAIRS", BLOCKED_ASSET, TABLES[0])
        return
    size: dict[str, int] = defaultdict(int)
    sided: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for fma, name, fj, *_ in parse_table(raw):
        size[fma] += 1
        words = name.lower().split()
        if ("left" in words) != ("right" in words):
            sided[fj].append((fma, name.lower()))
    groups: dict[str, dict[str, list[str]]] = defaultdict(lambda: {"left": [], "right": []})
    for fj, concepts in sided.items():
        if fj in metrics:
            _, name = min(concepts, key=lambda c: (size[c[0]], -len(c[1]), c[1]))
            side = "left" if "left" in name.split() else "right"
            groups[" ".join(w for w in name.split() if w != side)][side].append(fj)
    wrong, unclear, pairs = [], [], 0
    for name, both in sorted(groups.items()):
        if not both["left"] or not both["right"]:
            continue
        pairs += 1
        left, right = (sum(center(metrics[fj]["bounds"])[0] for fj in both[s]) / len(both[s]) for s in ("left", "right"))
        if left <= right:
            text = f"{name}: left {', '.join(both['left'])} at X={left:.1f}, right {', '.join(both['right'])} at X={right:.1f}"
            (wrong if left < -2 and right > 2 else unclear).append(text)
    audit.verdict("G_PAIRS", wrong, TABLES[0], pairs=pairs, inconclusive=unclear)
    mirrored = []
    twins = [(fj, fj + "M") for fj in metrics if fj + "M" in metrics]
    for a, b in twins:
        p, q = metrics[a]["bounds"], metrics[b]["bounds"]
        gap = max(abs(p[0][0] + q[1][0]), abs(p[1][0] + q[0][0]), *(abs(p[i][j] - q[i][j]) for i in (0, 1) for j in (1, 2)))
        if gap < 0.1 and metrics[a]["faces"] == metrics[b]["faces"]:
            mirrored.append(a)
    audit.add("G_MIRROR", WARN if mirrored else PASS, f"{len(twins)} FJ/FJ-M pairs",
              [f"{len(mirrored)} of {len(twins)} FJ/FJ-M pairs have equal face counts and bounds mirrored about X=0 within 0.1 mm"] if twins else None,
              mirrored=len(mirrored), pairs=len(twins))


def audit_lumen(audit: Audit, metrics: dict[str, dict], source: str) -> None:
    """A closed outer surface has no inlet, outlet or wall; say so explicitly."""
    vessels = [fj for fj, role in ROLE_OF.items() if fj in metrics and "kidney" not in role]
    if not vessels:
        audit.add("G_LUMEN", BLOCKED_ASSET, "vessels")
        return
    audit.add("G_LUMEN", WARN, f"vessels in {source}", [
        f"{fj}: {'closed outer surface, no inlet or outlet' if metrics[fj]['closed'] else 'open or non-manifold surface'}, "
        f"{metrics[fj]['components']} component(s)" for fj in vessels] + [
        "wall thickness, lumen and caps are not annotated; not usable for CFD without a separate lumen model"],
        cfd_ready=False)


def audit_glb(audit: Audit, candidate: Candidate, name: str, metrics: dict[str, dict],
              expected: set[str] | None) -> dict[str, dict]:
    """Returns our own surface metrics of the renal parts, in native millimetres."""
    data = candidate.read(name)
    codes = ("L_PARSE", "L_COVERAGE", "L_IDENTITY", "L_TRANSFORM", "L_BOUNDS", "L_SIDE", "L_INVENTORY", "L_SURFACE")
    if data is None:
        for code in codes:
            audit.add(code, BLOCKED_ASSET, name)
        return {}
    try:
        document, nodes = read_glb(data)
    except (MeshError, KeyError, IndexError, TypeError, ValueError) as error:
        audit.add("L_PARSE", FAIL, name, str(error))
        for code in codes[1:]:
            audit.add(code, NOT_RUN, name)
        return {}
    audit.add("L_PARSE", PASS, name, sha256=digest(data), nodes=len(nodes), animations=len(document.get("animations", [])),
              copyright=document.get("asset", {}).get("copyright", ""))
    ids = [n.fj for n in nodes]
    problems = [f"node '{n.name}' has no FJ identifier" for n in nodes if n.fj is None]
    problems += [f"{fj} appears {ids.count(fj)} times" for fj in sorted({i for i in ids if i and ids.count(i) > 1})]
    wanted = set(ROLE_OF) if expected is None else expected
    problems += [f"{fj} missing" for fj in sorted(wanted - set(ids))]
    problems += [f"{fj} unexpected" for fj in sorted({i for i in ids if i} - wanted)]
    audit.verdict("L_COVERAGE", problems, name, components=len(set(ids)))
    identity, transform, position = [], [], []
    boxes: dict[str, list[list[float]]] = {}
    for node in nodes:
        if node.fj is None:
            continue
        if not node.name.startswith(node.fj):
            identity.append(f"node '{node.name}' carries hh_fj={node.fj}")
        if node.fj in ROLE_OF:
            role = ROLE_OF[node.fj]
            stated = node.extras.get("hh_role"), str(node.extras.get("hh_fma", "")).split(",")
            if node.extras and (stated[0] != role or CONTRACT[role][0] not in stated[1]):
                identity.append(f"{node.fj}: extras say {stated[0]}/{stated[1][:3]}, expected {role}")
        if node.determinant <= 0:
            transform.append(f"{node.fj}: determinant {node.determinant:.3g}, mirrored or singular")
        lo, hi = bounds(node.mesh.vertices)
        # glTF (x, y, z) in metres back to native (x, -z, y) in millimetres.
        native = [[lo[0] * 1000, -hi[2] * 1000, lo[1] * 1000], [hi[0] * 1000, -lo[2] * 1000, hi[1] * 1000]]
        boxes[node.fj] = native
        if node.fj in metrics:
            gap = max(abs(a - b) for p, q in zip(native, metrics[node.fj]["bounds"]) for a, b in zip(p, q))
            if gap > GLB_TOLERANCE_MM:
                position.append(f"{node.fj}: bounds differ by {gap:.4g} mm")
    audit.verdict("L_IDENTITY", identity, name)
    audit.verdict("L_TRANSFORM", transform, name)
    if metrics:
        audit.verdict("L_BOUNDS", position, name, compared=len(set(boxes) & set(metrics)), tolerance_mm=GLB_TOLERANCE_MM)
    else:
        audit.add("L_BOUNDS", BLOCKED_ASSET, name, f"needs {ARCHIVE}")
    audit.verdict("L_SIDE", side_problems(boxes), name)
    surfaces = {n.fj: audit_mesh(Mesh([(x * 1000, -z * 1000, y * 1000) for x, y, z in n.mesh.vertices], n.mesh.faces))
                for n in nodes if n.fj in ROLE_OF}
    audit.add("L_SURFACE", WARN if any(not m["closed"] or m["components"] > 1 for m in surfaces.values()) else PASS, name, [
        f"{fj} {ROLE_OF[fj]}: {m['boundary_edges']} boundary edges, {m['components']} components, "
        f"{m['nonmanifold_edges']} non-manifold, {m['misoriented_edges']} misoriented" for fj, m in surfaces.items()])
    inventory = candidate.json(name.replace(".glb", "_geometry.json"))
    if inventory is None:
        audit.add("L_INVENTORY", BLOCKED_ASSET, name.replace(".glb", "_geometry.json"))
        return surfaces
    problems = [f"{fj} missing from the inventory" for fj in boxes if fj not in inventory]
    counts = {n.fj: len(n.mesh.faces) for n in nodes}
    for fj in set(boxes) & set(inventory):
        gap = max(abs(a - b) for p, q in zip(boxes[fj], inventory[fj]["bounds"]) for a, b in zip(p, q))
        if gap > GLB_TOLERANCE_MM:
            problems.append(f"{fj}: bounds differ by {gap:.4g} mm")
        if counts[fj] != inventory[fj]["faces"]:
            problems.append(f"{fj}: {counts[fj]} triangles, inventory lists {inventory[fj]['faces']} faces")
    audit.verdict("L_INVENTORY", problems, name, compared=len(set(boxes) & set(inventory)),
                  evidence="GLB parsed independently, inventory from the producer")
    return surfaces


# --------------------------------------------------------------------------
# Signal bindings, frame exports and producer records
# --------------------------------------------------------------------------

def audit_bindings(audit: Audit, candidate: Candidate, steps: int) -> None:
    data = candidate.json("bindings.json")
    if data is None:
        for code in ("B_MAPPING", "B_FIELD", "B_CONTEXT", "B_FRAMES"):
            audit.add(code, BLOCKED_ASSET, "bindings.json")
        return
    items = data.get("items", [])
    mapping, field, context = [], [], []
    ids = [i.get("fj") for i in items]
    mapping += [f"{fj} missing" for fj in ROLE_OF if fj not in ids]
    mapping += [f"{fj} unexpected or repeated" for fj in sorted({str(i) for i in ids if i not in ROLE_OF or ids.count(i) > 1})]
    for item in items:
        role = ROLE_OF.get(item.get("fj"))
        if role is None:
            continue
        fma, _, side, column = CONTRACT[role]
        if (item.get("role"), item.get("fma")) != (role, fma):
            mapping.append(f"{item['fj']}: {item.get('role')}/{item.get('fma')}, expected {role}/{fma}")
        stated = item.get("side"), item.get("field")
        if stated != (side, column):
            (context if side is None else field).append(f"{item['fj']}: {stated}, expected {(side, column)}")
    audit.verdict("B_MAPPING", mapping, "bindings.json")
    audit.verdict("B_FIELD", field, "bindings.json")
    audit.verdict("B_CONTEXT", context, "bindings.json")
    expected = [frame_step(f, steps) for f in range(1, 31)]
    frames = [] if data.get("steps") == expected else [f"steps {str(data.get('steps'))[:80]}, expected {expected[:3]}..."]
    if (data.get("fps"), data.get("period_s"), data.get("clip_ml_s"), data.get("synthetic")) != (30, 1, [0, 18], True):
        frames.append("fps, period, colour range or synthetic flag differ from the contract")
    audit.verdict("B_FRAMES", frames, "bindings.json")


def audit_frames(audit: Audit, candidate: Candidate, csv_path: Path) -> None:
    """Compare exported frame values with the CSV, using our own frame mapping."""
    data = candidate.read("frames.json")
    if data is None:
        audit.add("F_FRAMES", BLOCKED_ASSET, "frames.json")
        return
    rows = json.loads(data.decode("utf-8"))
    with open(csv_path, encoding="utf-8", newline="") as handle:
        wave = {(r["case"], r["side"], int(r["step"])): r for r in csv.DictReader(handle)}
    steps = max(k[2] for k in wave)
    problems, seen = [], set()
    for row in rows:
        fj, frame = row["fj"], row["frame"]
        role = ROLE_OF.get(fj)
        if role is None or CONTRACT[role][3] is None:
            problems.append(f"{fj} must not carry a flow")
            continue
        if frame == 31:  # closing key, not played
            continue
        _, _, side, column = CONTRACT[role]
        seen.add((fj, frame))
        target = float(wave[("left_rp_x2", side, frame_step(frame, steps))][column])
        if abs(float(row["actual"]) - target) > 1e-5:  # float32 storage in Blender
            problems.append(f"{fj} frame {frame}: {row['actual']}, CSV {target}")
    bound = [fj for fj, role in ROLE_OF.items() if CONTRACT[role][3]]
    missing = [(fj, f) for fj in bound for f in range(1, 31) if (fj, f) not in seen]
    problems += [f"{len(missing)} frame samples missing"] if missing else []
    audit.verdict("F_FRAMES", problems, "frames.json", samples=len(seen),
                  evidence="values exported by the producer, compared independently")


def audit_frame_colors(audit: Audit, candidate: Candidate) -> None:
    """Colour must be the documented linear ramp of the exported flow, clipped to 0..18."""
    rows = candidate.json("frames.json")
    if rows is None:
        audit.add("F_COLOR", BLOCKED_ASSET, "frames.json")
        return
    problems = []
    for row in rows:
        u = min(1.0, max(0.0, float(row["actual"]) / 18.0))
        ramp = (0.04 + 0.88 * u, 0.30 + 0.35 * u, 0.68 - 0.51 * u, 1.0)
        if max(abs(a - b) for a, b in zip(row["linear_rgba"], ramp)) > 1e-5 or row["clipped"] != (not 0 <= row["actual"] <= 18):
            problems.append(f"{row['fj']} frame {row['frame']}")
    audit.verdict("F_COLOR", problems, "frames.json", samples=len(rows),
                  evidence="values exported by the producer, compared independently")


def audit_inventory(audit: Audit, candidate: Candidate) -> None:
    """Producer inventories: usable for plausibility, never as independent geometry."""
    data = candidate.json("renal_geometry.json")
    if data is None:
        audit.add("P_BOUNDS", BLOCKED_ASSET, "renal_geometry.json", evidence="producer")
        audit.add("P_GEOMETRY", BLOCKED_ASSET, "renal_geometry.json", evidence="producer")
    else:
        problems = [f"{fj} missing" for fj in ROLE_OF if fj not in data]
        problems += side_problems({fj: data[fj]["bounds"] for fj in ROLE_OF if fj in data})
        audit.verdict("P_BOUNDS", problems, "renal_geometry.json", evidence="producer")
        audit.add("P_GEOMETRY", WARN if any(m["boundary_edges"] or m["vertex_components"] > 1 for m in data.values()) else PASS,
                  "renal_geometry.json", [f"{fj} {ROLE_OF.get(fj)}: {m['boundary_edges']} boundary edges, "
                                          f"{m['vertex_components']} vertex components" for fj, m in data.items()],
                  evidence="producer", boundary_edges=sum(m["boundary_edges"] for m in data.values()),
                  vertex_components=sum(m["vertex_components"] for m in data.values()))
    raw = candidate.read("organs.csv")
    if raw is None:
        audit.add("P_INDEX", BLOCKED_ASSET, "organs.csv", evidence="producer")
        return
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    ids = [r["FJ"] for r in rows]
    problems = [] if len(rows) == WHOLE_BODY_COUNT else [f"{len(rows)} rows, expected {WHOLE_BODY_COUNT}"]
    problems += [f"{fj} repeated" for fj in sorted({i for i in ids if ids.count(i) > 1})]
    carriers: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        aliases = row["FMA aliases"].split()
        if row["FMA"] not in aliases:
            problems.append(f"{row['FJ']}: primary {row['FMA']} is not among its aliases")
        for fma in aliases:
            carriers[fma].add(row["FJ"])
    for role, (fma, parts, side, _) in CONTRACT.items():
        if carriers.get(fma, set()) != set(parts):
            problems.append(f"{fma} is carried by {sorted(carriers.get(fma, ()))}, contract {sorted(parts)}")
        for row in rows:
            if row["FJ"] in parts and side and SIDE_WORD[side] not in row["English"].lower().split():
                problems.append(f"{row['FJ']}: '{row['English']}' for {role}")
    # A label and its Chinese search term must not name opposite sides.
    for row in rows:
        words = set(row["English"].lower().split())
        for word, zh in (("left", "右"), ("right", "左")):
            if word in words and not {"left", "right"} <= words and row["中文检索词"].startswith(zh):
                problems.append(f"{row['FJ']}: '{row['English']}' / '{row['中文检索词']}'")
    audit.verdict("P_INDEX", problems, "organs.csv", evidence="producer", rows=len(rows), concepts=len(carriers))


def audit_records(audit: Audit, candidate: Candidate) -> None:
    for scope, count in (("renal", len(ROLE_OF)), ("body", WHOLE_BODY_COUNT)):
        for kind in ("build", "verified"):
            name = f"{scope}_{kind}.json"
            record = candidate.json(name)
            if record is None:
                audit.add("R_RECORD", BLOCKED_ASSET, name, evidence="producer")
                continue
            problems = []
            if not str(record.get("blender", "")).startswith("5.3"):
                problems.append(f"Blender {record.get('blender')}")
            if record.get("fixture") is not False:
                problems.append("fixture build")
            if kind == "verified" and record.get("count") != count:
                problems.append(f"{record.get('count')} objects, expected {count}")
            blend = candidate.files.get(f"{scope}.blend")
            if kind == "verified" and blend and digest(blend.read_bytes()) != record.get("blend_sha256"):
                problems.append("blend_sha256 does not match the scene file")
            audit.verdict("R_RECORD", problems, name, evidence="producer")


def audit_scene(audit: Audit, candidate: Candidate | None, report: Path | None) -> None:
    """Result of blend_inspect.py, which runs in a separate Blender interpreter."""
    if report is not None:
        data = json.loads(report.read_text(encoding="utf-8"))
        audit.add("S_BLEND", data["verdict"], data["scene"], data["problems"], blender=data["blender"],
                  sha256=data["sha256"], frames=data["frames"])
        return
    if candidate is None or not any(n.endswith(".blend") for n in candidate.files):
        audit.add("S_BLEND", BLOCKED_ASSET, "renal.blend / body.blend")
    else:
        audit.add("S_BLEND", BLOCKED_TOOL, "renal.blend / body.blend",
                  "run validation/blend_inspect.py with bpy 5.3 and pass --scene-report")


# --------------------------------------------------------------------------

def run(candidate_dir: Path | None, csv_path: Path, scope: str = "renal", scene_report: Path | None = None,
        sources: Path | None = None) -> dict:
    audit = Audit()
    audit_contract(audit)
    metrics: dict[str, dict] = {}
    surfaces: dict[str, dict] = {}
    candidate = Candidate(candidate_dir, sources) if candidate_dir else None
    if candidate is None:
        for code in CODES:
            if code not in {r["code"] for r in audit.records} and code != "S_BLEND":
                audit.add(code, BLOCKED_ASSET, "no candidate supplied")
    else:
        atlas = candidate.json("atlas.json")
        if atlas is None:
            for code in ("A_SCHEMA", *ATLAS_CODES):
                audit.add(code, BLOCKED_ASSET, "atlas.json")
        elif not audit_atlas(audit, atlas):
            atlas = None  # dependent checks report the missing index instead of guessing
        audit_tables(audit, candidate, atlas)
        audit_checksums(audit, candidate)
        metrics = audit_geometry(audit, candidate, scope)
        surfaces = audit_glb(audit, candidate, "renal.glb", metrics, None)
        audit_lumen(audit, metrics or surfaces, ARCHIVE if metrics else "renal.glb")
        if "body.glb" in candidate.files or (atlas and atlas.get("fixture") is False):
            body = {i["fj"] for i in atlas["items"]} if atlas else set()
            audit_glb(audit, candidate, "body.glb", metrics, body)
        audit_bindings(audit, candidate, 240)
        audit_frames(audit, candidate, csv_path)
        audit_frame_colors(audit, candidate)
        audit_inventory(audit, candidate)
        audit_records(audit, candidate)
    audit_scene(audit, candidate, scene_report)
    counts: dict[str, int] = defaultdict(int)
    for record in audit.records:
        counts[record["status"]] += 1
    blocked = counts[BLOCKED_ASSET] + counts[BLOCKED_TOOL] + counts[NOT_RUN]
    return {
        "schema": "healthhub.claude.atlas-audit.v1",
        "verdict": FAIL if counts[FAIL] else "INCOMPLETE" if blocked else PASS,
        "counts": dict(counts), "scope": scope, "checks": audit.records, "geometry": metrics or surfaces, "geometry_source": ARCHIVE if metrics else "renal.glb",
        "conclusions": {
            "file_completeness": "见 G_COVERAGE、A_COUNT、L_COVERAGE",
            "anatomical_correctness": "只核对编号、名称与左右关系；形态是否正确需要解剖专业审阅",
            "cfd_suitability": "不成立：缺少管腔、壁厚与进出口标注",
        },
    }


def render(result: dict) -> str:
    verdict = {PASS: "通过", FAIL: "未通过", "INCOMPLETE": "未完成（有前置条件缺失）"}[result["verdict"]]
    tally = "，".join(f"{k} {v}" for k, v in sorted(result["counts"].items()))
    lines = ["# 解剖资产独立核验", "", f"**结论：{verdict}**　{tally}。", "",
             "| 检查 | 内容（未通过时的含义） | 状态 | 范围 | 证据 | 说明 |", "|---|---|---|---|---|---|"]
    for r in result["checks"]:
        detail = "；".join(r.get("detail", [])[:4]).replace("|", "\\|")
        lines.append(f"| {r['code']} | {CODES[r['code']]} | {r['status']} | {r['scope']} | "
                     f"{'生产方' if r['evidence'] == 'producer' else '独立'} | {detail} |")
    if result["geometry"]:
        lines += ["", f"## 网格指标（来自 {result['geometry_source']}，坐标相同的顶点已合并）", "", "| FJ | 角色 | 顶点 | 面 | 连通块 | 边界边 | 非流形边 | 欧拉数 | 封闭 | 体积 (cm³) | X 范围 (mm) |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---|---:|---|"]
        shown = [fj for fj in ROLE_OF if fj in result["geometry"]]
        shown += [fj for fj, m in result["geometry"].items() if fj not in ROLE_OF and not m["closed"]]
        for fj in shown[:60]:
            m = result["geometry"][fj]
            lo, hi = m["bounds"]
            volume = f"{m['signed_volume'] / 1000:.2f}" if m["closed"] else "—"
            lines.append(f"| {fj} | {ROLE_OF.get(fj, '')} | {m['welded_vertices']} | {m['faces']} | {m['components']} "
                         f"| {m['boundary_edges']} | {m['nonmanifold_edges']} | {m['euler_characteristic']} "
                         f"| {'是' if m['closed'] else '否'} | {volume} | {lo[0]:.1f} … {hi[0]:.1f} |")
        if len(result["geometry"]) > len(shown):
            lines += ["", f"共分析 {len(result['geometry'])} 个网格，上表列出肾区部件和不封闭或含非流形边的网格。"]
        lines += ["", "体积由外表面计算，不是管腔容积，不能换算为血容量。"]
    lines += ["", "## 三种结论要分开", ""] + [f"- {k}：{v}" for k, v in (
        ("文件完整性", result["conclusions"]["file_completeness"]),
        ("解剖正确性", result["conclusions"]["anatomical_correctness"]),
        ("能否用于计算流体力学", result["conclusions"]["cfd_suitability"]))]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Independent audit of anatomical assets.")
    parser.add_argument("--candidate", type=Path, help="directory with files of one release or commit")
    parser.add_argument("--sources", type=Path, help="directory with the official BodyParts3D archive and tables")
    parser.add_argument("--csv", type=Path, default=HERE.parent / "examples" / "renal.csv")
    parser.add_argument("--scope", choices=("renal", "body"), default="renal", help="meshes to analyse")
    parser.add_argument("--scene-report", type=Path, help="JSON written by blend_inspect.py")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        prepare_output(args.out)
        result = run(args.candidate, args.csv, args.scope, args.scene_report, args.sources)
    except (InputError, OSError, zipfile.BadZipFile, json.JSONDecodeError, UnicodeDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    write_json(args.out / "atlas_audit.json", result)
    (args.out / "atlas_audit.md").write_text(render(result), encoding="utf-8")
    print(f"{result['verdict']}: " + ", ".join(f"{k} {v}" for k, v in sorted(result["counts"].items())) + f" -> {args.out}")
    for record in result["checks"]:
        if record["status"] == FAIL:
            print(f"  FAIL {record['code']} {record['scope']}: {'; '.join(record.get('detail', [])[:3])}")
    return {PASS: 0, FAIL: 1, "INCOMPLETE": 3}[result["verdict"]]


if __name__ == "__main__":
    sys.exit(main())
