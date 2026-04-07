# AI 광고 스튜디오 (팀7)

카페·소규모 음식점용 **광고 카피**, **해시태그**, **푸드 이미지 생성**, **이미지에 문구 합성**을 한 화면에서 시험해 볼 수 있는 **로컬 전용** 도구임. 배포 없이 PC에서 Streamlit만 켜면 됨.

## 주요 기능 (Streamlit UI)

앱은 상단 탭으로 기능이 나뉨.

| 탭 | 하는 일 | 입력 | 출력 |
|----|---------|------|------|
| **카피 · 해시태그** | 메뉴 설명과 톤에 맞는 **인스타용 카피 3줄**(LLM) | 제품·메뉴 설명, 톤 선택 | 카피 텍스트, `.txt` 다운로드 / `outputs/` 저장(옵션) |
| ↑ 같은 탭 | **해시태그** 생성 | 메뉴명, 지역 힌트(선택) | 해시태그 한 줄 |
| **이미지 (업로드 / 생성)** | **① 업로드**: 직접 찍은 사진에 로컬 색감 보정 후 문구 합성 | 이미지 파일, 스타일 프리셋, 헤드라인, 글자 크기 | 합성 JPEG, 다운로드 / `outputs/` |
| ↑ 서브탭 **②** | **② 생성**: 메뉴 설명만으로 **푸드 이미지 생성**(`OPENAI_IMAGE_MODEL`, 기본 `gpt-image-1-mini`) 후 합성 | 메뉴·장면 설명, 프리셋, 헤드라인 | 원본 이미지·최종 JPEG, 다운로드 / `outputs/` |
| **날씨 연동** | 날씨 요약(실 API 또는 데모) + **메뉴 추천 문구**(LLM) | 도시명(영문 권장) | 날씨 요약 + 2문장 추천 |

**사이드바**

- 프로젝트 루트·`outputs` 경로 표시함
- **생성물 자동 저장** 토글: 켜면 카피·해시태그·이미지 등이 `outputs/`에 타임스탬프 파일로 저장됨

**워크플로 예시**

1. 카피 탭에서 문구 확정 → 필요하면 해시태그 생성  
2. 이미지 탭에서 업로드 합성 또는 생성 합성  
3. `outputs/` 또는 다운로드 버튼으로 결과 수집  

## 필요 환경

- **Python 3.10+** (쓰는 게 나음)
- **OpenAI API 키** (캠프/프로젝트에서 준 키 쓰면 됨)
- 인터넷 연결 (API 호출용)

## 빠른 시작

1. 저장소 클론한 뒤 프로젝트 루트(`team7_high_level_project`)로 가면 됨

2. 환경 변수 파일 만들기

   ```bash
   copy .env.example .env
   ```

   `.env`에 `OPENAI_API_KEY` 넣으면 됨. **`.env`는 Git에 올리면 안 됨.**

3. **Windows**면 `run.bat` 더블클릭하거나 터미널에서 실행

   ```bat
   run.bat
   ```

   처음 실행 때 가상환경(`.venv`) 만들고 `pip install` 돌아감

4. 브라우저에서 뜨는 Streamlit 앱에서 기능 쓰면 됨

### 수동 실행 (선택)

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

## 환경 변수 (`.env`)

| 변수 | 설명 | 기본값(코드 상) |
|------|------|-----------------|
| `OPENAI_API_KEY` | OpenAI API 키 (필수) | — |
| `OPENAI_CHAT_MODEL` | 카피·해시태그용 채팅 모델 | `gpt-5-mini` |
| `OPENAI_IMAGE_MODEL` | 이미지 생성 모델 | `gpt-image-1-mini` |
| `OPENWEATHER_API_KEY` | OpenWeatherMap (선택) | 없으면 데모 문구 |
| `SDXL_API_URL` | 로컬 SDXL 연동 URL (선택) | 미설정이면 PIL 보정만 |

채팅 모델(`gpt-5-mini` 등)은 **temperature가 1만 허용**되는 경우가 있어서, 앱에서는 고정값으로 호출함.

## API 키 점검 스크립트

어디서 돌리든 프로젝트 루트의 `.env` 읽어서 인증·채팅 호출 테스트함.

```bash
python scripts/test_openai_key.py
```

## 선택: FastAPI (로컬)

REST로 붙여보려면:

```bash
uvicorn api.main:app --reload
```

기본 주소: `http://127.0.0.1:8000` (문서: `/docs`)

| 메서드 | 경로 | 설명 |
|--------|------|------|
| GET | `/health` | 헬스 체크 |
| POST | `/api/ad-copy` | 폼: `product_description`, `style_tone` → 카피 텍스트 |
| POST | `/api/hashtags` | 폼: `menu_name`, `region_hint`(선택) |
| POST | `/api/preview-banner` | 멀티파트: 이미지 + `style_preset` + `headline` → JPEG |
| GET | `/api/style-presets` | 스타일 프리셋 키 목록 |

## 프로젝트 구조 (폴더 트리)

