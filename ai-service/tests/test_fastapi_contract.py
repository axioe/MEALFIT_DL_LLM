"""FastAPI 전환 후에도 Spring과의 HTTP 계약(상태 코드·오류 형식·숫자 표기)이 그대로인지 확인한다."""
import json
import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import Mock

from fastapi.testclient import TestClient

from mealfit_ai import create_app
from mealfit_ai.controllers.json_response import json_response
from mealfit_ai.schemas.pose import MAX_BYTES
from mealfit_ai.services.ingredient_classifier import MAX_IMAGE_BYTES

ERROR_KEYS = {'status', 'code', 'message', 'errors', 'timestamp'}


def chunks(data, size=64 * 1024):
    for start in range(0, len(data), size):
        yield data[start:start + size]


class FastApiContractTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app({'TESTING': True, 'OCR_PREDICTOR': Mock(), 'RECEIPT_PREDICTOR': Mock()})
        self.client = TestClient(self.app, raise_server_exceptions=False)

    def test_decimal_is_serialized_as_text_like_before(self):
        response = json_response({'quantity': Decimal('300.125'), 'day': date(2026, 12, 7), 'name': '두부'})
        self.assertEqual(json.loads(response.body), {'quantity': '300.125', 'day': 'Mon, 07 Dec 2026 00:00:00 GMT',
                                                     'name': '두부'})
        self.assertEqual(response.headers['content-type'], 'application/json')

    def test_framework_errors_use_spring_error_format(self):
        for method, path, status in [('get', '/missing', 404), ('get', '/ai/quick-recipes', 405),
                                     ('post', '/health', 405)]:
            with self.subTest(path=path):
                response = getattr(self.client, method)(path)
                self.assertEqual(response.status_code, status)
                self.assertEqual(set(response.json()), ERROR_KEYS)
                self.assertEqual(response.json()['code'], 'AI_001')

    def test_auto_docs_are_not_exposed(self):
        for path in ('/docs', '/redoc', '/openapi.json'):
            self.assertEqual(self.client.get(path).status_code, 404, path)

    def test_body_without_content_length_is_limited_while_reading(self):
        body = b'{"note":"' + b'x' * (1024 * 1024) + b'"}'
        response = self.client.post('/ai/quick-recipes', content=chunks(body),
                                    headers={'Content-Type': 'application/json'})
        self.assertEqual(response.status_code, 413)
        self.assertEqual(set(response.json()), ERROR_KEYS)

    def test_route_limits_override_default(self):
        self.assertEqual(self.app.state.body_limits['/ai/pose/analyze'], MAX_BYTES)
        self.assertEqual(self.app.state.body_limits['/ai/ocr/receipt'], MAX_IMAGE_BYTES + 1024 ** 2)
        self.assertEqual(self.app.state.body_limits['/ai/vision/ingredients'], MAX_IMAGE_BYTES + 1024 ** 2)
        # 기본 한도(1MB)를 넘지만 자세 한도 안의 본문은 413이 아니라 입력 검증(400)까지 간다
        body = json.dumps({'note': 'x' * (1024 * 1024 + 10)})
        response = self.client.post('/ai/pose/analyze', content=body, headers={'Content-Type': 'application/json'})
        self.assertEqual((response.status_code, response.json()['code']), (400, 'POSE_001'))

    def test_oversized_image_upload_is_413(self):
        big = b'x' * (MAX_IMAGE_BYTES + 1024 ** 2 + 1)
        response = self.client.post('/ai/ocr/receipt', files={'image': ('x.jpg', big)})
        self.assertEqual((response.status_code, response.json()['code']), (413, 'AI_001'))
        # Content-Length 없이 나눠 보내도 읽는 중에 413으로 끊는다
        body = (b'--x\r\nContent-Disposition: form-data; name="image"; filename="x.jpg"\r\n'
                b'Content-Type: image/jpeg\r\n\r\n' + big + b'\r\n--x--\r\n')
        response = self.client.post('/ai/vision/ingredients', content=chunks(body),
                                    headers={'Content-Type': 'multipart/form-data; boundary=x'})
        self.assertEqual((response.status_code, response.json()['code']), (413, 'AI_001'))

    def test_broken_multipart_is_input_error(self):
        response = self.client.post('/ai/ocr/receipt', content=b'--x\r\nbroken',
                                    headers={'Content-Type': 'multipart/form-data; boundary=x'})
        self.assertEqual((response.status_code, response.json()['code']), (400, 'RECEIPT_001'))
        response = self.client.post('/ai/vision/ingredients', data={'image': 'text-not-file'})
        self.assertEqual((response.status_code, response.json()['code']), (400, 'VISION_001'))

    def test_settings_changed_at_runtime_are_used(self):
        self.app.state.config['MAX_CONTENT_LENGTH'] = 10
        response = self.client.post('/ai/embeddings', json={'texts': ['두부']})
        self.assertEqual(response.status_code, 413)


if __name__ == '__main__':
    unittest.main()
