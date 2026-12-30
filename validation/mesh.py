"""Pure-Python mesh reading and integrity metrics (OBJ and binary glTF 2.0).

Files are parsed strictly as data: no material libraries, no external URIs, no
embedded scripts. Written independently of hh/atlas.py and hh/mesh_audit.py.
"""

from __future__ import annotations

import array
import hashlib
import json
import math
import re
import struct
import sys
from collections import Counter
from dataclasses import dataclass, field
from typing import Iterable, Sequence

Vector = tuple[float, float, float]
Face = tuple[int, ...]


class MeshError(ValueError):
    """The file cannot be interpreted as valid geometry."""


@dataclass
class Mesh:
    vertices: list[Vector]
    faces: list[Face]
    header: dict[str, str] = field(default_factory=dict)


# --------------------------------------------------------------------------
# Wavefront OBJ
# --------------------------------------------------------------------------

def read_obj(data: bytes) -> Mesh:
    """Vertices and faces in native coordinates; BodyParts3D '# key: value' header."""
    vertices: list[Vector] = []
    faces: list[Face] = []
    header: dict[str, str] = {}
    for number, line in enumerate(data.decode("utf-8", errors="strict").splitlines(), start=1):
        body, _, comment = line.partition("#")
        if comment and not vertices:
            key, colon, value = comment.partition(":")
            if colon:
                header[key.strip()] = value.strip()
        tokens = body.split()
        if not tokens:
            continue
        try:
            if tokens[0] == "v":
                point = tuple(float(t) for t in tokens[1:4])
                if len(point) != 3 or not all(math.isfinite(c) for c in point):
                    raise ValueError("three finite coordinates required")
                vertices.append(point)  # type: ignore[arg-type]
            elif tokens[0] == "f":
                face = []
                for token in tokens[1:]:
                    index = int(token.split("/")[0])
                    index = index - 1 if index > 0 else len(vertices) + index if index < 0 else -1
                    if not 0 <= index < len(vertices):
                        raise ValueError(f"vertex index {token} out of range")
                    face.append(index)
                if len(face) < 3:
                    raise ValueError("a face needs three vertices")
                faces.append(tuple(face))
        except ValueError as error:
            raise MeshError(f"line {number}: {error}") from error
    if not vertices or not faces:
        raise MeshError("no geometry")
    return Mesh(vertices, faces, header)


# --------------------------------------------------------------------------
# Integrity metrics
# --------------------------------------------------------------------------

def bounds(points: Iterable[Vector]) -> list[list[float]]:
    columns = list(zip(*points))
    return [[min(c) for c in columns], [max(c) for c in columns]]


def _weld(mesh: Mesh) -> tuple[list[Vector], list[Face]]:
    """Merge vertices with identical coordinates (glTF splits them at normals)."""
    index: dict[Vector, int] = {}
    mapping = [index.setdefault(v, len(index)) for v in mesh.vertices]
    return list(index), [tuple(mapping[i] for i in face) for face in mesh.faces]


def geometry_digest(mesh: Mesh) -> str:
    """Order-independent digest of the welded surface, for duplicate detection."""
    points, faces = _weld(mesh)
    digest = hashlib.sha256()
    for key in sorted(tuple(sorted(points[i] for i in face)) for face in faces):
        for point in key:
            digest.update(struct.pack("<3d", *point))
    return digest.hexdigest()