```
team7_high_level_project/
├── streamlit_app.py       # Streamlit 단일 페이지 앱 (탭 UI, 서비스 호출)
├── run.bat                # venv 생성·의존성 설치·streamlit 실행 (Windows)
├── requirements.txt
├── .env.example           # 환경 변수 템플릿 (키는 커밋 금지)
├── .gitignore
├── .streamlit/
│   └── config.toml       # 테마·로컬 서버 옵션
├── README.md
├── api/
│   ├── __init__.py
│   └── main.py           # FastAPI 앱 (선택 REST)
├── scripts/
│   └── test_openai_key.py   # GET /models + POST /chat/completions 스모크 테스트
└── src/
    ├── __init__.py
    ├── config.py         # dotenv 로드, Settings, 스타일 프리셋·이미지 품질 접미사
    ├── prompts.py        # 카피라이터 시스템/유저 프롬프트, 해시태그·날씨용 프롬프트
    ├── paths.py          # 프로젝트 루트·outputs 디렉터리 경로
    ├── local_output.py   # outputs/ 에 바이트·텍스트 저장 헬퍼
    └── services/
        ├── ad_copy.py         # OpenAI Chat: 카피·해시태그·날씨 연동 문구 (모델 폴백·temp=1)
        ├── dalle_image.py     # OpenAI Images: 푸드 히어로 생성 (GPT 이미지 모델은 b64 디코딩)
        ├── image_pipeline.py  # 업로드 이미지: 프리셋별 PIL 색감 보정 (SDXL URL은 향후 확장)
        ├── typography.py     # Pillow: 이미지 하단에 멀티라인 텍스트·스트로크
        └── weather.py        # OpenWeatherMap 비동기 조회 (키 없으면 고정 데모 문구)
```

## 모듈·데이터 흐름 (요약)

- **텍스트 생성**: `streamlit_app` → `ad_copy` → OpenAI Chat (`OPENAI_CHAT_MODEL`, 실패 시 `gpt-5-nano` 등 순차 폴백)  
- **이미지 생성**: `streamlit_app` → `dalle_image` → OpenAI Images (`OPENAI_IMAGE_MODEL`) → 바이트  
- **업로드 보정**: `streamlit_app` → `image_pipeline` (로컬 PIL) → 바이트  
- **합성**: 위 바이트 → `typography.overlay_text_on_image` → 최종 JPEG  
- **저장**: `local_output.save_output` / `save_text` → `outputs/`  

생성물은 사이드바 옵션에 따라 **`outputs/`** 폴더에 저장됨. 이 폴더는 `.gitignore`에 들어있을 수 있음.

## 향후 배포용으로 바꿀 때 참고할 방향

지금 구조는 **“개인 PC에서 바로 켜서 쓰는 데모”**에 맞춰져 있음. 공개 서비스로 올리려면 아래 축으로 나눠서 수정·보강하는 게 보통임.

### 1) UI와 API 역할 분리

- **Streamlit**은 프로토타입·내부 도구용으로 두고, 배포용 **웹 프론트**(React, Next.js, Vue 등)를 새로 두거나,
- **FastAPI(`api/main.py`)** 를 “백엔드 단일 진입점”으로 키워서, 프론트는 REST/JSON만 부르게 만들면 됨
- Streamlit만 클라우드에 올리는 방식([Streamlit Community Cloud](https://streamlit.io/cloud) 등)도 가능한데, **사용자 인증·파일 저장·과금 제어**는 제한이 있어서 실서비스엔 FastAPI+전용 프론트 조합이 더 흔함

### 2) 비밀·환경 설정

- `.env` 의존 줄이고, 배포 플랫폼 **시크릿 저장소**(Vercel/AWS Parameter Store 등)에 `OPENAI_API_KEY` 등 넣으면 됨
- **OpenAI 키는 무조건 서버에서만** 씀. 브라우저에 키 내리거나 프론트 번들에 넣으면 안 됨
- 단계별로 `dev` / `staging` / `prod` 나누고, 모델명·한도도 환경별로 분리하는 게 좋음

### 3) FastAPI를 “운영 가능한” 수준으로

- **CORS**: 허용할 프론트 도메인만 지정
- **업로드 제한**: 파일 크기·확장자· MIME 검증, 악성 파일 대비
- **타임아웃·재시도**: 이미지 생성은 수십 초 걸릴 수 있어서, 동기 요청만으로 버티기 어렵면 **백그라운드 작업 + 작업 ID 폴링**(또는 Webhook) 패턴 검토하면 됨
- **프로세스 구동**: 로컬 `uvicorn --reload` 대신 프로덕션용 워커 수·로깅·헬스체크(`/health` 활용) 명시
- 필요하면 **Docker**로 이미지화해서 동일 환경에 배포

### 4) 파일·이미지 저장소

- 지금은 서버 로컬 디스크 **`outputs/`** 에 씀. 클라우드에선 인스턴스 바뀌면 날아가니까 **S3·GCS·Azure Blob** 같은 객체 스토리지로 옮기고 URL만 주는 방식이 안전함
- 업로드 원본·생성본 **보관 기간·삭제 정책**(GDPR/개인정보)도 정해야 함

### 5) 인증·남용 방지·비용 통제

- 배포 후엔 **로그인**(OAuth, 이메일 등) 또는 **API 키(팀 전용)** 으로 호출 주체 제한
- **Rate limiting**(IP·계정별 요청 수 제한)으로 OpenAI 과금 폭주 막기
- 이미지 생성은 비용 커서 **일일 쿼터**, **유료 플랜만 허용** 같은 규칙을 API 뒤에 두는 게 나음

### 6) 타이포그래피·폰트

- `typography.py`는 Windows 한글 폰트 경로에 기대고 있음. Linux 컨테이너에선 **폰트 파일을 이미지에 같이 넣거나**, 서버에 Noto 등 깔고 경로 고정해야 함

### 7) 관측·운영

- 구조화된 **로그**(요청 ID, 사용자 ID, 모델명, 토큰/비용 메타데이터)
- **에러 알림**(Slack, 이메일 등) + **대시보드**(요청 수, 실패율)
- OpenAI **429/503** 대비 백오프·큐잉

### 8) 한 줄 요약

**“Streamlit은 데모 전용으로 두거나 빼고, FastAPI 중심 + 프론트 분리 + 시크릿/스토리지/인증/한도 붙이기”** 가 배포로 가는 대표 방향임.

