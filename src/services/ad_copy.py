from __future__ import annotations

from openai import OpenAI

from src.config import get_settings
from src.prompts import (
    COPYWRITER_SYSTEM,
    build_ad_copy_user_prompt,
    build_hashtag_prompt,
    build_weather_menu_prompt,
)

_FALLBACK_CHAT_MODELS = [
    "gpt-5-mini",
    "gpt-5-nano",
]


def _is_model_access_error(e: Exception) -> bool:
    msg = str(e).lower()
    return any(
        s in msg
        for s in [
            "model_not_found",
            "does not have access to model",
            "invalid_request_error",
            "403",
        ]
    )


def _chat_complete(messages: list[dict], temperature: float) -> str:
    settings = get_settings()
    client = OpenAI(api_key=settings.openai_api_key)

    tried: list[str] = []
    models = [settings.openai_chat_model] + [
        m for m in _FALLBACK_CHAT_MODELS if m != settings.openai_chat_model
    ]
    last_err: Exception | None = None
    for model in models:
        tried.append(model)
        try:
            resp = client.chat.completions.create(
                model=model,
                messages=messages,
                # gpt-5 계열은 temperature가 1만 지원되는 경우가 있어 안전값으로 고정
                temperature=1,
            )
            return (resp.choices[0].message.content or "").strip()
        except Exception as e:
            last_err = e
            if _is_model_access_error(e):
                continue
            raise

    raise RuntimeError(
        "사용 가능한 채팅 모델을 찾지 못했습니다. "
        f"시도한 모델: {tried}. 마지막 오류: {last_err}"
    )


def suggest_ad_copy(product_description: str, style_tone: str) -> str:
    user = build_ad_copy_user_prompt(product_description, style_tone)
    return _chat_complete(
        messages=[
            {"role": "system", "content": COPYWRITER_SYSTEM},
            {"role": "user", "content": user},
        ],
        temperature=0.85,
    )


def suggest_hashtags(menu_name: str, region_hint: str | None = None) -> str:
    return _chat_complete(
        messages=[{"role": "user", "content": build_hashtag_prompt(menu_name, region_hint)}],
        temperature=0.7,
    )


def menu_line_for_weather(city: str, weather_summary: str) -> str:
    return _chat_complete(
        messages=[{"role": "user", "content": build_weather_menu_prompt(city, weather_summary)}],
        temperature=0.8,
    )
