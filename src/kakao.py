"""카카오톡 '나에게 보내기'로 TOP 10을 보낸다."""
import json
import os
import time
from datetime import date

import requests

TOKEN_URL = "https://kauth.kakao.com/oauth/token"
MEMO_URL = "https://kapi.kakao.com/v2/api/talk/memo/default/send"
TEXT_LIMIT = 200  # 텍스트 템플릿 최대 글자 수
RETRY_WAITS = [10, 20, 40]  # 카카오 서버에 연결하지 못했을 때 다시 시도하기 전 대기(초)


def _post(url: str, **kwargs) -> requests.Response:
    """연결 실패(GitHub 서버 → 카카오 접속 불가)면 잠시 기다렸다 다시 시도한다.
    응답 대기 중 시간 초과는 이미 전송됐을 수 있어(중복 전송 방지) 다시 시도하지 않는다."""
    for wait in RETRY_WAITS:
        try:
            return requests.post(url, timeout=20, **kwargs)
        except requests.ConnectionError as e:
            print(f"[kakao] 연결 실패({type(e).__name__}), {wait}초 후 다시 시도", flush=True)
            time.sleep(wait)
    return requests.post(url, timeout=20, **kwargs)


def refresh_access_token() -> str:
    """refresh token으로 access token을 새로 받는다.
    refresh token이 갱신되어 돌아오면 NEW_REFRESH_TOKEN_FILE에 저장해 워크플로가 Secret을 업데이트하게 한다."""
    payload = {
        "grant_type": "refresh_token",
        "client_id": os.environ["KAKAO_REST_API_KEY"],
        "refresh_token": os.environ["KAKAO_REFRESH_TOKEN"],
    }
    if os.environ.get("KAKAO_CLIENT_SECRET"):
        payload["client_secret"] = os.environ["KAKAO_CLIENT_SECRET"]
    resp = _post(TOKEN_URL, data=payload)
    if resp.status_code != 200:
        raise RuntimeError(f"카카오 토큰 갱신 실패 {resp.status_code}: {resp.text}")
    tok = resp.json()

    new_refresh = tok.get("refresh_token")
    out = os.environ.get("NEW_REFRESH_TOKEN_FILE")
    if new_refresh and out:
        with open(out, "w", encoding="utf-8") as f:
            f.write(new_refresh)
        print("[kakao] refresh token이 갱신되었습니다 (Secret 업데이트 예정)")
    return tok["access_token"]


def _send(access_token: str, template: dict) -> None:
    resp = _post(
        MEMO_URL,
        headers={"Authorization": f"Bearer {access_token}"},
        data={"template_object": json.dumps(template, ensure_ascii=False)},
    )
    if resp.status_code != 200 or resp.json().get("result_code") != 0:
        raise RuntimeError(f"카카오 메시지 전송 실패 {resp.status_code}: {resp.text}")


def _text_template(text: str, url: str) -> dict:
    if len(text) > TEXT_LIMIT:
        text = text[: TEXT_LIMIT - 1] + "…"
    return {
        "object_type": "text",
        "text": text,
        "link": {"web_url": url, "mobile_web_url": url},
        "button_title": "대시보드 열기",
    }


def build_message(data: dict, d: date) -> str:
    """제목 한 줄만 보낸다. 내용은 '대시보드 열기' 버튼으로 확인."""
    return f"{d.month}/{d.day} 세계 주요 뉴스 Top 10"


def notify(data: dict, d: date, dashboard_url: str) -> None:
    token = refresh_access_token()
    _send(token, _text_template(build_message(data, d), dashboard_url))
    print("[kakao] 전송 완료")
