"""FastAPI 백엔드 뼈대 — Streamlit·모바일 등에서 REST로 연동 가능."""

from __future__ import annotations

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import Response

from src.config import STYLE_PRESETS
from src.services.ad_copy import suggest_ad_copy, suggest_hashtags
from src.services.image_pipeline import InpaintRequest, inpaint_preserve_product
from src.services.typography import overlay_text_on_image

app = FastAPI(title="Team7 AI Ad Studio", version="0.1.0")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/ad-copy")
def post_ad_copy(product_description: str = Form(...), style_tone: str = Form(...)):
    text = suggest_ad_copy(product_description, style_tone)
    return {"ad_copy": text}


@app.post("/api/hashtags")
def post_hashtags(menu_name: str = Form(...), region_hint: str | None = Form(None)):
    tags = suggest_hashtags(menu_name, region_hint)
    return {"hashtags": tags}


@app.post("/api/preview-banner")
async def post_preview_banner(
    file: UploadFile = File(...),
    style_preset: str = Form("감성 카페"),
    headline: str = Form("오늘의 추천 메뉴"),
):
    raw = await file.read()
    out_img = inpaint_preserve_product(
        InpaintRequest(product_image_bytes=raw, style_preset_key=style_preset)
    )
    lines = [headline]
    final_bytes = overlay_text_on_image(out_img, lines)
    return Response(content=final_bytes, media_type="image/jpeg")


@app.get("/api/style-presets")
def get_style_presets():
    return {"presets": list(STYLE_PRESETS.keys())}
