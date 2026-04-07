"""로컬 전용 AI 광고 스튜디오 — 배포 없이 PC에서만 실행."""

from __future__ import annotations

import asyncio

import streamlit as st

from src.config import STYLE_PRESETS
from src.local_output import save_output, save_text
from src.paths import outputs_dir, project_root
from src.services.ad_copy import menu_line_for_weather, suggest_ad_copy, suggest_hashtags
from src.services.banner_auto import suggest_banner_from_menu_photo
from src.services.dalle_image import generate_food_hero_image_bytes
from src.services.dalle_image import generate_background_scene_bytes
from src.services.image_pipeline import (
    InpaintRequest,
    compose_cutout_on_solid_background,
    inpaint_background_preserve_product,
    inpaint_preserve_product,
    merge_cutout_with_background_bytes,
)
from src.services.remove_bg import remove_background_bytes
from src.services.typography import (
    hex_to_rgb,
    list_font_choices,
    measure_text_block,
    overlay_text_on_image,
)
from src.services.weather import fetch_weather_summary


def _check_env() -> str | None:
    try:
        from src.config import get_settings

        get_settings()
    except Exception as e:
        return str(e)
    return None


def _friendly_openai_error(e: Exception) -> str:
    msg = str(e)
    low = msg.lower()
    if "does not have access to model" in low or "model_not_found" in low or "403" in low:
        return (
            "OpenAI 모델 접근 권한 문제로 보입니다.\n\n"
            "- `.env`의 `OPENAI_CHAT_MODEL`을 **본인 계정에서 사용 가능한 모델명**으로 바꿔 보세요.\n"
            "- OpenAI 콘솔에서 **Billing/결제 설정**과 **프로젝트 권한**(모델 사용 가능 여부)을 확인하세요.\n"
            "- 키가 조직/프로젝트 제한 키라면, 권한 있는 키로 교체해야 합니다.\n\n"
            f"원문 오류: {msg}"
        )
    return msg


def _center_image(data: bytes, caption: str, *, width: int = 520) -> None:
    """결과 프리뷰가 화면을 과점유하지 않도록 '가운데 고정 + 적당한 폭'으로 표시."""
    c1, c2, c3 = st.columns([1, 2, 1])
    with c2:
        st.image(data, caption=caption, width=width)


st.set_page_config(
    page_title="AI 광고 스튜디오 (로컬)",
    page_icon="🍽️",
    layout="wide",
)

env_err = _check_env()
if env_err:
    st.error("설정 오류: " + env_err)
    st.info(
        f"프로젝트 폴더 `{project_root()}` 에 `.env` 파일을 두고 "
        "`OPENAI_API_KEY=...` 를 넣어 주세요. `.env.example` 을 참고하면 됩니다."
    )
    st.stop()

st.title("🍽️ AI 광고 스튜디오")
st.caption("로컬 전용 · 인터넷(API 호출)만 사용 · 별도 서버 배포 없음")

with st.sidebar:
    st.header("로컬 설정")
    st.caption(f"프로젝트: `{project_root()}`")
    st.caption(f"결과 저장 폴더: `{outputs_dir()}`")
    autosave = st.toggle("생성물을 outputs 폴더에 자동 저장", value=True)
    st.divider()
    st.markdown(
        "**사용 순서 제안**\n"
        "1. 카피·해시태그 탭에서 문구 확정\n"
        "2. 이미지 탭에서 사진 업로드 또는 DALL·E 생성\n"
        "3. 합성 후 다운로드 또는 outputs 폴더 확인"
    )

tab_copy, tab_img, tab_weather = st.tabs(
    ["카피 · 해시태그", "이미지 (업로드 / DALL·E)", "날씨 연동"]
)

