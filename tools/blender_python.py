"""Windows adapter for two reviewed validation entry points inside Blender."""
from pathlib import Path
import runpy
import sys


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    folder = Path(__file__).resolve().parents[1] / "validation"
    entry = Path(args[0]).resolve()
    if entry.parent != folder or entry.name not in ("blend_fixture.py", "blend_inspect.py"):
        raise ValueError("expected the project scene fixture or reader")
    sys.argv = args
    runpy.run_path(str(entry), run_name="__main__")


if __name__ == "__main__":
    main()
