from __future__ import annotations

import base64
import json
from dataclasses import dataclass

from openai import OpenAI

from src.config import STYLE_PRESETS, get_settings


@dataclass(frozen=True)
class AutoBannerSuggestion:
    """이미지 한 장에서 추론한 자동 배너 제안."""

    menu_guess: str
    headline: str
    style_preset_key: str
    background_hint: str = ""


def _image_bytes_to_data_url(image_bytes: bytes) -> str:
    b64 = base64.b64encode(image_bytes).decode("ascii")
    # 업로드는 jpg/png 섞여 들어오지만 data URL은 png로 둬도 대부분 처리됨
    return f"data:image/png;base64,{b64}"


def suggest_banner_from_menu_photo(image_bytes: bytes) -> AutoBannerSuggestion:
    """
    메뉴 사진을 보고:
    - 메뉴/장면을 짧게 요약(menu_guess)
    - 이미지에 넣을 한 줄 카피(headline)
    - 배경 분위기 프리셋(style_preset_key)
    - 배경 추가 힌트(background_hint)
    를 JSON으로 받는다.
    """
    settings = get_settings()
    client = OpenAI(api_key=settings.openai_api_key)

    preset_keys = list(STYLE_PRESETS.keys())
    data_url = _image_bytes_to_data_url(image_bytes)

    system = (
        "당신은 음식 사진을 보고 인스타그램 배너를 자동 제작하는 광고 디렉터입니다. "
        "반드시 JSON만 출력하세요."
    )
    user_text = (
        "아래 사진을 보고 자동 배너 제안을 만들어 주세요.\n"
        f"- style_preset_key는 반드시 다음 중 하나만 선택: {preset_keys}\n"
        "- headline은 한국어 한 줄(최대 18자, 이모지/해시태그/따옴표/마침표 없이)\n"
        "- menu_guess는 메뉴/장면을 한국어로 아주 짧게\n"
        "- background_hint는 배경 인페인팅에 도움이 되는 한 문장(선택)\n\n"
        "출력 JSON 스키마:\n"
        "{\n"
        '  "menu_guess": "...",\n'
        '  "headline": "...",\n'
        '  "style_preset_key": "...",\n'
        '  "background_hint": "..." \n'
        "}\n"
    )

    resp = client.chat.completions.create(
        model=settings.openai_chat_model,
        temperature=1,
        messages=[
            {"role": "system", "content": system},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_text},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            },
        ],
    )
    raw = (resp.choices[0].message.content or "").strip()
    try:
        data = json.loads(raw)
    except Exception:
        # 모델이 앞뒤로 설명을 붙이는 경우를 대비해 JSON 덩어리만 추출
        start = raw.find("{")
        end = raw.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise RuntimeError(f"자동 배너 JSON 파싱 실패: {raw[:400]}")
        data = json.loads(raw[start : end + 1])

    menu_guess = str(data.get("menu_guess", "")).strip() or "메뉴 사진"
    headline = str(data.get("headline", "")).strip() or "오늘의 추천"
    style = str(data.get("style_preset_key", "")).strip()
    bg_hint = str(data.get("background_hint", "")).strip()

    if style not in preset_keys:
        style = preset_keys[0]

    headline = headline.replace("\n", " ").strip()
    if len(headline) > 22:
        headline = headline[:22].rstrip()

    return AutoBannerSuggestion(
        menu_guess=menu_guess,
        headline=headline,
        style_preset_key=style,
        background_hint=bg_hint,
    )

