"""Strict reader for the pinned SimVascular triangle exports, not a general VTK parser."""
import base64
from dataclasses import dataclass
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET
import zlib

import numpy as np


def require(condition, message):
    if not condition:
        raise ValueError(message)


def xml(path: Path, *, group=False):
    require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= 12*1024**2,
            "invalid XML file or size")
    data = path.read_bytes()
    require(not re.search(rb"<!\s*(?:DOCTYPE|ENTITY)", data, re.I) and b"\0" not in data,
            "DTD, entities and binary XML are not supported")
    # SimVascular uses two top-level XML elements in path, model and contour files.
    if group:
        data = re.sub(rb"^\s*<\?xml[^?]*\?>", b"", data, count=1)
        data = b"<document>"+data+b"</document>"
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise ValueError("invalid project XML") from exc


def block(data: bytes, offset: int, want: int):
    """Read exactly one zlib-compressed VTK XML appended DataArray."""
    require(0 < want <= 32*1024**2 and 0 <= offset <= len(data)-16, "block size or offset")
    num, chunk, last = struct.unpack("<3I", base64.b64decode(data[offset:offset+16], validate=True))
    require(0 < num <= 2048 and 0 < chunk <= 1024**2 and last <= chunk and
            (num-1)*chunk+(last or chunk) == want, "unexpected block layout")
    end = offset + 4*((4*(num+3)+2)//3)
    raw = base64.b64decode(data[offset:end], validate=True)
    require(len(raw) == (num+3)*4, "header length")
    sizes = struct.unpack_from(f"<{num}I", raw, 12)
    require(0 < min(sizes) and max(sizes) < 2*chunk+100 and sum(sizes) <= len(data), "compressed sizes")
    compressed = base64.b64decode(data[end:end+4*((sum(sizes)+2)//3)], validate=True)
    require(len(compressed) == sum(sizes), "truncated block")
    pos, parts = 0, []
    for i, n in enumerate(sizes):
        expected = last if last and i == num-1 else chunk
        decoder = zlib.decompressobj()
        try:
            part = decoder.decompress(compressed[pos:pos+n], expected+1)
        except zlib.error as exc:
            raise ValueError("malformed block") from exc
        require(decoder.eof and len(part)==expected and not decoder.unused_data and not decoder.unconsumed_tail,
                "unexpected block size")
        parts.append(part)
        pos += n
    return b"".join(parts)


@dataclass
class Surface:
    points: np.ndarray
    triangles: np.ndarray
    node_ids: np.ndarray
    face_ids: np.ndarray
    element_ids: np.ndarray
    normals: np.ndarray

    def triangle_ids(self):
        return self.node_ids[self.triangles]


def surface(path: Path):
    root = xml(path)
    required = {"type":"PolyData", "byte_order":"LittleEndian", "header_type":"UInt32",
                "compressor":"vtkZLibDataCompressor"}
    require(root.tag == "VTKFile" and all(root.get(k)==v for k,v in required.items()), "unexpected VTP variant")
    pieces = root.findall("PolyData/Piece")
    require(len(pieces)==1, "need one piece")
    p = pieces[0]
    n, m = int(p.attrib["NumberOfPoints"]), int(p.attrib["NumberOfPolys"])
    require(3 <= n <= 500000 and 1 <= m <= 1000000, "mesh limits")
    require(all(p.get("NumberOf"+k)=="0" for k in ("Strips", "Verts", "Lines")), "expected triangles only")
    appended = root.findall("AppendedData")
    require(len(appended)==1 and appended[0].get("encoding")=="base64", "appended encoding")
    code = (appended[0].text or "").strip().encode("ascii")
    require(code.startswith(b"_"), "appended data sentinel")
    code = code[1:]

    def get(group, name, kind, count, components=1):
        fields = p.findall(f"{group}/DataArray[@Name='{name}']")
        require(len(fields)==1, "missing or duplicate "+name)
        a = fields[0]
        require(a.get("format")=="appended" and a.get("type")==kind and
                int(a.get("NumberOfComponents","1"))==components, "layout "+name)
        dt = np.dtype({"Float32":"<f4", "Int64":"<i8", "Int32":"<i4"}[kind])
        data = block(code, int(a.attrib["offset"]), count*components*dt.itemsize)
        result = np.frombuffer(data, dtype=dt)
        return result if components==1 else result.reshape(count,components)

    points = get("Points", "Points", "Float32", n, 3).astype(np.float64)
    normals = get("CellData", "Normals", "Float32", m, 3).astype(np.float64)
    ids = get("PointData", "GlobalNodeID", "Float32", n)
    faces = get("CellData", "ModelFaceID", "Int32", m)
    elements = get("CellData", "GlobalElementID", "Int64", m)
    triangles = get("Polys", "connectivity", "Int64", 3*m).reshape(m,3)
    offsets = get("Polys", "offsets", "Int64", m)
    require(np.all(np.isfinite(points)) and np.all(np.isfinite(normals)), "nonfinite geometry")
    require(np.all((ids>0) & (ids<=2**24) & (ids==np.floor(ids))) and len(np.unique(ids))==n, "ambiguous node IDs")
    require(np.array_equal(offsets, np.arange(1,m+1)*3) and triangles.min()>=0 and triangles.max()<n,
            "invalid cell offsets or indices")
    require(np.all(np.diff(np.sort(triangles,axis=1),axis=1)>0) and len(np.unique(triangles))==n,
            "repeated or unreferenced point")
    return Surface(points, triangles, ids.astype(np.int64), faces, elements, normals)
