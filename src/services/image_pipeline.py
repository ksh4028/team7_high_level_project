"""
이미지 생성·배경 치환 파이프라인 (기획: SDXL + ControlNet + Inpainting).

실제 GPU 처리는 로컬 ComfyUI / Automatic1111 / Replicate 등으로 연결하는 것이 일반적입니다.
여기서는 API URL(SDXL_API_URL)이 없을 때 플레이스홀더 동작만 합니다.
"""

from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, ImageOps

from src.config import IMAGE_QUALITY_SUFFIX, STYLE_PRESETS, get_settings
from src.services.dalle_image import (
    generate_background_scene_bytes,
    inpaint_background_with_mask_png,
)
from src.services.remove_bg import remove_background_bytes


@dataclass
class InpaintRequest:
    """제품 보존 + 배경만 변경 요청."""

    product_image_bytes: bytes
    style_preset_key: str
    extra_prompt: str = ""


def _apply_local_stylize(img: Image.Image, style_preset_key: str) -> Image.Image:
    """SDXL 없이 로컬에서만: 프리셋에 따라 색·대비를 살짝 바꿔 '분위기' 차이를 냄."""
    from PIL import ImageEnhance

    img = img.convert("RGB")
    if style_preset_key == "감성 카페":
        img = ImageEnhance.Color(img).enhance(1.08)
        img = ImageEnhance.Brightness(img).enhance(1.04)
    elif style_preset_key == "전통 한식당":
        img = ImageEnhance.Color(img).enhance(1.02)
        img = ImageEnhance.Contrast(img).enhance(1.06)
        img = ImageEnhance.Brightness(img).enhance(0.97)
    elif style_preset_key == "트렌디 맛집":
        img = ImageEnhance.Color(img).enhance(1.12)
        img = ImageEnhance.Contrast(img).enhance(1.1)
    else:
        img = ImageEnhance.Color(img).enhance(1.05)
    return img


def inpaint_preserve_product(req: InpaintRequest) -> bytes:
    """
    제품은 유지하고 배경만 바꾼 이미지 bytes.

    SDXL_API_URL이 설정되면 해당 엔드포인트로 요청하도록 확장하면 됩니다.
    현재는 입력 이미지를 그대로 반환(또는 경미한 보정)합니다.
    """
    settings = get_settings()
    style_extra = STYLE_PRESETS.get(req.style_preset_key, req.style_preset_key)
    _ = f"{style_extra}, {req.extra_prompt}, {IMAGE_QUALITY_SUFFIX}"  # 실제 API 연동 시 프롬프트로 사용

    if settings.sdxl_api_url:
        # TODO: SDXL_API_URL에 multipart/form-data로 이미지·마스크·프롬프트 전송
        pass

    img = Image.open(io.BytesIO(req.product_image_bytes)).convert("RGB")
    out = _apply_local_stylize(img, req.style_preset_key)
    buf = io.BytesIO()
    out.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def build_image_gen_prompt_text_only(ad_copy: str, style_hint: str) -> str:
    """텍스트 전용 이미지 생성용 프롬프트 조합."""
    return f"{ad_copy}. {style_hint}. {IMAGE_QUALITY_SUFFIX}"


def _composite_cutout_over_background(cutout_rgba: Image.Image, background: Image.Image) -> Image.Image:
    """배경을 누끼 크기에 맞게 채움(cover) 후 RGBA 알파 합성."""
    bg = background.convert("RGB")
    bg_fitted = ImageOps.fit(
        bg,
        (cutout_rgba.width, cutout_rgba.height),
        method=Image.Resampling.LANCZOS,
        centering=(0.5, 0.5),
    ).convert("RGBA")
    return Image.alpha_composite(bg_fitted, cutout_rgba).convert("RGB")


def _feather_alpha(img_rgba: Image.Image, radius: int) -> Image.Image:
    """누끼 가장자리 톱니/이질감을 줄이기 위해 알파를 살짝 블러."""
    if radius <= 0:
        return img_rgba
    from PIL import ImageFilter

    r, g, b, a = img_rgba.split()
    a2 = a.filter(ImageFilter.GaussianBlur(radius=float(radius)))
    return Image.merge("RGBA", (r, g, b, a2))