def audit_mesh(mesh: Mesh) -> dict:
    """Topology, orientation, volume and extent of one surface."""
    points, faces = _weld(mesh)
    parent = list(range(len(points)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    degenerate = 0
    directed: Counter = Counter()
    seen_faces: Counter = Counter()
    valid: list[Face] = []
    for face in faces:
        if len(set(face)) < len(face):
            degenerate += 1
            continue
        valid.append(face)
        seen_faces[tuple(sorted(face))] += 1
        for a, b in zip(face, face[1:] + face[:1]):
            directed[(a, b)] += 1
            parent[root(a)] = root(b)
    undirected: Counter = Counter()
    for (a, b), count in directed.items():
        undirected[(a, b) if a < b else (b, a)] += count
    boundary = sum(c == 1 for c in undirected.values())
    # The same count on the stored indices: seams of duplicated vertices look like openings.
    stored: Counter = Counter(
        (a, b) if a < b else (b, a) for face in mesh.faces for a, b in zip(face, face[1:] + face[:1]))
    nonmanifold = sum(c > 2 for c in undirected.values())
    misoriented = sum(undirected[e] == 2 and directed.get(e, 0) != 1 for e in undirected)

    # Signed volume and area per connected component, relative to its first vertex
    # to limit cancellation far from the origin.
    volume: dict[int, float] = {}
    area: dict[int, float] = {}
    origin: dict[int, Vector] = {}
    zero_area = 0
    for face in valid:
        key = root(face[0])
        o = origin.setdefault(key, points[face[0]])
        for i in range(1, len(face) - 1):
            a, b, c = (tuple(p - q for p, q in zip(points[j], o)) for j in (face[0], face[i], face[i + 1]))
            u, v = [y - x for x, y in zip(a, b)], [y - x for x, y in zip(a, c)]
            normal = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
            twice = math.sqrt(sum(n * n for n in normal))
            zero_area += twice == 0.0
            area[key] = area.get(key, 0.0) + 0.5 * twice
            volume[key] = volume.get(key, 0.0) + sum(p * n for p, n in zip(a, normal)) / 6.0
    components = len(volume)
    used = {i for face in valid for i in face}
    closed = boundary == 0 and nonmanifold == 0
    return {
        "vertices": len(mesh.vertices), "welded_vertices": len(points), "faces": len(mesh.faces),
        "components": components, "degenerate_faces": degenerate, "zero_area_triangles": zero_area,
        "duplicate_faces": sum(c - 1 for c in seen_faces.values()),
        "unreferenced_vertices": len(points) - len(used),
        "boundary_edges": boundary, "boundary_edges_stored": sum(c == 1 for c in stored.values()),
        "nonmanifold_edges": nonmanifold, "misoriented_edges": misoriented,
        "euler_characteristic": len(used) - len(undirected) + len(valid),
        "closed": closed, "consistently_oriented": misoriented == 0 and nonmanifold == 0,
        "signed_volume": math.fsum(volume.values()),
        "inward_components": sum(v < 0 for v in volume.values()) if closed else None,
        "area": math.fsum(area.values()), "bounds": bounds(points),
        "centroid": [math.fsum(c) / len(points) for c in zip(*points)],
        "digest": geometry_digest(mesh),
    }


# --------------------------------------------------------------------------
# Binary glTF 2.0
# --------------------------------------------------------------------------

COMPONENT = {5121: ("B", 1), 5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
FJ_NAME = re.compile(r"^(FJ[0-9]+M?)(?![0-9A-Za-z])")


def parse_glb(data: bytes) -> tuple[dict, bytes]:
    if len(data) < 20:
        raise MeshError("truncated GLB")
    magic, version, length = struct.unpack_from("<4sII", data)
    if magic != b"glTF" or version != 2 or length != len(data):
        raise MeshError("not a complete GLB version 2 file")
    offset, document, binary = 12, None, b""
    while offset + 8 <= len(data):
        size, kind = struct.unpack_from("<I4s", data, offset)
        chunk = data[offset + 8: offset + 8 + size]
        if len(chunk) != size:
            raise MeshError("truncated chunk")
        if kind == b"JSON" and document is None:
            document = json.loads(chunk.decode("utf-8"))
        elif kind == b"BIN\x00":
            binary = chunk
        offset += 8 + size
    if not isinstance(document, dict):
        raise MeshError("missing JSON chunk")
    for group in ("buffers", "images"):
        for entry in document.get(group, []):
            if "uri" in entry:
                raise MeshError(f"external reference in {group} is not allowed")
    if document.get("extensionsRequired"):
        raise MeshError(f"required extensions not supported: {document['extensionsRequired']}")
    return document, binary


def read_accessor(document: dict, binary: bytes, index: int) -> list:
    accessor = document["accessors"][index]
    if "sparse" in accessor or "bufferView" not in accessor:
        raise MeshError("sparse accessors are not supported")
    code, size = COMPONENT[accessor["componentType"]]
    width, count = WIDTH[accessor["type"]], accessor["count"]
    view = document["bufferViews"][accessor["bufferView"]]
    start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    stride = view.get("byteStride", size * width)
    if start + (count - 1) * stride + size * width > len(binary):
        raise MeshError("accessor exceeds the binary chunk")
    if stride == size * width:
        flat = array.array(code)
        flat.frombytes(binary[start: start + count * stride])
        if sys.byteorder != "little":
            flat.byteswap()
        values = list(zip(*[iter(flat)] * width))
    else:
        values = [struct.unpack_from(f"<{width}{code}", binary, start + i * stride) for i in range(count)]
    return [v[0] for v in values] if width == 1 else values


def _local_matrix(node: dict) -> list[list[float]]:
    if "matrix" in node:
        m = node["matrix"]
        return [[m[4 * c + r] for c in range(4)] for r in range(4)]
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    s, t = node.get("scale", (1, 1, 1)), node.get("translation", (0, 0, 0))
    r = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
         [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    return [[r[i][j] * s[j] for j in range(3)] + [t[i]] for i in range(3)] + [[0, 0, 0, 1]]


def _multiply(a: Sequence[Sequence[float]], b: Sequence[Sequence[float]]) -> list[list[float]]:
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def determinant3(m: Sequence[Sequence[float]]) -> float:
    return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
            - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))


@dataclass
class GlbNode:
    name: str
    fj: str | None
    extras: dict
    determinant: float
    mesh: Mesh  # world coordinates, metres, Y up


def read_glb(data: bytes) -> tuple[dict, list[GlbNode]]:
    """All mesh nodes of the default scene in world coordinates."""
    document, binary = parse_glb(data)
    nodes = document.get("nodes", [])
    scenes = document.get("scenes", [])
    roots = scenes[document.get("scene", 0)].get("nodes", []) if scenes else range(len(nodes))
    result: list[GlbNode] = []
    identity = [[float(i == j) for j in range(4)] for i in range(4)]
    stack, visited = [(i, identity) for i in roots], set()
    while stack:
        index, parent = stack.pop()
        if index in visited:
            raise MeshError("node graph is not a tree")
        visited.add(index)
        node = nodes[index]
        world = _multiply(parent, _local_matrix(node))
        stack += [(child, world) for child in node.get("children", [])]
        if "mesh" not in node:
            continue
        vertices: list[Vector] = []
        faces: list[Face] = []
        for primitive in document["meshes"][node["mesh"]]["primitives"]:
            if primitive.get("mode", 4) != 4:
                raise MeshError("only triangle lists are supported")
            local = read_accessor(document, binary, primitive["attributes"]["POSITION"])
            order = (read_accessor(document, binary, primitive["indices"]) if "indices" in primitive
                     else list(range(len(local))))
            if len(order) % 3 or (order and max(order) >= len(local)):
                raise MeshError("invalid triangle indices")
            base = len(vertices)
            vertices += [tuple(sum(world[i][j] * p[j] for j in range(3)) + world[i][3] for i in range(3))
                         for p in local]
            faces += [tuple(base + i for i in order[k: k + 3]) for k in range(0, len(order), 3)]
        extras = node.get("extras") if isinstance(node.get("extras"), dict) else {}
        match = FJ_NAME.match(node.get("name", ""))
        fj = extras.get("hh_fj") or (match[1] if match else None)
        result.append(GlbNode(node.get("name", ""), fj, extras, determinant3(world), Mesh(vertices, faces)))
    return document, result
