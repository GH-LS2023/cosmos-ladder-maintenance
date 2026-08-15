"""Evidence manifest helpers that never copy raw evidence into the manifest."""

import hashlib
from pathlib import Path
from typing import Dict, Iterable, Union


PathLike = Union[str, Path]


def build_manifest(root: PathLike, paths: Iterable[PathLike], generated_at: str) -> Dict:
    """Build a stable manifest for files already approved for evidence sharing.

    ``paths`` must be regular files below ``root``.  The manifest contains
    relative paths, sizes, and SHA-256 hashes of those approved files; it never
    embeds file contents.
    """

    root_path = Path(root).resolve()
    entries = []
    for candidate in paths:
        path = Path(candidate)
        if not path.is_absolute():
            path = root_path / path
        if path.is_symlink():
            raise ValueError(f"evidence path must not be a symlink: {path}")
        path = path.resolve()
        try:
            relative = path.relative_to(root_path)
        except ValueError as exc:
            raise ValueError("evidence path must remain below root") from exc
        if not path.is_file():
            raise ValueError(f"evidence path must be a regular file: {relative}")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        entries.append(
            {
                "path": relative.as_posix(),
                "size": path.stat().st_size,
                "sha256": digest,
            }
        )

    entries.sort(key=lambda item: item["path"])
    return {
        "schema_version": 1,
        "generated_at": generated_at,
        "files": entries,
    }
