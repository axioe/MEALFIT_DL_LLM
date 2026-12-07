from fastapi import APIRouter, Depends, Request

from mealfit_ai.clients.recognition_client import delegate
from mealfit_ai.controllers.json_response import json_response
from mealfit_ai.controllers.upload import single_image
from mealfit_ai.errors import ServiceError
from mealfit_ai.services.ingredient_classifier import MAX_IMAGE_BYTES
from mealfit_ai.services.receipt_ocr_service import read_receipt_image

RECEIPT_PATH = '/ai/ocr/receipt'
# 이미지 한도 + multipart 여유분 (BodySizeLimitMiddleware)
RECEIPT_BODY_LIMITS = {RECEIPT_PATH: MAX_IMAGE_BYTES + 1024**2}

receipt_router = APIRouter()


# 이미지·개인정보를 저장하지 않고 확인 전 구매 품목 후보만 반환함
@receipt_router.post(RECEIPT_PATH)
def recognize_receipt(request: Request, upload=Depends(single_image)):
    if upload is None:
        raise ServiceError(400, 'RECEIPT_001', 'image에 JPEG·PNG 영수증 한 장을 입력해 주세요.', 'image')
    state = request.app.state
    # 파일 머리를 확인한 이미지만 원격 인식 서버에 위임하고, 실패하면 아래 로컬 검증·처리로 대체함
    remote = delegate(state.config, RECEIPT_PATH, upload.raw, upload.filename or 'receipt', upload.mimetype)
    if remote is not None:
        return json_response(remote)
    try:
        image = read_receipt_image(upload.raw)
    except ImportError:
        # 이미지 처리 모듈이 없는 서버(운영 ai-service)는 원격이 안 될 때 로컬 인식을 쓸 수 없음
        raise ServiceError(503, 'RECOG_001', '이미지 인식 서버를 사용할 수 없습니다.')
    predictor = state.config.get('RECEIPT_PREDICTOR') or state.extensions['receipt_ocr']
    return json_response(predictor.recognize(image))
