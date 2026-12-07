import logging
import time

from fastapi import APIRouter, Depends, Request

from mealfit_ai.clients.recognition_client import delegate
from mealfit_ai.controllers.json_response import json_response
from mealfit_ai.controllers.upload import single_image
from mealfit_ai.errors import ServiceError
from mealfit_ai.services.ingredient_classifier import IngredientClassifier, MAX_IMAGE_BYTES, read_image
from mealfit_ai.services.label_ocr_service import LabelOcrService

VISION_PATH = '/ai/vision/ingredients'
# 이미지 한도 + multipart 여유분 (BodySizeLimitMiddleware)
VISION_BODY_LIMITS = {VISION_PATH: MAX_IMAGE_BYTES + 1024**2}

vision_router = APIRouter()
logger = logging.getLogger('mealfit_ai')


@vision_router.post(VISION_PATH)
# 이미지 후보만 반환하며 회원·재고 등록 요청은 처리하지 않음.
def recognize_ingredients(request: Request, upload=Depends(single_image)):
    if upload is None:
        raise ServiceError(400, 'VISION_001', 'image 파일 한 장을 입력해 주세요.', 'image')
    state = request.app.state
    # 파일 머리를 확인한 이미지만 원격 인식 서버에 위임하고, 실패하면 아래 로컬 검증·처리로 대체함
    remote = delegate(state.config, VISION_PATH, upload.raw, upload.filename or 'image', upload.mimetype)
    if remote is not None:
        return json_response(remote)
    try:
        image = read_image(upload.raw)
    except ImportError:
        # 이미지 처리 모듈이 없는 서버(운영 ai-service)는 원격이 안 될 때 로컬 인식을 쓸 수 없음
        raise ServiceError(503, 'RECOG_001', '이미지 인식 서버를 사용할 수 없습니다.')
    predictor = state.config.get('VISION_PREDICTOR')
    if predictor is None:
        # 모델은 이미지 요청이 있을 때만 앱 단위로 생성함.
        with state.extensions['vision_lock']:
            predictor = state.extensions.get('vision_classifier')
            if predictor is None:
                predictor = IngredientClassifier(state.config)
                state.extensions['vision_classifier'] = predictor
    started = time.perf_counter()
    result = dict(predictor.predict(image))
    dl_ms = round((time.perf_counter() - started) * 1000)
    ocr = state.config.get('OCR_PREDICTOR')
    if ocr is None:
        with state.extensions['vision_lock']:
            ocr = state.extensions.get('label_ocr')
            if ocr is None:
                ocr = LabelOcrService(state.config, label_models=True)
                state.extensions['label_ocr'] = ocr
    try:
        result['ocr'] = ocr.recognize(image)
    except Exception:
        result['ocr'] = {'status': 'ERROR', 'candidates': [], 'elapsedMs': 0}
    # 이미지·텍스트 대신 처리 시간만 기록함.
    logger.info('vision timings dlMs=%d ocrMs=%d', dl_ms, result['ocr'].get('elapsedMs', 0))
    return json_response(result)
