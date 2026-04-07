from dataclasses import dataclass
import os

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    openai_api_key: str
    openai_chat_model: str
    openai_image_model: str
    openai_image_edit_model: str
    openweather_api_key: str | None
    sdxl_api_url: str | None


def get_settings() -> Settings:
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "OPENAI_API_KEY가 없습니다. .env 파일을 만드세요."
        )
    return Settings(
        openai_api_key=key,
        openai_chat_model=os.getenv("OPENAI_CHAT_MODEL", "gpt-5-mini").strip(),
        openai_image_model=os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-1-mini").strip(),
        # OpenAI Images edits(인페인팅)은 현재 dall-e-2만 허용되는 경우가 있어 분리
        openai_image_edit_model=os.getenv("OPENAI_IMAGE_EDIT_MODEL", "dall-e-2").strip(),
        openweather_api_key=os.getenv("OPENWEATHER_API_KEY") or None,
        sdxl_api_url=os.getenv("SDXL_API_URL") or None,
    )


IMAGE_QUALITY_SUFFIX = (
    "high resolution, appetizing, professional food photography, 8k, highly detailed"
)

STYLE_PRESETS: dict[str, str] = {
    "감성 카페": "warm sunlight, white tones, wooden table, cozy cafe atmosphere",
    "전통 한식당": "neat hanji texture feeling, porcelain bowls, warm traditional lighting",
    "트렌디 맛집": "intense colors, neon signs, hip modern interior",
}
