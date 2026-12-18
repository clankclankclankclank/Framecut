#!/usr/bin/env python3
"""Fail closed when release binaries disagree with the published manifest."""
import argparse
import hashlib
import json
from pathlib import Path

def verify(root):
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("schema") != 2:
        raise ValueError("Unsupported release manifest schema")
    names = set()
    for arches in manifest["binaries"].values():
        for kinds in arches.values():
            for entry in kinds.values():
                name = entry["file"]
                if name in names or Path(name).name != name or name in {"manifest.json", "SHA256SUMS"}:
                    raise ValueError(f"Invalid or duplicate artifact name: {name}")
                names.add(name)
                file = root / name
                if not file.is_file() or file.is_symlink():
                    raise ValueError(f"Missing or invalid artifact: {name}")
                with file.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                if file.stat().st_size != entry["bytes"] or digest != entry["sha256"]:
                    raise ValueError(f"Artifact mismatch: {name}")
    if not names:
        raise ValueError("Manifest has no binaries")
    actual = {p.name for p in root.iterdir()} - {"manifest.json", "SHA256SUMS"}
    if actual != names:
        raise ValueError(f"Unlisted or missing artifacts: {sorted(actual ^ names)}")
    print(f"Verified {len(names)} release binaries against manifest")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    verify(parser.parse_args().directory)
