"""716 segment 1 only. Files are checked locally. Return non-reconstructive summaries."""
import numpy as np

from hh.r5a import CHANNELS, CONFIG_HASH, PLAN, Unavailable
from hh.r5a.analysis import analyze_samples, invalid
from hh.r5a.beats import Partition, pressure_edges
from .source import read_development


def compare_marks(archive, derived):
    """Signed lag of nearest pressure rise relative to each archive marker, no retiming."""
    if not len(derived):
        return dict(count=0, median_lag_ms=None, reason="no pressure peaks")
    idx = np.searchsorted(derived, archive)
    before = derived[np.maximum(idx-1, 0)]
    after = derived[np.minimum(idx, len(derived)-1)]
    nearest = np.where(abs(after-archive) < abs(before-archive), after, before)
    delta = nearest-archive
    return dict(count=len(derived), median_lag_ms=float(np.median(delta)),
                p95_abs_lag_ms=float(np.quantile(abs(delta), .95)),
                max_abs_lag_ms=float(abs(delta).max()),
                within_20ms=int((abs(delta) <= 20).sum()),
                unique_nearest_count=int(len(np.unique(nearest))), archive_count=len(archive))


def audit(p, q, part):
    summary, _ = analyze_samples(p, q, part)
    t = slice(part.edges[0], part.cut)
    summary["qc"] = dict(min_interval_ms=int(np.diff(part.edges).min()),
                         max_interval_ms=int(np.diff(part.edges).max()),
                         training_sample_mean_pressure=float(p[t].mean()),
                         training_sample_mean_flow={ch: float(q[ch][t].mean()) for ch in CHANNELS})
    return summary


def run(directory):
    p, q, marked, record = read_development(directory)
    independent = pressure_edges(p)
    result = dict(schema="healthhub.r5a.716.v1", source_kind="development", subject="716",
                  segment=1, config_sha256=CONFIG_HASH, protocol_commit=PLAN,
                  received=record, observations="conditional whole beats, no unseen-pressure forecast",
                  original_marker_derivation_verified=False, raw_redistribution=False,
                  other_subjects_accessed=False, splits={}, marks=compare_marks(marked.edges, independent))
    for key in ("archive", "pressure"):
        try:
            part = marked if key == "archive" else Partition.checked(independent, len(p))
            result["splits"][key] = audit(p, q, part)
        except Unavailable as exc:
            if "contamination" in str(exc):
                raise
            result["splits"][key] = invalid(exc)
    return result
