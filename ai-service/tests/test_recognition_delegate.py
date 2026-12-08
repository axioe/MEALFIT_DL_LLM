import io
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import Mock, patch

from PIL import Image

from mealfit_ai import create_app
from mealfit_ai.clients.recognition_client import delegate
from fastapi.testclient import TestClient


def png():
    buffer = io.BytesIO()
    Image.new('RGB', (30, 40), 'white').save(buffer, format='PNG')
    return buffer.getvalue()


class FakeRecognition:
    """원격 인식 서버 대역. 받은 요청 경로·이미지 크기를 기록한다."""
    def __init__(self, status=200, payload=None):
        outer = self
        self.calls = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers['Content-Length']))
                outer.calls.append((self.path, self.headers['Content-Type'].split(';')[0], len(body)))
                data = json.dumps(payload if payload is not None else {'items': [], 'from': 'remote'}).encode()
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = HTTPServer(('127.0.0.1', 0), Handler)
        self.url = f'http://127.0.0.1:{self.server.server_port}'
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class RecognitionDelegateTest(unittest.TestCase):
    def make_app(self, base_url=''):
        self.receipt = Mock()
        self.receipt.recognize.return_value = {'items': [], 'from': 'local'}
        self.vision = Mock()
        self.vision.predict.return_value = {'modelVersion': 'local', 'candidates': []}
        self.ocr = Mock()
        self.ocr.recognize.return_value = {'status': 'OK', 'candidates': [], 'elapsedMs': 1}
        with patch('mealfit_ai.load_dotenv'):
            return create_app({'TESTING': True, 'RECEIPT_PREDICTOR': self.receipt, 'VISION_PREDICTOR': self.vision,
                               'OCR_PREDICTOR': self.ocr, 'RECOGNITION_BASE_URL': base_url,
                               'RECOGNITION_TIMEOUT_SECONDS': 2})

    def post(self, app, path):
        return TestClient(app, raise_server_exceptions=False).post(path, files={'image': ('a.png', io.BytesIO(png()))})

    # 설정이 비어 있으면 원격을 부르지 않고 기존 로컬 처리를 쓴다
    def test_disabled_uses_local(self):
        app = self.make_app('')
        self.assertEqual(self.post(app, '/ai/ocr/receipt').json()['from'], 'local')
        self.assertEqual(self.post(app, '/ai/vision/ingredients').json()['modelVersion'], 'local')

    # 원격이 성공하면 영수증·사진 인식 모두 원격 응답을 그대로 돌려주고 로컬 모델은 부르지 않는다
    def test_remote_success(self):
        remote = FakeRecognition(payload={'items': [], 'from': 'remote'})
        self.addCleanup(remote.close)
        app = self.make_app(remote.url)
        self.assertEqual(self.post(app, '/ai/ocr/receipt').json()['from'], 'remote')
        self.assertEqual(self.post(app, '/ai/vision/ingredients').json()['from'], 'remote')
        self.assertEqual([c[:2] for c in remote.calls],
                         [('/ai/ocr/receipt', 'multipart/form-data'), ('/ai/vision/ingredients', 'multipart/form-data')])
        self.receipt.recognize.assert_not_called()
        self.vision.predict.assert_not_called()

    # 원격이 5xx이거나 연결할 수 없으면 로컬 처리로 대체한다
    def test_remote_failure_falls_back(self):
        remote = FakeRecognition(status=500)
        self.addCleanup(remote.close)
        app = self.make_app(remote.url)
        self.assertEqual(self.post(app, '/ai/ocr/receipt').json()['from'], 'local')
        self.assertEqual(self.post(app, '/ai/vision/ingredients').json()['modelVersion'], 'local')
        dead = self.make_app('http://127.0.0.1:9')
        self.assertEqual(self.post(dead, '/ai/ocr/receipt').json()['from'], 'local')

    # 잘못된 이미지는 원격에 보내기 전에 400으로 막는다
    def test_invalid_image_not_forwarded(self):
        remote = FakeRecognition()
        self.addCleanup(remote.close)
        app = self.make_app(remote.url)
        for path in ('/ai/ocr/receipt', '/ai/vision/ingredients'):
            response = TestClient(app, raise_server_exceptions=False).post(path, files={'image': ('x.jpg', io.BytesIO(b'bad'))})
            self.assertEqual(response.status_code, 400)
        self.assertEqual(remote.calls, [])

    # JSON 객체가 아닌 응답은 실패로 보고 None을 돌려준다
    def test_non_object_response_is_failure(self):
        remote = FakeRecognition(payload=[1, 2])
        self.addCleanup(remote.close)
        self.assertIsNone(delegate({'RECOGNITION_BASE_URL': remote.url}, '/x', b'1'))

    # 운영 ai-service처럼 Pillow가 없어도 원격 위임은 동작하고, 원격까지 안 되면 503으로 알린다 (12/3 운영 500 재현)
    def test_without_pillow(self):
        remote = FakeRecognition(payload={'items': [], 'from': 'remote'})
        self.addCleanup(remote.close)
        no_pillow = ImportError("No module named 'PIL'")
        with patch('mealfit_ai.controllers.receipt_controller.read_receipt_image', side_effect=no_pillow),                 patch('mealfit_ai.controllers.vision_controller.read_image', side_effect=no_pillow):
            app = self.make_app(remote.url)
            self.assertEqual(self.post(app, '/ai/ocr/receipt').json()['from'], 'remote')
            self.assertEqual(self.post(app, '/ai/vision/ingredients').json()['from'], 'remote')
            dead = self.make_app('http://127.0.0.1:9')
            self.assertEqual(self.post(dead, '/ai/ocr/receipt').status_code, 503)
            self.assertEqual(self.post(dead, '/ai/vision/ingredients').status_code, 503)


if __name__ == '__main__':
    unittest.main()
