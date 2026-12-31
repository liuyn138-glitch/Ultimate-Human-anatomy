"""Build a single, local HTML demo from the checked viewer and the pinned renal GLB."""
import argparse
from base64 import b64encode
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def digest(script):
    return "sha256-" + b64encode(hashlib.sha256(script.encode("utf-8")).digest()).decode("ascii")


def assemble(viewer, model):
    registration = json.loads((viewer / "src/provenance.json").read_text(encoding="utf-8"))
    approved = {a["sha256"] for a in registration["assets"] if a["name"] == "renal.glb"}
    if hashlib.sha256(model).hexdigest() not in approved:
        raise ValueError("unregistered renal.glb")
    html = (viewer / "index.html").read_text(encoding="utf-8")
    scripts = re.findall(r"<script>(.*?)</script>", html, re.DOTALL)
    if len(scripts) != 1 or html.count("</body>") != 1:
        raise ValueError("unexpected viewer layout")
    policy = f"script-src '{digest(scripts[0])}'"
    if html.count(policy) != 1:
        raise ValueError("viewer CSP integrity check failed")
    # Only base64 enters the inline code. The content security policy continues
    # to allow just these two hashed scripts and forbids external connections.
    code = """(() => {
  const bytes = Uint8Array.from(atob('%s'), c => c.charCodeAt(0));
  const field = document.getElementById('model-input');
  const transfer = new DataTransfer();
  transfer.items.add(new File([bytes], 'renal.glb', {type: 'model/gltf-binary'}));
  field.files = transfer.files;
  field.dispatchEvent(new Event('change'));
})();""" % b64encode(model).decode("ascii")
    return (html.replace(policy, f"{policy} '{digest(code)}'")
            .replace("</body>", f"<script>{code}</script>\n</body>"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--glb", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    html = assemble(ROOT / "viewer", args.glb.read_bytes())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8", newline="\n") as f:
        f.write(html)
    print("Offline renal demo", hashlib.sha256(args.out.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
