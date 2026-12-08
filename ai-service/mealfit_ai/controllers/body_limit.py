from mealfit_ai.controllers.error_handlers import REQUEST_ERROR, error_body
from mealfit_ai.errors import ServiceError


def too_large():
    return ServiceError(413, 'AI_001', REQUEST_ERROR)


class BodySizeLimitMiddleware:
    """요청 본문 크기 제한 (Flask MAX_CONTENT_LENGTH 대체).

    기본 한도는 config['MAX_CONTENT_LENGTH'](1MB)이고, app.state.body_limits에 등록한 경로(이미지·자세 좌표)는
    그 값을 쓴다. Content-Length가 한도를 넘으면 본문을 읽기 전에 413, 길이를 모르면 읽는 중에 넘는 순간 413."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            await self.app(scope, receive, send)
            return
        state = scope['app'].state
        limit = state.body_limits.get(scope['path'], state.config.get('MAX_CONTENT_LENGTH'))
        if limit is None:
            await self.app(scope, receive, send)
            return
        length = dict(scope['headers']).get(b'content-length')
        if length is not None and length.isdigit() and int(length) > limit:
            await self._reject(scope, receive, send)
            return
        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message['type'] == 'http.request':
                received += len(message.get('body', b''))
                if received > limit:
                    raise too_large()
            return message

        await self.app(scope, limited_receive, send)

    @staticmethod
    async def _reject(scope, receive, send):
        await error_body(413, 'AI_001', REQUEST_ERROR)(scope, receive, send)
