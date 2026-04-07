"""로컬 rembg(U^2-Net)로 배경 제거 — 인터넷 없이 동작(최초 1회 모델 다운로드만 필요할 수 있음)."""

from __future__ import annotations

import io

from PIL import Image


def remove_background_bytes(image_bytes: bytes, *, max_edge: int = 2048) -> bytes:
    """
    RGBA PNG bytes 반환. 큰 이미지는 긴 변 기준 max_edge로 축소한 뒤 처리(속도·메모리).
    """
    try:
        from rembg import remove
    except ImportError as e:
        raise RuntimeError(
            "배경 제거에 rembg와 onnxruntime 백엔드가 필요합니다. "
            "프로젝트 폴더에서 `pip install -r requirements.txt` 를 실행하세요. "
            "그래도 'No onnxruntime backend found'가 뜨면 `pip install \"rembg[cpu]\"`(CPU) 또는 "
            "`pip install \"rembg[gpu]\"`(NVIDIA/CUDA)로 설치해야 합니다."
        ) from e

    img = Image.open(io.BytesIO(image_bytes))
    if img.mode == "RGBA":
        rgb = Image.new("RGB", img.size, (255, 255, 255))
        rgb.paste(img, mask=img.split()[3])
        img = rgb
    else:
        img = img.convert("RGB")

    w, h = img.size
    if max(w, h) > max_edge:
        scale = max_edge / max(w, h)
        img = img.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return remove(buf.getvalue())
