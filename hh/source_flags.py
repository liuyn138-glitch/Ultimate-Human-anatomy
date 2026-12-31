"""Reviewed exceptions in the pinned IS-A 4.0 OBJ release, never geometry repairs."""
from collections import defaultdict
import math

# The order within a pair is the original left/right label, even if contradicted.
SIDE_PAIRS = {
    ("FJ1469", "FJ1469M"): ("flexor pollicis brevis", "拇短屈肌"),
    ("FJ3493", "FJ3589"): ("ascending lumbar vein", "腰升静脉"),
    ("FJ1735", "FJ1736"): ("brachium of superior colliculus", "上丘臂"),
    ("FJ2754", "FJ2742"): ("middle pharyngeal constrictor", "咽中缩肌"),
}
MIDLINE = {("FJ2780", "FJ2798"): ("oblique arytenoid", "斜杓肌")}
DUPLICATES = frozenset({
    ("FJ1846", "FJ2013"), ("FJ1916", "FJ2386"), ("FJ1924", "FJ2394"),
    ("FJ2440", "FJ2769"), ("FJ2772", "FJ3201"),
})
WARNINGS = {
    "laterality_conflict": ("侧别冲突", "SIDE CONFLICT"),
    "laterality_uncertain": ("跨中线待核", "SIDE UNCERTAIN"),
    "coincident_source": ("同形重复", "DUPLICATE"),
    "source_boundary": ("表面有边界", "BOUNDARY"),
}


def sided_name(name):
    """Only use an explicit, unambiguous side in a primary name."""
    words = name.lower().split()
    if ("left" in words) == ("right" in words):
        return None
    side = "left" if "left" in words else "right"
    return side, " ".join(w for w in words if w != side)


def label_atlas(items):
    """Attach reversible cautions. Do not change original name, labels, FMA or coordinates."""
    indexed = {row["fj"]: row for row in items}
    if len(indexed) != len(items):
        raise ValueError("duplicate FJ in source index")
    flags = {}

    def add(fj, code, other=None, hint=""):
        item = indexed[fj]
        if fj in flags or item.get("role") or item.get("source_warning"):
            raise ValueError("unreviewed or repeated exception " + fj)
        flags[fj] = {"kind": code, "related_fj": other}
        item["source_warning"] = flags[fj]
        label = hint or item.get("zh") or item["name"]
        item["zh"] = f"【{WARNINGS[code][0]}】{label}"

    for codes, code in ((SIDE_PAIRS, "laterality_conflict"), (MIDLINE, "laterality_uncertain")):
        for (left, right), (name, zh) in codes.items():
            for fj, side, other, word in ((left, "left", right, "左"), (right, "right", left, "右")):
                if sided_name(indexed[fj]["name"]) != (side, name):
                    raise ValueError("source side/name changed " + fj)
                add(fj, code, other, f"源标{word}侧{zh}")
    for a, b in sorted(DUPLICATES):
        if indexed[a]["primary"] != indexed[b]["primary"]:
            raise ValueError("source pair changed " + a)
        add(a, "coincident_source", b)
        add(b, "coincident_source", a)
    if indexed["FJ3553"]["primary"] != "FMA14817":
        raise ValueError("source boundary record changed")
    add("FJ3553", "source_boundary", hint="盲肠后动脉")
    return flags


def source_props(item):
    flag = item.get("source_warning")
    if not flag:
        return {}
    return {"hh_source_warning": flag["kind"], "hh_related_fj": flag["related_fj"] or "",
            "hh_use_for_quantitation": "excluded"}


def object_label(item):
    flag = item.get("source_warning")
    prefix = "[" + WARNINGS[flag["kind"]][1] + "] " if flag else ""
    return item["fj"] + " " + (prefix + (item.get("role") or item["name"]))[:45]


def assess_pairs(items, x_bounds):
    """Independent check using primary concept names and registered (+X left) geometry."""
    groups = defaultdict(lambda: {"left": [], "right": []})
    for row in items:
        key = sided_name(row["name"])
        if key:
            side, name = key
            groups[name][side].append(row["fj"])
    records = []
    for concept, sides in sorted(groups.items()):
        if not all(sides.values()):
            continue
        def mean_x(ids):
            centers = []
            for fj in ids:
                lo, hi = x_bounds[fj]
                if not math.isfinite(lo + hi) or lo > hi:
                    raise ValueError("invalid X extents " + fj)
                centers.append((lo + hi) * .5)
            return math.fsum(centers) / len(centers)
        left, right = (mean_x(sides[s]) for s in ("left", "right"))
        result = "ordered"
        if left <= right:
            result = "laterality_conflict" if left < -2 and right > 2 else "laterality_uncertain"
        records.append(dict(concept=concept, **sides, left_x_mm=left, right_x_mm=right, result=result))
    return records


def verify_exceptions(records):
    """Stop on new, missing or changed conflicts. Preserve the failed raw check."""
    for key, reviewed in (("laterality_conflict", SIDE_PAIRS), ("laterality_uncertain", MIDLINE)):
        actual = [(r["left"], r["right"], r["concept"]) for r in records if r["result"] == key]
        expected = [([a], [b], labels[0]) for (a, b), labels in reviewed.items()]
        if sorted(actual) != sorted(expected):
            raise ValueError("unreviewed discrepancy in " + key)
