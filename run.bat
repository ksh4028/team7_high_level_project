@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo [1/2] 가상환경 생성 중...
  python -m venv .venv
  call .venv\Scripts\activate.bat
  echo [2/2] 패키지 설치 중...
  pip install -r requirements.txt
) else (
  call .venv\Scripts\activate.bat
)

echo.
echo Streamlit 실행 — 브라우저가 열리면 로컬에서만 사용하세요.
echo 종료: 터미널에서 Ctrl+C
echo.
streamlit run streamlit_app.py
pause
