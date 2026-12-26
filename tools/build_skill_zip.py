"""Build shot2pptx-skill.zip: the installable skill, SKILL.md at the archive root."""
import os
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skill"
OUT = ROOT / "shot2pptx-skill.zip"

SKIP_DIRS = {"__pycache__", ".git"}


def main() -> None:
    files = []
    for path in sorted(SKILL.rglob("*")):
        if path.is_dir() or any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix in {".pyc"}:
            continue
        files.append(path)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for path in files:
            z.write(path, path.relative_to(SKILL).as_posix())
    size = os.path.getsize(OUT)
    print(f"wrote {OUT.name}: {len(files)} files, {size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
