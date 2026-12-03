from flask import Blueprint, current_app, jsonify, request

from mealfit_ai.clients.recognition_client import delegate
from mealfit_ai.errors import ServiceError
from mealfit_ai.services.ingredient_classifier import MAX_IMAGE_BYTES

from mealfit_ai.services.receipt_ocr_service import read_receipt_image

receipt_bp = Blueprint('receipt', __name__)


# 이미지·개인정보를 저장하지 않고 확인 전 구매 품목 후보만 반환함
@receipt_bp.post('/ai/ocr/receipt')
def recognize_receipt():
    request.max_content_length = MAX_IMAGE_BYTES + 1024**2
    if set(request.files) != {'image'} or len(request.files.getlist('image')) != 1 or request.form:
        raise ServiceError(400, 'RECEIPT_001', 'image에 JPEG·PNG 영수증 한 장을 입력해 주세요.', 'image')
    upload = request.files['image']
    raw = upload.read(MAX_IMAGE_BYTES + 1)
    # 파일 머리를 확인한 이미지만 원격 인식 서버에 위임하고, 실패하면 아래 로컬 검증·처리로 대체함
    remote = delegate(current_app.config, '/ai/ocr/receipt', raw, upload.filename or 'receipt', upload.mimetype)
    if remote is not None:
        return jsonify(remote)
    try:
        image = read_receipt_image(raw)
    except ImportError:
        # 이미지 처리 모듈이 없는 서버(운영 ai-service)는 원격이 안 될 때 로컬 인식을 쓸 수 없음
        raise ServiceError(503, 'RECOG_001', '이미지 인식 서버를 사용할 수 없습니다.')
    predictor = current_app.config.get('RECEIPT_PREDICTOR') or current_app.extensions['receipt_ocr']
    return jsonify(predictor.recognize(image))
