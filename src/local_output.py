"""로컬 `outputs/` 폴더에 타임스탬프 파일 저장."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from src.paths import outputs_dir


def save_output(prefix: str, data: bytes, suffix: str = "jpg") -> Path:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in prefix)[:40]
    path = outputs_dir() / f"{safe}_{ts}.{suffix}"
    path.write_bytes(data)
    return path


def save_text(prefix: str, text: str) -> Path:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = outputs_dir() / f"{prefix}_{ts}.txt"
    path.write_text(text, encoding="utf-8")
    return path