def _add_drop_shadow(
    cutout_rgba: Image.Image,
    *,
    opacity: int = 90,
    blur: int = 14,
    y_offset: int = 14,
) -> Image.Image:
    """
    바닥감/접지감을 위한 간단한 그림자.
    - cutout 알파를 바탕으로 검은 레이어를 만들고 아래로 살짝 내려 blur.
    """
    if opacity <= 0 or blur <= 0:
        return cutout_rgba
    from PIL import ImageFilter

    base = Image.new("RGBA", cutout_rgba.size, (0, 0, 0, 0))
    alpha = cutout_rgba.split()[3]
    shadow = Image.new("RGBA", cutout_rgba.size, (0, 0, 0, 0))
    shadow.putalpha(alpha.point(lambda p: int(p * (opacity / 255.0))))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=float(blur)))
    base.alpha_composite(shadow, (0, int(y_offset)))
    base.alpha_composite(cutout_rgba, (0, 0))
    return base


def _tone_match_cutout_to_background(
    cutout_rgba: Image.Image,
    background_rgb: Image.Image,
    *,
    strength: float = 0.25,
) -> Image.Image:
    """배경 평균 색을 살짝 섞어 이질감(색온도)을 완화."""
    if strength <= 0:
        return cutout_rgba
    from PIL import ImageStat

    bg_stat = ImageStat.Stat(background_rgb.convert("RGB"))
    bg_mean = tuple(int(x) for x in bg_stat.mean[:3])
    tint = Image.new("RGBA", cutout_rgba.size, (*bg_mean, 255))
    blended = Image.blend(cutout_rgba, tint, alpha=max(0.0, min(1.0, strength)))
    blended.putalpha(cutout_rgba.split()[3])
    return blended


