import json
from decimal import Decimal

from fastapi import Request

from mealfit_ai.errors import ServiceError


def is_json(content_type):
    mimetype = (content_type or '').split(';', 1)[0].strip().lower()
    return mimetype == 'application/json' or (mimetype.startswith('application/') and mimetype.endswith('+json'))


async def json_body(request: Request) -> bytes:
    """JSON 요청 본문을 그대로 읽는다 (Depends로 사용). 모델 호출은 동기 함수에서 하므로 본문만 여기서 읽는다."""
    if not is_json(request.headers.get('content-type')):
        raise ServiceError(415, 'AI_001', 'Content-Type을 application/json으로 설정해 주세요.')
    return await request.body()


async def raw_body(request: Request) -> bytes:
    return await request.body()


def read_json_body(body, parse_float=Decimal):
    """요청 본문을 JSON으로 읽는다. 수량 정밀도를 지키려고 소수는 기본으로 Decimal로 받는다.
    자세 판별처럼 좌표 숫자가 많은 요청은 parse_float=float 로 읽는다."""
    try:
        return json.loads(body, parse_float=parse_float, parse_constant=lambda _: None)
    except (ValueError, UnicodeError):
        raise ServiceError(400, 'AI_001', '올바른 JSON 요청을 입력해 주세요.') from None


def optional_json(request: Request, body):
    """JSON이 아니거나 읽을 수 없으면 None (Flask get_json(silent=True)와 같은 동작)."""
    if not is_json(request.headers.get('content-type')):
        return None
    try:
        return json.loads(body)
    except (ValueError, UnicodeError):
        return None
