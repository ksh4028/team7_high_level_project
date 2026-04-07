"""광고 카피 LLM용 프롬프트 (기획서 Step 1)."""

COPYWRITER_SYSTEM = (
    "당신은 10년 차 광고 카피라이터입니다. "
    "입력된 제품·메뉴 설명과 톤에 맞춰 인스타그램에 올리기 좋은 "
    "짧고 강한 문구를 제안합니다."
)


def build_ad_copy_user_prompt(
    product_description: str,
    style_tone: str,
) -> str:
    return (
        f"[제품/메뉴 설명]\n{product_description}\n\n"
        f"[톤/스타일]\n{style_tone}\n\n"
        "위 내용을 바탕으로 인스타그램 포스트용 문구를 딱 3개만 제안해 주세요. "
        "각 문구는 한 줄로 짧게 적어 주세요. "
        "번호(1. 2. 3.)만 붙이고 다른 설명은 하지 마세요."
    )


def build_hashtag_prompt(menu_name: str, region_hint: str | None) -> str:
    region = region_hint or "한국 로컬"
    return (
        f"메뉴명: {menu_name}\n"
        f"지역/분위기 힌트: {region}\n\n"
        "인스타그램용 관련 해시태그를 8~12개 제안해 주세요. "
        "#으로 시작하고 공백으로 구분해 한 줄로만 출력하세요."
    )


def build_weather_menu_prompt(city: str, weather_summary: str) -> str:
    return (
        f"도시: {city}\n오늘 날씨: {weather_summary}\n\n"
        "이 날씨에 어울리는 메뉴 추천 문구를 2문장으로, "
        "동네 소상공인 홍보 톤으로 작성해 주세요."
    )
