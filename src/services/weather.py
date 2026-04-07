"""OpenWeatherMap 등 날씨 API 스텁."""

from __future__ import annotations

import httpx

from src.config import get_settings


async def fetch_weather_summary(city: str, country_code: str = "KR") -> str:
    """
    도시 이름으로 짧은 날씨 요약 문자열.

    OPENWEATHER_API_KEY 없으면 고정 문구 반환.
    """
    settings = get_settings()
    if not settings.openweather_api_key:
        return "날씨 API 키 미설정(데모). 맑고 선선한 가을 날씨로 가정합니다."

    url = "https://api.openweathermap.org/data/2.5/weather"
    params = {
        "q": f"{city},{country_code}",
        "appid": settings.openweather_api_key,
        "units": "metric",
        "lang": "kr",
    }
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.get(url, params=params)
        r.raise_for_status()
        data = r.json()
    desc = ", ".join(w["description"] for w in data.get("weather", []))
    temp = data.get("main", {}).get("temp")
    if temp is not None:
        return f"{desc}, 기온 약 {temp:.0f}°C"
    return desc or "날씨 정보 없음"
