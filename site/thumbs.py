"""Small square thumbnails of source images, for the tree rows' avatars.

A source image is often a megabyte; a tree page shows hundreds of avatars. Each
avatar is a 96px WebP square (shown at about 42px, sharp on a 2x screen), a few
kilobytes.

A thumbnail is named by its source image's content hash, `/thumb/<hash>.webp`, so
the name changes whenever the image does and the host can let browsers keep it
for good. Built ones live in a cache shared by every family (same bytes, same
thumbnail), so a restart or a second freeze reuses them.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Optional

SIZE = 96
QUALITY = 72
CACHE = Path(os.environ.get("GENEALOGY_THUMB_CACHE")
             or Path.home() / ".cache" / "genealogy-thumbs").expanduser()

# (path, size, mtime_ns) -> content hash, so a render hashes each file once.
_hashes: dict[tuple, str] = {}
# hash -> source file, for the route that builds a thumbnail on first request.
_sources: dict[str, Path] = {}


def name_for(path: Path) -> Optional[str]:
    """The thumbnail filename (`<hash>.webp`) for a source image on disk, or None
    when the file is missing. Registers the file so `path_for` can build it."""
    try:
        st = path.stat()
    except OSError:
        return None
    key = (str(path), st.st_size, st.st_mtime_ns)
    h = _hashes.get(key)
    if h is None:
        digest = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                digest.update(chunk)
        h = _hashes[key] = digest.hexdigest()[:20]
    _sources[h] = path
    return f"{h}.webp"


def path_for(name: str) -> Optional[Path]:
    """The built thumbnail for `<hash>.webp`, building it on first request. None for
    a hash no render has registered (an unknown or stale name)."""
    h = name.removesuffix(".webp")
    out = CACHE / f"{h}-{SIZE}.webp"
    if out.exists():
        return out
    src = _sources.get(h)
    if src is None or not src.exists():
        return None
    _build(src, out)
    return out


def _build(src: Path, out: Path) -> None:
    from PIL import Image, ImageOps

    with Image.open(src) as im:
        im.draft("RGB", (SIZE * 4, SIZE * 4))   # JPEG: decode near the target size
        im = ImageOps.exif_transpose(im).convert("RGB")
        w, h = im.size
        side = min(w, h)
        # A tall image (a portrait, a page) keeps its top, where a face or a heading
        # sits; a wide one keeps its middle.
        left = (w - side) // 2
        top = int((h - side) * 0.2) if h > w else (h - side) // 2
        im = im.crop((left, top, left + side, top + side))
        im = im.resize((SIZE, SIZE), Image.LANCZOS)
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".tmp")
        im.save(tmp, "WEBP", quality=QUALITY, method=6)
        tmp.replace(out)
