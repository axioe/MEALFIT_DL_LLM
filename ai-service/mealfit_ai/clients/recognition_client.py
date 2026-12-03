"""원격 인식 서버 위임 (영수증 OCR · 식재료 사진 인식 · 운동 자세 판정).

RECOGNITION_BASE_URL(예: http://172.17.0.1:18000)이 있으면 같은 이미지를 원격 인식 서버에 보내고 응답을 그대로 쓴다.
비어 있거나 호출이 실패하면 None을 돌려주고, 호출한 쪽이 기존 로컬 처리로 대체한다.
이미지·응답 원문·서버 주소는 기록하지 않는다. 레시피 생성(LLM_BASE_URL)과는 별개 경로다.
"""
import json
import logging
import time
import urllib.error
import urllib.request
import uuid

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT_SECONDS = 12
MAX_IMAGE_BYTES = 10 * 1024 ** 2
# 운영 ai-service에는 Pillow가 없으므로 위임 전 확인은 크기·파일 머리(JPEG·PNG)만 본다. 정밀 검증은 원격 서버가 한다
MAGIC = (bytes([0xFF, 0xD8, 0xFF]), bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]))


def looks_like_image(image):
    return bool(image) and len(image) <= MAX_IMAGE_BYTES and image.startswith(MAGIC)


def build_multipart(image, filename, content_type):
    boundary = uuid.uuid4().hex
    head = (f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{filename}"\r\n'
            f'Content-Type: {content_type}\r\n\r\n').encode('utf-8')
    return head + image + f'\r\n--{boundary}--\r\n'.encode('utf-8'), boundary


def delegate(config, path, image, filename='image', content_type='application/octet-stream'):
    """원격 인식 결과(dict)를 돌려준다. 설정이 없거나 실패하면 None."""
    base_url = (config.get('RECOGNITION_BASE_URL') or '').strip().rstrip('/')
    if not base_url or not looks_like_image(image):
        return None
    body, boundary = build_multipart(image, filename, content_type)
    result = _fetch(config, base_url, path, body, {'Content-Type': f'multipart/form-data; boundary={boundary}'})
    return result[0] if result is not None else None


def delegate_json(config, path, payload):
    """검증을 마친 JSON 요청(임베딩 등)을 원격 서버(팀 GPU PC)에 보낸다. 설정이 없거나 실패하면 None."""
    return delegate_pose(config, path, payload)


def delegate_pose(config, path, payload=None):
    """Forward the pose catalog or validated joint coordinates to the inference PC."""
    base_url = (config.get('RECOGNITION_BASE_URL') or '').strip().rstrip('/')
    if not base_url:
        return None
    if payload is None:
        return _fetch(config, base_url, path, preserve_client_errors=True)
    body = json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return _fetch(config, base_url, path, body, {'Content-Type': 'application/json'}, preserve_client_errors=True)


def _fetch(config, base_url, path, body=None, headers=None, preserve_client_errors=False):
    timeout = config.get('RECOGNITION_TIMEOUT_SECONDS') or DEFAULT_TIMEOUT_SECONDS
    started = time.monotonic()
    try:
        request = urllib.request.Request(base_url + path, body, headers or {})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            result = json.loads(response.read().decode('utf-8'))
        if not isinstance(result, dict):
            raise ValueError('response is not an object')
        return result, 200
    except urllib.error.HTTPError as error:
        with error:
            if preserve_client_errors and 400 <= error.code < 500:
                try:
                    result = json.loads(error.read().decode('utf-8'))
                    if isinstance(result, dict):
                        return result, error.code
                except (ValueError, OSError):
                    pass
        _log_failure(path, error, started)
    except Exception as error:
        _log_failure(path, error, started)
    return None


def _log_failure(path, error, started):
    logger.warning('원격 인식 실패, 로컬 처리로 대체: path=%s exception=%s status=%s elapsed_ms=%d', path,
                   type(error).__name__, getattr(error, 'code', None), int((time.monotonic() - started) * 1000))
