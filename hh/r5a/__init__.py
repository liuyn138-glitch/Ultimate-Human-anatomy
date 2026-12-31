"""HealthHub R5A. Conditional reconstruction on one known beat at a time."""
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "examples/r5a/protocol.json"
CONFIG_HASH = "b17fa049318c95df3a433625bfb5e67989e5be056cf9c3a38cc622d14fab251e"
PLAN = "6be98c8947d38fef7f037e004b6ce06c8efcb4c5"
PAUSED = "record access suspended pending licence clarification (R5A access 1.1.0)"


class Unavailable(ValueError):
    """A failed precondition. The caller must preserve its reason."""


def require(ok, reason):
    if not ok:
        raise Unavailable(reason)


def require_record_access():
    """Closed before any data path lookup. A change requires a new reviewed version."""
    raise Unavailable(PAUSED)


def no_network(event, args):
    """Reject Python socket and HTTP requests in study processes, including workers."""
    if event in ("socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.sendto",
                 "urllib.Request", "http.client.connect"):
        raise Unavailable("offline run attempted a network request")


def strict_load(payload):
    def pairs(items):
        out = {}
        for key, value in items:
            require(key not in out, "duplicate key: " + key)
            out[key] = value
        return out

    def reject(key):
        raise Unavailable("non-finite number: " + key)

    obj = json.loads(payload, object_pairs_hook=pairs, parse_constant=reject)
    json.dumps(obj, allow_nan=False)  # includes exponent overflow
    return obj


def config():
    content = CONTRACT.read_bytes()
    require(sha256(content).hexdigest() == CONFIG_HASH, "protocol changed, version and review first")
    return strict_load(content)


def encode(obj):
    return (json.dumps(obj, sort_keys=True, allow_nan=False, ensure_ascii=False,
                       separators=(",", ":")) + "\n").encode("utf-8")


def fingerprint(*arrays):
    digest = sha256()
    for a in arrays:
        digest.update(encode([str(a.dtype), a.shape]))
        digest.update(a.tobytes(order="C"))
    return digest.hexdigest()


CFG = config()
CHANNELS = tuple(CFG["channels"])
MODELS = tuple(CFG["models"])
