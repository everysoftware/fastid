import hashlib
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def get_assets_version() -> str:
    """Compute a short deterministic hash of CSS/JS assets for cache busting."""
    digest = hashlib.sha256()
    static_root = Path("static")
    if static_root.is_dir():
        for subdir in ("css", "js", "icons"):
            folder = static_root / subdir
            if not folder.is_dir():
                continue
            for file_path in sorted(folder.rglob("*")):
                if file_path.is_file():
                    digest.update(file_path.as_posix().encode("utf-8"))
                    digest.update(file_path.read_bytes())
    return digest.hexdigest()[:10]
