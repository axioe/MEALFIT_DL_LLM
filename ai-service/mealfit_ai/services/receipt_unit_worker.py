"""승인된 로컬 v5 인식기를 재사용하며 상품 영역만 메모리에서 읽음."""
import base64
import contextlib
import hashlib
import io
import json
import os
import sys
from pathlib import Path

MODEL_FILES = {
    'inference.json': '562404e3c590c50c93778d5f0a94df21b47b5ab8f3ea6d47c7f8a7930c3bc844',
    'inference.pdiparams': 'cac3e5f12cf04aaa77f6a5bc704e4e736ef2908476551891d84b41b4e9090462',
    'inference.yml': 'f757fa1c40e99edcf27e9cce879b93eb2a51fa46f5ef39095689b8c37dd75998',
}


# 승인한 모델의 파일 해시가 모두 맞을 때만 인식기를 불러옴
def load_model():
    directory = Path(os.environ['MEALFIT_AUX_REC_DIR'])
    for filename, expected in MODEL_FILES.items():
        with (directory/filename).open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != expected:
                raise ValueError('보조 모델 무결성 불일치')
    from paddleocr import TextRecognition
    return TextRecognition(model_name='korean_PP-OCRv5_mobile_rec', model_dir=str(directory),
                           device='cpu', cpu_threads=2, enable_mkldnn=True)


# 제한된 크롭만 읽고 검출기나 전체 영수증 분석은 실행하지 않음
def recognize(model, payload):
    import numpy as np
    from PIL import Image
    crops = payload.get('crops')
    if not isinstance(crops, list) or not 1 <= len(crops) <= 8:
        raise ValueError('보조 영역 개수 오류')
    results = []
    for crop in crops:
        with Image.open(io.BytesIO(base64.b64decode(crop['image'], validate=True))) as image:
            if image.width > 1280 or image.height > 300 or image.width*image.height > 384000:
                raise ValueError('보조 영역 크기 오류')
            pixels = np.asarray(image.convert('RGB'))[:, :, ::-1].copy()
        observed = list(model.predict(input=pixels, batch_size=1))[0]
        results.append(dict(text=str(observed.get('rec_text', ''))[:256], confidence=float(observed.get('rec_score', 0))))
    return results


# 이미지·텍스트·라이브러리 원문을 로그에 기록하지 않고 응답만 전달함
def main():
    output = sys.stdout
    try:
        with contextlib.redirect_stdout(sys.stderr):
            model = load_model()
        output.write(json.dumps(dict(status='READY'))+'\n')
        output.flush()
    except Exception:
        output.write(json.dumps(dict(status='UNAVAILABLE'))+'\n')
        output.flush()
        return
    for raw in sys.stdin:
        try:
            if len(raw) > 2*1024**2:
                raise ValueError('보조 요청 크기 오류')
            with contextlib.redirect_stdout(sys.stderr):
                results = recognize(model, json.loads(raw))
            response = dict(status='SUCCESS', results=results)
        except Exception:
            response = dict(status='ERROR')
        output.write(json.dumps(response, ensure_ascii=True)+'\n')
        output.flush()


if __name__ == '__main__':
    main()
