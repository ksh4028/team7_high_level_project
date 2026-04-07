from __future__ import annotations

"""
OpenAI API 키/프로젝트 권한 간단 점검 스크립트.

목표:
- 키가 아예 틀렸는지(401)
- 프로젝트/모델 권한이 막혔는지(403)
- 요청 파라미터가 모델과 안 맞는지(400)
를 빠르게 구분

사용:
  (프로젝트 루트에서)
  python scripts/test_openai_key.py
"""

import json
import os
import sys
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv


def _mask(s: str, keep: int = 6) -> str:
    if not s:
        return ""
    if len(s) <= keep * 2:
        return "*" * len(s)
    return s[:keep] + "..." + s[-keep:]


def _print_result(title: str, ok: bool, detail: str = "") -> None:
    status = "OK" if ok else "FAIL"
    print(f"[{status}] {title}")
    if detail:
        print(detail)


def _pretty(obj: Any) -> str:
    try:
        return json.dumps(obj, ensure_ascii=False, indent=2)
    except Exception:
        return str(obj)


def main() -> int:
    # 어디서 실행하든 프로젝트 루트의 .env를 로드
    project_root = Path(__file__).resolve().parents[1]
    load_dotenv(project_root / ".env")

    print("=== OpenAI Key Quick Test ===")
    print(f"- cwd: {Path.cwd()}")
    print(f"- project_root: {project_root}")

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        _print_result("OPENAI_API_KEY 존재 여부", False, "환경변수 또는 .env에 OPENAI_API_KEY가 없습니다.")
        return 2

    chat_model = (os.getenv("OPENAI_CHAT_MODEL") or "gpt-5-mini").strip()
    base_url = (os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")

    print(f"- base_url: {base_url}")
    print(f"- chat_model: {chat_model}")
    print(f"- api_key: {_mask(api_key)} (마스킹됨)")
    print()

    headers = {"Authorization": f"Bearer {api_key}"}

    # 1) Models 목록 호출 (가장 단순한 인증/권한 체크)
    try:
        with httpx.Client(timeout=20.0) as client:
            r = client.get(f"{base_url}/models", headers=headers)
        if r.status_code == 200:
            data = r.json()
            ids = [m.get("id") for m in (data.get("data") or []) if isinstance(m, dict)]
            _print_result("GET /models (인증/권한)", True, f"모델 {len(ids)}개 조회 성공. 예: {ids[:8]}")
        else:
            _print_result(
                "GET /models (인증/권한)",
                False,
                f"HTTP {r.status_code}\n{_pretty(r.json() if r.headers.get('content-type','').startswith('application/json') else r.text)}",
            )
            # 키가 틀린 경우는 여기서 종료해도 충분
            if r.status_code == 401:
                print("\n힌트: 401이면 키가 잘못됐거나 만료/폐기된 경우가 많습니다.")
                return 3
    except Exception as e:
        _print_result("GET /models (네트워크/환경)", False, str(e))
        return 4

    print()

    # 2) Chat Completions로 최소 호출 (gpt-5 계열: temperature=1만 지원하는 경우가 있어 1로 고정)
    payload = {
        "model": chat_model,
        "messages": [{"role": "user", "content": "ping"}],
        "temperature": 1,
    }
    try:
        with httpx.Client(timeout=30.0) as client:
            r = client.post(f"{base_url}/chat/completions", headers={**headers, "Content-Type": "application/json"}, json=payload)
        if r.status_code == 200:
            data = r.json()
            text = (
                (((data.get("choices") or [{}])[0]).get("message") or {}).get("content")
                if isinstance(data, dict)
                else None
            )
            _print_result("POST /chat/completions (모델 호출)", True, f"응답 일부: {repr((text or '')[:80])}")
            return 0

        body = r.json() if r.headers.get("content-type", "").startswith("application/json") else r.text
        _print_result("POST /chat/completions (모델 호출)", False, f"HTTP {r.status_code}\n{_pretty(body)}")

        if r.status_code == 403:
            print("\n힌트: 403이면 '키는 맞지만 프로젝트/모델 접근 권한' 문제일 가능성이 큽니다.")
        elif r.status_code == 400:
            print("\n힌트: 400이면 '요청 파라미터가 모델과 호환되지 않음'일 수 있습니다.")
        elif r.status_code == 401:
            print("\n힌트: 401이면 키가 잘못됐거나 만료/폐기된 경우가 많습니다.")
        return 5
    except Exception as e:
        _print_result("POST /chat/completions (네트워크/환경)", False, str(e))
        return 6


if __name__ == "__main__":
    raise SystemExit(main())