def _recenter_and_scale_cutout(
    cutout_rgba: Image.Image,
    *,
    target_w: int | None = None,
    target_h: int | None = None,
    target_w_frac: float = 0.62,
    target_h_frac: float = 0.62,
    min_w_frac: float = 0.42,
    min_h_frac: float = 0.42,
    max_w_frac: float = 0.78,
    max_h_frac: float = 0.78,
    allow_upscale: bool = True,
    max_upscale: float = 1.6,
    y_bias: float = 0.55,
    reserved_bottom_px: int = 0,
) -> Image.Image:
    """
    rembg 결과는 원본 캔버스 위 위치가 그대로라 한쪽으로 치우쳐 보일 수 있음.
    알파 bbox로 피사체를 뽑아 '가운데'로 재배치하고 적당히 리사이즈한다.

    - target_*_frac: 피사체가 '대략' 차지하면 좋은 비율(너무 작을 때 키우는 기준)
    - min_*_frac: 너무 작아 보이지 않게 하는 하한(자동 확대에 사용)
    - max_*_frac: 너무 커지지 않게 하는 상한(자동 축소에 사용)
    - y_bias: 세로 위치(0=상단, 1=하단). 0.55면 약간 아래쪽으로.
    """
    if target_w is None:
        target_w = cutout_rgba.width
    if target_h is None:
        target_h = cutout_rgba.height

    alpha = cutout_rgba.split()[3]
    # rembg 알파 가장자리에 아주 옅은 픽셀이 남으면 bbox가 치우쳐 보일 수 있어
    # 일정 임계값 이상만 '피사체'로 보고 bbox를 잡는다.
    alpha_bin = alpha.point(lambda p: 255 if p >= 24 else 0)
    bbox = alpha_bin.getbbox()
    if not bbox:
        bbox = alpha.getbbox()
        if not bbox:
            return cutout_rgba

    obj = cutout_rgba.crop(bbox)
    ow, oh = obj.size
    if ow <= 1 or oh <= 1:
        return cutout_rgba

    def _clamp01(x: float) -> float:
        return max(0.0, min(1.0, x))

    max_w = int(target_w * max(0.1, _clamp01(max_w_frac)))
    max_h = int(target_h * max(0.1, _clamp01(max_h_frac)))

    # "원하는" 크기(대략). 가로/세로 중 더 빡센 쪽에 맞춤.
    tgt_w = int(target_w * max(0.1, _clamp01(target_w_frac)))
    tgt_h = int(target_h * max(0.1, _clamp01(target_h_frac)))
    s_target = min(tgt_w / ow, tgt_h / oh)

    # 최소/최대 비율 제한
    min_w = int(target_w * max(0.05, _clamp01(min_w_frac)))
    min_h = int(target_h * max(0.05, _clamp01(min_h_frac)))
    s_min = min(min_w / ow, min_h / oh)
    s_max = min(max_w / ow, max_h / oh)

    scale = s_target
    # 너무 작으면 최소까지 키우기
    if allow_upscale and scale < s_min:
        scale = s_min
    # 너무 크면 최대까지 줄이기
    if scale > s_max:
        scale = s_max
    # 업스케일 상한
    if not allow_upscale:
        scale = min(scale, 1.0)
    else:
        scale = min(scale, max_upscale)
    nw, nh = max(1, int(ow * scale)), max(1, int(oh * scale))
    if (nw, nh) != (ow, oh):
        obj = obj.resize((nw, nh), Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    x = (target_w - nw) // 2
    if reserved_bottom_px > 0:
        avail_h = max(1, target_h - int(reserved_bottom_px))
        center_y = avail_h / 2.0
        y = int(round(center_y - nh / 2.0))
        y = max(0, min(target_h - nh, y))
    else:
        y = int((target_h - nh) * max(0.0, min(1.0, y_bias)))
    canvas.alpha_composite(obj, (x, y))
    return canvas


def _soften_background(bg_rgb: Image.Image, *, radius: float = 1.2) -> Image.Image:
    """배경을 살짝만 블러해서 합성 이질감을 줄임(과도한 블러는 피함)."""
    if radius <= 0:
        return bg_rgb
    from PIL import ImageFilter

    return bg_rgb.filter(ImageFilter.GaussianBlur(radius=radius))


def _auto_solid_bg_from_cutout(cutout_rgba: Image.Image) -> tuple[int, int, int]:
    """
    피사체 색을 기반으로 '어울리는 단색 배경'을 만든다.
    - 피사체의 평균색을 구한 뒤,
    - 채도는 낮추고, 밝기는 올려서(파스텔 톤) 배경으로 쓰기 좋게 보정.
    """
    from PIL import ImageStat

    alpha = cutout_rgba.split()[3]
    bbox = alpha.getbbox()
    if not bbox:
        return (245, 245, 245)
    obj = cutout_rgba.crop(bbox).convert("RGBA")
    a = obj.split()[3]
    # 알파가 있는 픽셀만 통계
    stat = ImageStat.Stat(obj, mask=a)
    r, g, b = (int(x) for x in stat.mean[:3])

    # 간단한 파스텔화: 회색쪽으로 조금 끌고(채도↓), 밝기↑
    gray = int(0.299 * r + 0.587 * g + 0.114 * b)
    mix = 0.55  # 0=원색, 1=회색
    r2 = int(r * (1 - mix) + gray * mix)
    g2 = int(g * (1 - mix) + gray * mix)
    b2 = int(b * (1 - mix) + gray * mix)

    lift = 35
    r3 = max(0, min(255, r2 + lift))
    g3 = max(0, min(255, g2 + lift))
    b3 = max(0, min(255, b2 + lift))
    return (r3, g3, b3)


def compose_cutout_on_solid_background(
    cutout_png: bytes,
    *,
    bg_rgb: tuple[int, int, int] | None = None,
    reserved_bottom_px: int = 0,
) -> bytes:
    """누끼 PNG를 자동 단색 배경 위에 올려 JPEG로 반환."""
    cutout = Image.open(io.BytesIO(cutout_png)).convert("RGBA")
    bg_color = bg_rgb or _auto_solid_bg_from_cutout(cutout)
    bg = Image.new("RGB", (cutout.width, cutout.height), bg_color)
    bg = _soften_background(bg, radius=0.6)
    # 단색 배경은 심플한 레이아웃이므로 정중앙 고정
    cutout = _recenter_and_scale_cutout(
        cutout, y_bias=0.5, reserved_bottom_px=reserved_bottom_px
    )
    cutout = _feather_alpha(cutout, radius=2)
    cutout = _tone_match_cutout_to_background(cutout, bg, strength=0.18)
    cutout = _add_drop_shadow(cutout, opacity=70, blur=12, y_offset=12)
    combined = _composite_cutout_over_background(cutout, bg)
    buf = io.BytesIO()
    combined.save(buf, format="JPEG", quality=92)
    return buf.getvalue()

def _pad_to_square_rgb(img_rgb: Image.Image, *, size: int = 1024) -> Image.Image:
    """인페인팅 API 입력을 위해 정사각(1024)로 패딩."""
    return ImageOps.pad(
        img_rgb.convert("RGB"),
        (size, size),
        method=Image.Resampling.LANCZOS,
        color=(255, 255, 255),
        centering=(0.5, 0.5),
    )


def _mask_png_from_cutout_alpha(cutout_rgba: Image.Image) -> bytes:
    """제품(유지)=불투명, 배경(수정)=투명 마스크 PNG."""
    alpha = cutout_rgba.split()[3]
    mask = Image.new("RGBA", cutout_rgba.size, (255, 255, 255, 0))
    mask.putalpha(alpha)  # 제품 영역만 알파가 살아있게(유지)
    buf = io.BytesIO()
    mask.save(buf, format="PNG")
    return buf.getvalue()


def merge_cutout_with_background_bytes(
    cutout_png: bytes, background_image_bytes: bytes
) -> bytes:
    """누끼 PNG와 배경 이미지 bytes를 같은 크기로 맞춰 합성한 JPEG."""
    cutout = Image.open(io.BytesIO(cutout_png)).convert("RGBA")
    bg_img = Image.open(io.BytesIO(background_image_bytes)).convert("RGB")
    bg_img = _soften_background(bg_img, radius=1.1)
    cutout = _recenter_and_scale_cutout(cutout, y_bias=0.58)
    cutout = _feather_alpha(cutout, radius=2)
    cutout = _tone_match_cutout_to_background(cutout, bg_img, strength=0.22)
    cutout = _add_drop_shadow(cutout, opacity=80, blur=14, y_offset=14)
    combined = _composite_cutout_over_background(cutout, bg_img)
    buf = io.BytesIO()
    combined.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def merge_cutout_with_background_bytes_png(
    cutout_png: bytes, background_image_bytes: bytes
) -> bytes:
    """누끼 PNG와 배경 이미지 bytes를 같은 크기로 맞춰 합성한 PNG."""
    cutout = Image.open(io.BytesIO(cutout_png)).convert("RGBA")
    bg_img = Image.open(io.BytesIO(background_image_bytes)).convert("RGB")
    bg_img = _soften_background(bg_img, radius=1.1)
    cutout = _recenter_and_scale_cutout(cutout, y_bias=0.58)
    cutout = _feather_alpha(cutout, radius=2)
    cutout = _tone_match_cutout_to_background(cutout, bg_img, strength=0.22)
    cutout = _add_drop_shadow(cutout, opacity=80, blur=14, y_offset=14)
    combined = _composite_cutout_over_background(cutout, bg_img)
    buf = io.BytesIO()
    combined.save(buf, format="PNG")
    return buf.getvalue()


def inpaint_background_preserve_product(
    product_image_bytes: bytes,
    style_preset_key: str,
    extra_prompt: str = "",
    *,
    size: int = 1024,
) -> tuple[bytes, bytes, bytes]:
    """
    누끼 알파로 마스크를 만들고, 원본 이미지를 마스크 기반 인페인팅하여
    '제품은 그대로 + 배경만 자연스럽게' 변경한 결과를 만든다.

    반환: (cutout_png, mask_png, inpainted_png)
    """
    base_img = Image.open(io.BytesIO(product_image_bytes)).convert("RGB")
    base_sq = _pad_to_square_rgb(base_img, size=size)
    base_buf = io.BytesIO()
    base_sq.save(base_buf, format="PNG")
    base_png = base_buf.getvalue()

    # rembg를 base_png와 동일한 입력으로 돌려 마스크 정합성 확보
    cutout_png = remove_background_bytes(base_png, max_edge=size)
    cutout = Image.open(io.BytesIO(cutout_png)).convert("RGBA")
    mask_png = _mask_png_from_cutout_alpha(cutout)

    try:
        inpainted_png = inpaint_background_with_mask_png(
            base_png,
            mask_png,
            style_preset_key=style_preset_key,
            extra_prompt=extra_prompt,
        )
    except Exception:
        # 인페인팅 모델 접근이 막힌 계정/프로젝트에서도 기능이 '깨지지' 않게 폴백:
        # 누끼 + 배경 생성 + 자연스러운 합성으로 대체한다.
        bg_bytes = generate_background_scene_bytes(style_preset_key, extra_prompt)
        inpainted_png = merge_cutout_with_background_bytes_png(cutout_png, bg_bytes)
    return cutout_png, mask_png, inpainted_png

def replace_background_with_ai(
    product_image_bytes: bytes,
    style_preset_key: str,
    extra_prompt: str = "",
    *,
    max_cutout_edge: int = 2048,
) -> tuple[bytes, bytes]:
    """
    rembg로 누끼 → OpenAI로 배경 이미지 생성 → 합성한 JPEG.
    반환: (누끼 PNG bytes, 합성 JPEG bytes)
    """
    cutout_png = remove_background_bytes(
        product_image_bytes, max_edge=max_cutout_edge
    )
    bg_bytes = generate_background_scene_bytes(style_preset_key, extra_prompt)
    merged = merge_cutout_with_background_bytes(cutout_png, bg_bytes)
    return cutout_png, merged
