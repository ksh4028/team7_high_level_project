"""Pillow로 카피를 이미지 위에 합성 (기획서 Step 3)."""

from __future__ import annotations

import io
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# OS별 후보 — 존재하는 파일만 UI·자동 탐색에 사용
_FONT_PRESETS: list[tuple[str, Path]] = [
    ("맑은 고딕", Path("C:/Windows/Fonts/malgun.ttf")),
    ("맑은 고딕 Semilight", Path("C:/Windows/Fonts/malgunsl.ttf")),
    ("굴림", Path("C:/Windows/Fonts/gulim.ttc")),
    ("바탕", Path("C:/Windows/Fonts/batang.ttc")),
    ("Arial", Path("C:/Windows/Fonts/arial.ttf")),
    ("Apple SD Gothic Neo", Path("/System/Library/Fonts/AppleSDGothicNeo.ttc")),
    ("AppleGothic", Path("/System/Library/Fonts/Supplemental/AppleGothic.ttf")),
    ("Noto Sans CJK", Path("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc")),
]

_FALLBACK_CANDIDATES: list[Path] = [p for _, p in _FONT_PRESETS]


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    """'#RGB', '#RRGGBB' 형식을 (r,g,b)로 변환. 잘못된 값이면 흰색."""
    s = hex_color.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", s):
        return (255, 255, 255)
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def list_font_choices() -> list[tuple[str, str | None]]:
    """
    (표시 이름, 경로 또는 None) 목록.
    None은 자동으로 시스템 후보에서 첫 성공 폰트를 쓴다.
    """
    out: list[tuple[str, str | None]] = [("자동 (시스템 기본 탐색)", None)]
    seen: set[str] = set()
    for label, p in _FONT_PRESETS:
        if p.exists():
            key = str(p.resolve())
            if key in seen:
                continue
            seen.add(key)
            out.append((label, str(p)))
    return out


def overlay_text_on_image(
    image_bytes: bytes,
    lines: list[str],
    *,
    margin: int = 32,
    font_size: int = 36,
    font_path: str | Path | None = None,
    fill: tuple[int, int, int] = (255, 255, 255),
    stroke_width: int = 2,
    stroke_fill: tuple[int, int, int] = (0, 0, 0),
) -> bytes:
    img = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
    draw = ImageDraw.Draw(img)
    font = _load_font(font_size, font_path)
    text = "\n".join(line for line in lines if line.strip())
    bbox = draw.multiline_textbbox((0, 0), text, font=font, spacing=8)
    text_w = bbox[2] - bbox[0]
    x = (img.width - text_w) // 2 - bbox[0]
    y = img.height - margin - bbox[3]
    draw.multiline_text(
        (x, y),
        text,
        font=font,
        fill=fill,
        spacing=8,
        stroke_width=stroke_width,
        stroke_fill=stroke_fill,
    )
    out = io.BytesIO()
    img.convert("RGB").save(out, format="JPEG", quality=92)
    return out.getvalue()


def measure_text_block(
    lines: list[str],
    *,
    font_size: int = 36,
    font_path: str | Path | None = None,
    spacing: int = 8,
) -> tuple[int, int]:
    """멀티라인 텍스트 블록의 (w, h) 측정."""
    font = _load_font(font_size, font_path)
    text = "\n".join(line for line in lines if line.strip())
    img = Image.new("RGBA", (4, 4), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    bbox = draw.multiline_textbbox((0, 0), text, font=font, spacing=spacing)
    return (bbox[2] - bbox[0], bbox[3] - bbox[1])


def _load_font(
    size: int,
    font_path: str | Path | None = None,
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if font_path:
        p = Path(font_path)
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size=size)
            except OSError:
                pass
    for p in _FALLBACK_CANDIDATES:
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size=size)
            except OSError:
                continue
    return ImageFont.load_default()
