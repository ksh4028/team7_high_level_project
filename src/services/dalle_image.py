"""로컬에서 OpenAI Images(DALL·E 3)로 푸드 히어로 이미지 생성."""

from __future__ import annotations

import base64
import io
import httpx
from openai import OpenAI

from src.config import IMAGE_QUALITY_SUFFIX, STYLE_PRESETS, get_settings


def build_food_image_prompt(menu_description: str, style_preset_key: str) -> str:
    style = STYLE_PRESETS.get(style_preset_key, style_preset_key)
    return (
        f"Professional appetizing food photography for a restaurant Instagram ad. "
        f"Dish or scene: {menu_description}. "
        f"Visual style: {style}. "
        f"{IMAGE_QUALITY_SUFFIX}. "
        f"No text, letters, or watermarks in the image."
    )


def build_background_scene_prompt(style_preset_key: str, extra_prompt: str = "") -> str:
    """누끼 위에 올릴 ‘빈’ 장면 배경만 생성하기 위한 프롬프트."""
    style = STYLE_PRESETS.get(style_preset_key, style_preset_key)
    extra = f" {extra_prompt.strip()}" if extra_prompt.strip() else ""
    return (
        "Empty scene for food photography compositing: table surface and environment only, "
        "subtle center area suitable for placing a dish later. "
        "Absolutely NO food, NO plates with meals, NO bowls of food, NO hands, NO drinks. "
        f"Ambience and style: {style}.{extra} "
        f"{IMAGE_QUALITY_SUFFIX}. "
        "No text, no letters, no watermarks."
    )


def _generate_image_bytes(prompt: str) -> bytes:
    settings = get_settings()
    client = OpenAI(api_key=settings.openai_api_key)
    if len(prompt) > 3900:
        prompt = prompt[:3900]

    model = settings.openai_image_model or "gpt-image-1-mini"

    if model.startswith("gpt-image-1"):
        resp = client.images.generate(
            model=model,
            prompt=prompt,
            size="1024x1024",
            n=1,
        )
        b64 = resp.data[0].b64_json
        if not b64:
            raise RuntimeError("이미지 b64_json을 받지 못했습니다.")
        return base64.b64decode(b64)

    resp = client.images.generate(
        model=model,
        prompt=prompt,
        size="1024x1024",
        quality="standard",
        n=1,
    )
    url = resp.data[0].url
    if not url:
        raise RuntimeError("이미지 URL을 받지 못했습니다.")

    r = httpx.get(url, timeout=120.0)
    r.raise_for_status()
    return r.content


def generate_food_hero_image_bytes(menu_description: str, style_preset_key: str) -> bytes:
    prompt = build_food_image_prompt(menu_description, style_preset_key)
    return _generate_image_bytes(prompt)


def generate_background_scene_bytes(style_preset_key: str, extra_prompt: str = "") -> bytes:
    """푸드 누끼 아래에 깔 배경 장면 1장 (OpenAI Images API 1회)."""
    prompt = build_background_scene_prompt(style_preset_key, extra_prompt)
    return _generate_image_bytes(prompt)


def build_inpaint_background_prompt(style_preset_key: str, extra_prompt: str = "") -> str:
    """마스크 인페인팅(배경만 변경)용 프롬프트."""
    style = STYLE_PRESETS.get(style_preset_key, style_preset_key)
    extra = f" {extra_prompt.strip()}" if extra_prompt.strip() else ""
    return (
        "Replace ONLY the background according to the style. "
        "Keep the main food/product EXACTLY the same (shape, texture, colors, text/logo), do not alter it. "
        "Generate realistic lighting and shadows so the product naturally sits in the scene. "
        f"Style and ambience: {style}.{extra} "
        f"{IMAGE_QUALITY_SUFFIX}. "
        "No text, no letters, no watermarks."
    )


def inpaint_background_with_mask_png(
    base_image_png: bytes,
    mask_png: bytes,
    *,
    style_preset_key: str,
    extra_prompt: str = "",
) -> bytes:
    """
    OpenAI Images edits(inpainting): base PNG + mask PNG → PNG 결과 bytes.

    mask 규칙(Images edits):
    - 마스크가 투명한(알파 0) 영역이 '수정할 영역'
    - 불투명 영역은 유지
    여기서는 '제품(유지)=불투명, 배경(수정)=투명' 마스크를 넣는다.
    """
    settings = get_settings()
    model = settings.openai_image_edit_model or "dall-e-2"
    prompt = build_inpaint_background_prompt(style_preset_key, extra_prompt)
    if len(prompt) > 3900:
        prompt = prompt[:3900]

    # OpenAI Python SDK의 edits 지원이 모델/버전별로 달라서 REST로 안전하게 호출
    headers = {"Authorization": f"Bearer {settings.openai_api_key}"}
    files = {
        "image": ("image.png", io.BytesIO(base_image_png), "image/png"),
        "mask": ("mask.png", io.BytesIO(mask_png), "image/png"),
    }
    data = {
        "model": model,
        "prompt": prompt,
        "n": "1",
        "size": "1024x1024",
        "response_format": "b64_json",
    }
    r = httpx.post(
        "https://api.openai.com/v1/images/edits",
        headers=headers,
        data=data,
        files=files,
        timeout=180.0,
    )
    try:
        r.raise_for_status()
    except httpx.HTTPStatusError as e:
        raise RuntimeError(f"이미지 인페인팅 API 실패: {r.text}") from e

    payload = r.json()
    b64 = payload["data"][0].get("b64_json")
    if not b64:
        raise RuntimeError("인페인팅 결과 b64_json을 받지 못했습니다.")
    return base64.b64decode(b64)