with tab_copy:
    col1, col2 = st.columns(2)
    with col1:
        product = st.text_area(
            "제품·메뉴 설명",
            placeholder="예: 매콤달콤한 국물 떡볶이",
            height=140,
        )
        tone = st.selectbox(
            "톤",
            ["감성적", "공격적 프로모", "친근 동네 맛집", "고급 다이닝"],
        )
    with col2:
        if st.button("카피 3줄 생성", type="primary"):
            if not product.strip():
                st.warning("메뉴 설명을 입력해 주세요.")
            else:
                try:
                    with st.spinner("GPT-4o mini 호출 중…"):
                        text = suggest_ad_copy(product, tone)
                    st.session_state["last_copy"] = text
                    if autosave:
                        p = save_text("ad_copy", text)
                        st.toast(f"저장됨: {p.name}", icon="💾")
                except Exception as e:
                    st.error("API 오류:\n\n" + _friendly_openai_error(e))
        if st.session_state.get("last_copy"):
            st.markdown(st.session_state["last_copy"])
            st.download_button(
                "카피 텍스트 다운로드 (.txt)",
                st.session_state["last_copy"].encode("utf-8"),
                file_name="ad_copy.txt",
                mime="text/plain",
            )

    st.divider()
    c1, c2 = st.columns(2)
    with c1:
        menu_for_tag = st.text_input("해시태그용 메뉴명", value="연남동 카페 디저트")
    with c2:
        region = st.text_input("지역 힌트(선택)", value="연남동")
    if st.button("해시태그 생성"):
        try:
            with st.spinner("해시태그 생성 중…"):
                tags = suggest_hashtags(menu_for_tag, region or None)
            st.session_state["last_tags"] = tags
            st.write(tags)
            if autosave:
                p = save_text("hashtags", tags)
                st.toast(f"저장됨: {p.name}", icon="💾")
        except Exception as e:
            st.error("API 오류:\n\n" + _friendly_openai_error(e))

