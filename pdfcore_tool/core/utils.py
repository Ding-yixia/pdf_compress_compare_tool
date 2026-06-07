from __future__ import annotations
from pathlib import Path
from datetime import datetime
import hashlib, json

def utc_now_text() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat() + "Z"

def file_size(path) -> int:
    if not path:
        return 0
    p = Path(path)
    try:
        return p.stat().st_size if p.exists() and p.is_file() else 0
    except OSError:
        return 0

def sha256_file(path, limit_mb: int = 512) -> str:
    if not path:
        return ""
    p = Path(path)
    if not p.exists() or not p.is_file():
        return ""
    h = hashlib.sha256()
    read_bytes = 0
    max_bytes = limit_mb * 1024 * 1024
    try:
        with p.open("rb") as f:
            while True:
                chunk = f.read(1024 * 1024)
                if not chunk:
                    break
                h.update(chunk)
                read_bytes += len(chunk)
                if read_bytes >= max_bytes:
                    break
        return h.hexdigest()
    except OSError:
        return ""

def percent(delta, base) -> float:
    try:
        base_f = float(base or 0)
        return round(float(delta or 0) / base_f * 100.0, 4) if base_f else 0.0
    except Exception:
        return 0.0

def json_dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)

def json_loads(text, default=None):
    if not text:
        return default
    try:
        return json.loads(text)
    except Exception:
        return default
