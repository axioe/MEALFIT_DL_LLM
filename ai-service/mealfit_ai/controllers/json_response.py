import dataclasses
import json
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from email.utils import format_datetime

from fastapi.responses import Response


def _default(value):
    # Flask 전환 전과 같은 직렬화: 수량 Decimal은 문자열로 보내 정밀도를 지킨다 (Spring 계약)
    if isinstance(value, Decimal) or isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime):
        moment = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return format_datetime(moment.astimezone(timezone.utc), usegmt=True)
    if isinstance(value, date):
        return format_datetime(datetime(value.year, value.month, value.day, tzinfo=timezone.utc), usegmt=True)
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return dataclasses.asdict(value)
    raise TypeError(f'Object of type {type(value).__name__} is not JSON serializable')


def json_response(content, status=200):
    """dict·list를 JSON 응답으로 만든다. FastAPI 기본 변환(jsonable_encoder)은 Decimal을 숫자로 바꾸므로 쓰지 않는다."""
    body = json.dumps(content, ensure_ascii=False, separators=(',', ':'), default=_default) + '\n'
    return Response(body.encode('utf-8'), status_code=status, media_type='application/json')