with tab_img:
    st.markdown(
        "**업로드**: 로컬 색감 보정만 하거나, **누끼(rembg) + AI 배경**으로 장면을 갈아끼운 뒤 문구 합성. "
        "**이미지 생성(OpenAI)**: 메뉴 설명만으로 푸드 사진을 새로 만든 뒤 합성."
    )
    sub_u, sub_d = st.tabs(["① 사진 업로드 + 합성", "② gpt-image-1-mini로 푸드 이미지 + 합성"])

    _font_rows = list_font_choices()
    _font_labels = [row[0] for row in _font_rows]
    _font_path_by_label = {row[0]: row[1] for row in _font_rows}
    st.subheader("문구 스타일 (두 합성 탭 공통)")
    fc1, fc2, fc3 = st.columns(3)
    with fc1:
        _font_lbl = st.selectbox("폰트", _font_labels, key="overlay_font")
    with fc2:
        _text_hex = st.color_picker("글자 색", "#FFFFFF", key="overlay_fill")
    with fc3:
        _stroke_hex = st.color_picker("테두리(외곽선) 색", "#000000", key="overlay_stroke")
    _overlay_font_path = _font_path_by_label[_font_lbl]
    _overlay_fill = hex_to_rgb(_text_hex)
    _overlay_stroke = hex_to_rgb(_stroke_hex)

    with sub_u:
        up = st.file_uploader("메뉴 사진", type=["jpg", "jpeg", "png"])

        st.divider()
        st.subheader("원클릭 자동 배너 (이미지 1장만 업로드)")
        st.caption(
            "사진을 분석해 문구/분위기 프리셋을 자동 선택하고, 마스크 인페인팅으로 배경을 자연스럽게 바꾼 뒤 문구를 합성합니다. "
            "마음에 안 들면 아래 옵션에서 문구/프리셋을 바꿔 다시 생성할 수 있어요."
        )
        auto_bg_mode = st.radio(
            "자동 배경 방식",
            ["단색 배경(자동)", "AI 배경(가능하면)"],
            horizontal=True,
            key="auto_bg_mode",
        )

        if up and st.button("자동으로 만들기", type="primary", key="btn_auto"):
            data = up.getvalue()
            try:
                with st.spinner("사진 분석 → 문구/스타일 추천 중…"):
                    suggestion = suggest_banner_from_menu_photo(data)
                st.session_state["auto_headline"] = suggestion.headline
                st.session_state["auto_preset"] = suggestion.style_preset_key
                st.session_state["auto_extra"] = suggestion.background_hint
                if auto_bg_mode == "단색 배경(자동)":
                    with st.spinner("배경 제거(누끼) → 단색 배경 합성 중…"):
                        cutout_png = remove_background_bytes(data)
                        _, th = measure_text_block(
                            [st.session_state.get("auto_headline", suggestion.headline)],
                            font_size=36,
                            font_path=_overlay_font_path,
                        )
                        base_bytes = compose_cutout_on_solid_background(
                            cutout_png, reserved_bottom_px=32 + th
                        )
                else:
                    with st.spinner("마스크 인페인팅(배경만 변경) 중… (30초~1분 가량)"):
                        _, _, base_bytes = inpaint_background_preserve_product(
                            data,
                            suggestion.style_preset_key,
                            suggestion.background_hint,
                        )
                st.session_state["auto_base"] = base_bytes
            except Exception as e:
                st.error("자동 생성 오류:\n\n" + _friendly_openai_error(e))

        if st.session_state.get("auto_base"):
            st.markdown("**자동 결과 커스텀**")
            cA, cB = st.columns(2)
            with cA:
                _keys = list(STYLE_PRESETS.keys())
                _default = st.session_state.get("auto_preset", _keys[0])
                auto_preset = st.selectbox(
                    "프리셋(배경 분위기)",
                    _keys,
                    index=_keys.index(_default) if _default in _keys else 0,
                    key="auto_preset_sel",
                )
            with cB:
                auto_headline = st.text_input(
                    "문구(자동 제안 수정 가능)",
                    value=st.session_state.get("auto_headline", "오늘의 추천"),
                    key="auto_headline_in",
                )
            auto_extra = st.text_input(
                "배경 힌트(선택)",
                value=st.session_state.get("auto_extra", ""),
                key="auto_extra_in",
            )
            auto_font = st.slider("글자 크기(자동 결과)", 24, 64, 36, key="auto_font")

            if st.button("배경 다시 만들기", key="btn_auto_rebg"):
                try:
                    if auto_bg_mode == "단색 배경(자동)":
                        with st.spinner("배경 제거(누끼) → 단색 배경 합성 중…"):
                            cutout_png = remove_background_bytes(up.getvalue())
                            _, th = measure_text_block(
                                [auto_headline],
                                font_size=auto_font,
                                font_path=_overlay_font_path,
                            )
                            base_bytes = compose_cutout_on_solid_background(
                                cutout_png, reserved_bottom_px=32 + th
                            )
                    else:
                        with st.spinner("마스크 인페인팅 재생성 중…"):
                            _, _, base_bytes = inpaint_background_preserve_product(
                                up.getvalue(),
                                auto_preset,
                                auto_extra,
                            )
                    st.session_state["auto_base"] = base_bytes
                    st.session_state["auto_preset"] = auto_preset
                    st.session_state["auto_extra"] = auto_extra
                except Exception as e:
                    st.error("인페인팅 오류:\n\n" + _friendly_openai_error(e))

            with st.spinner("문구 합성 중…"):
                final_auto = overlay_text_on_image(
                    st.session_state["auto_base"],
                    [auto_headline],
                    font_size=auto_font,
                    font_path=_overlay_font_path,
                    fill=_overlay_fill,
                    stroke_fill=_overlay_stroke,
                )
            _center_image(final_auto, "원클릭 자동 배너 결과")
            st.download_button(
                "자동 배너 JPEG 다운로드",
                final_auto,
                file_name="banner_auto.jpg",
                mime="image/jpeg",
                key="dl_auto_banner",
            )

        upload_mode = st.radio(
            "이미지 처리",
            ["로컬 색감 보정만", "단색 배경(자동)", "누끼 + AI 배경 생성", "마스크 인페인팅(자연스럽게)"],
            key="upload_mode",
            horizontal=True,
        )
        st.caption(
            "「누끼 + AI 배경」은 rembg로 피사체를 분리한 뒤, OpenAI 이미지 API로 새 배경을 생성해 합칩니다 "
            "(API 비용 1회). 첫 누끼 실행 시 세그멘테이션 모델을 내려받을 수 있습니다."
        )
        preset_label_u = (
            "배경 분위기 프리셋 (AI 생성/인페인팅)"
            if upload_mode in ("누끼 + AI 배경 생성", "마스크 인페인팅(자연스럽게)")
            else "스타일 프리셋 (색감 보정)"
        )
        preset_u = st.selectbox(preset_label_u, list(STYLE_PRESETS.keys()), key="pu")
        extra_label_u = (
            "배경에 반영할 추가 설명 (선택)"
            if upload_mode in ("누끼 + AI 배경 생성", "마스크 인페인팅(자연스럽게)")
            else "추가 메모 (향후 인페인팅 연동 시)"
        )
        extra = st.text_input(extra_label_u, value="", key="ex")
        headline_u = st.text_input("이미지에 넣을 문구", value="오늘의 추천 메뉴", key="hu")
        font_u = st.slider("글자 크기", 24, 64, 36, key="fu")

        if up and st.button("합성하기", key="btn_u"):
            data = up.getvalue()
            try:
                if upload_mode == "단색 배경(자동)":
                    with st.spinner("배경 제거(누끼) 중…"):
                        cutout_png = remove_background_bytes(data)
                    with st.spinner("단색 배경 합성 중…"):
                        _, th = measure_text_block(
                            [headline_u],
                            font_size=font_u,
                            font_path=_overlay_font_path,
                        )
                        merged_jpeg = compose_cutout_on_solid_background(
                            cutout_png, reserved_bottom_px=32 + th
                        )
                    with st.spinner("문구 합성 중…"):
                        final_bytes = overlay_text_on_image(
                            merged_jpeg,
                            [headline_u],
                            font_size=font_u,
                            font_path=_overlay_font_path,
                            fill=_overlay_fill,
                            stroke_fill=_overlay_stroke,
                        )
                    _center_image(final_bytes, "단색 배경 + 문구 합성 결과")
                    if autosave:
                        p0 = save_output("cutout", cutout_png, "png")
                        p1 = save_output("banner_solid_bg", final_bytes, "jpg")
                        st.success(f"저장:\n- `{p0}`\n- `{p1}`")
                    st.download_button(
                        "최종 JPEG 다운로드",
                        final_bytes,
                        file_name="banner_solid_bg.jpg",
                        mime="image/jpeg",
                        key="dl_u_solid",
                    )
                elif upload_mode == "누끼 + AI 배경 생성":
                    with st.spinner("배경 제거(누끼) 중…"):
                        cutout_png = remove_background_bytes(data)
                    with st.spinner("AI 배경 이미지 생성 중… (30초~1분 가량)"):
                        bg_bytes = generate_background_scene_bytes(preset_u, extra)
                    with st.spinner("배경과 합성 중…"):
                        merged_jpeg = merge_cutout_with_background_bytes(
                            cutout_png, bg_bytes
                        )
                    with st.spinner("문구 합성 중…"):
                        final_bytes = overlay_text_on_image(
                            merged_jpeg,
                            [headline_u],
                            font_size=font_u,
                            font_path=_overlay_font_path,
                            fill=_overlay_fill,
                            stroke_fill=_overlay_stroke,
                        )
                    _center_image(cutout_png, "누끼(배경 제거)")
                    _center_image(final_bytes, "AI 배경 + 문구 합성 결과")
                    if autosave:
                        p0 = save_output("cutout", cutout_png, "png")
                        p1 = save_output("banner_ai_bg", final_bytes, "jpg")
                        st.success(f"저장:\n- `{p0}`\n- `{p1}`")
                    c_dl_u1, c_dl_u2 = st.columns(2)
                    with c_dl_u1:
                        st.download_button(
                            "누끼 PNG 다운로드",
                            cutout_png,
                            file_name="cutout.png",
                            mime="image/png",
                            key="dl_cutout",
                        )
                    with c_dl_u2:
                        st.download_button(
                            "최종 JPEG 다운로드",
                            final_bytes,
                            file_name="banner_ai_bg.jpg",
                            mime="image/jpeg",
                            key="dl_u_aibg",
                        )
                elif upload_mode == "마스크 인페인팅(자연스럽게)":
                    with st.spinner("누끼/마스크 생성 + 인페인팅 중… (30초~1분 가량)"):
                        cutout_png, mask_png, inpainted_png = inpaint_background_preserve_product(
                            data,
                            preset_u,
                            extra,
                        )
                    with st.spinner("문구 합성 중…"):
                        final_bytes = overlay_text_on_image(
                            inpainted_png,
                            [headline_u],
                            font_size=font_u,
                            font_path=_overlay_font_path,
                            fill=_overlay_fill,
                            stroke_fill=_overlay_stroke,
                        )
                    _center_image(inpainted_png, "인페인팅 결과(배경만 변경)")
                    _center_image(final_bytes, "인페인팅 + 문구 합성 결과")
                    if autosave:
                        p0 = save_output("cutout", cutout_png, "png")
                        p1 = save_output("mask", mask_png, "png")
                        p2 = save_output("banner_inpaint", final_bytes, "jpg")
                        st.success(f"저장:\n- `{p0}`\n- `{p1}`\n- `{p2}`")
                    c_dl_i1, c_dl_i2, c_dl_i3 = st.columns(3)
                    with c_dl_i1:
                        st.download_button(
                            "누끼 PNG",
                            cutout_png,
                            file_name="cutout.png",
                            mime="image/png",
                            key="dl_cutout_inpaint",
                        )
                    with c_dl_i2:
                        st.download_button(
                            "마스크 PNG",
                            mask_png,
                            file_name="mask.png",
                            mime="image/png",
                            key="dl_mask_inpaint",
                        )
                    with c_dl_i3:
                        st.download_button(
                            "최종 JPEG",
                            final_bytes,
                            file_name="banner_inpaint.jpg",
                            mime="image/jpeg",
                            key="dl_final_inpaint",
                        )
                else:
                    with st.spinner("이미지 처리 중…"):
                        processed = inpaint_preserve_product(
                            InpaintRequest(
                                product_image_bytes=data,
                                style_preset_key=preset_u,
                                extra_prompt=extra,
                            )
                        )
                        final_bytes = overlay_text_on_image(
                            processed,
                            [headline_u],
                            font_size=font_u,
                            font_path=_overlay_font_path,
                            fill=_overlay_fill,
                            stroke_fill=_overlay_stroke,
                        )
                    _center_image(final_bytes, "합성 결과")
                    if autosave:
                        p = save_output("banner_upload", final_bytes, "jpg")
                        st.success(f"저장: `{p}`")
                    st.download_button(
                        "JPEG 다운로드",
                        final_bytes,
                        file_name="banner_upload.jpg",
                        mime="image/jpeg",
                    )
            except Exception as e:
                st.error(str(e))

    with sub_d:
        menu_desc = st.text_area(
            "메뉴·장면 설명 (영·한 모두 가능)",
            value="뜨끈한 국물 떡볶이, 김이 나는 접시",
            height=100,
            key="md",
        )
        preset_d = st.selectbox("스타일 프리셋", list(STYLE_PRESETS.keys()), key="pd")
        headline_d = st.text_input("이미지에 넣을 문구", value="오늘의 추천 메뉴", key="hd")
        font_d = st.slider("글자 크기", 24, 64, 36, key="fd")
        st.caption("이미지 생성에는 1회당 API 비용이 발생합니다.")

        if st.button("푸드 이미지 생성 후 합성", type="primary", key="btn_d"):
            if not menu_desc.strip():
                st.warning("메뉴 설명을 입력해 주세요.")
            else:
                try:
                    with st.spinner("gpt-image-1-mini로 이미지 생성 중… (30초~1분 가량)"):
                        raw_img = generate_food_hero_image_bytes(menu_desc, preset_d)
                    with st.spinner("문구 합성 중…"):
                        final_bytes = overlay_text_on_image(
                            raw_img,
                            [headline_d],
                            font_size=font_d,
                            font_path=_overlay_font_path,
                            fill=_overlay_fill,
                            stroke_fill=_overlay_stroke,
                        )
                    _center_image(final_bytes, "최종 배너")
                    c1, c2 = st.columns(2)
                    with c1:
                        if autosave:
                            p1 = save_output("dalle_raw", raw_img, "png")
                            p2 = save_output("banner_dalle", final_bytes, "jpg")
                            st.success(f"저장:\n- `{p1}`\n- `{p2}`")
                    with c2:
                        st.download_button(
                            "최종 JPEG 다운로드",
                            final_bytes,
                            file_name="banner_dalle.jpg",
                            mime="image/jpeg",
                            key="dl_d",
                        )
                except Exception as e:
                    st.error("오류:\n\n" + _friendly_openai_error(e))

with tab_weather:
    st.markdown("OpenWeatherMap 키가 `.env`에 있으면 실제 날씨를, 없으면 데모 문구를 씁니다.")
    city = st.text_input("도시 (영문 권장)", value="Seoul")
    if st.button("날씨 기반 추천 문구"):
        async def _go():
            summary = await fetch_weather_summary(city)
            line = menu_line_for_weather(city, summary)
            return summary, line

        try:
            with st.spinner("날씨·LLM…"):
                summary, line = asyncio.run(_go())
            st.write("**날씨 요약:**", summary)
            st.write("**추천 문구:**", line)
            if autosave:
                blob = f"{summary}\n\n{line}"
                p = save_text("weather_suggest", blob)
                st.toast(f"저장됨: {p.name}", icon="💾")
        except Exception as e:
            st.error(_friendly_openai_error(e))

st.divider()
st.caption(
    "선택: 같은 폴더에서 API 서버를 쓰려면 "
    "`uvicorn api.main:app --reload` (로컬호스트만)"
)
