from datetime import datetime, timedelta, timezone

from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException

from mealfit_ai.controllers.json_response import json_response
from mealfit_ai.errors import ServiceError

KST = timezone(timedelta(hours=9))
REQUEST_ERROR = '요청 경로·메서드·본문 크기를 확인해 주세요.'


def error_body(status, code, message, field=None):
    """Spring ErrorResponse와 같은 모양으로 오류를 돌려준다."""
    return json_response({'status': status, 'code': code, 'message': message,
                          'errors': [] if field is None else [{'field': field, 'message': message}],
                          'timestamp': datetime.now(KST).isoformat()}, status)


def register_error_handlers(app):
    @app.exception_handler(ServiceError)
    async def service_error(_request, error):
        return error_body(error.status, error.code, error.message, error.field)

    @app.exception_handler(HTTPException)
    async def http_error(_request, error):
        # 404·405 등 프레임워크 기본 오류도 같은 형식으로 바꾼다
        return error_body(error.status_code, 'AI_001', REQUEST_ERROR)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request, _error):
        return error_body(400, 'AI_001', REQUEST_ERROR)

    @app.exception_handler(Exception)
    async def unexpected_error(_request, _error):
        return error_body(500, 'AI_006', 'AI 서비스 처리 중 오류가 발생했습니다.')
