"""프로젝트 루트·로컬 출력 경로."""

from __future__ import annotations

from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent


def project_root() -> Path:
    return _ROOT


def outputs_dir() -> Path:
    d = _ROOT / "outputs"
    d.mkdir(parents=True, exist_ok=True)
    return d
