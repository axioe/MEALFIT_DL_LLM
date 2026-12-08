"""MealFit AI 서비스 (FastAPI + 자체 LLM(Ollama)).

구조
- controllers/  HTTP 라우트(APIRouter)와 오류 응답 — Controller
- services/     추천 프롬프트·응답 검증 — Model(비즈니스 로직)
- schemas/      요청 본문 검증 — Model(입력 규칙)
- clients/      자체 LLM(Ollama) 호출, 자세 판별 모델(ONNX) 호출
"""
import os
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI

from mealfit_ai.clients.ollama_client import generate
from mealfit_ai.controllers.body_limit import BodySizeLimitMiddleware
from mealfit_ai.controllers.embedding_controller import embedding_router
from mealfit_ai.controllers.error_handlers import register_error_handlers
from mealfit_ai.controllers.expiry_controller import expiry_router
from mealfit_ai.controllers.health_controller import health_router
from mealfit_ai.controllers.meal_plan_controller import meal_plan_router
from mealfit_ai.controllers.pose_controller import POSE_BODY_LIMITS, pose_router
from mealfit_ai.controllers.quick_recipe_controller import quick_recipe_router
from mealfit_ai.controllers.receipt_controller import RECEIPT_BODY_LIMITS, receipt_router
from mealfit_ai.controllers.vision_controller import VISION_BODY_LIMITS, vision_router
from mealfit_ai.services.label_ocr_service import LabelOcrService
from mealfit_ai.services.meal_plan_service import generate_meals
from mealfit_ai.services.receipt_ocr_service import ReceiptOcrService
from mealfit_ai.services.storage_rule_service import StorageRuleService

KST = timezone(timedelta(hours=9))


# 설정과 라우터를 등록해 앱을 생성함. 설정은 app.state.config, 모델 객체·잠금은 app.state.extensions에 둔다.
def create_app(config=None):
    # ai-service/.env (루트 .env는 읽지 않는다). 프로세스 환경 변수가 우선한다
    load_dotenv(Path(__file__).resolve().parent.parent / '.env', override=False)
    # 자동 API 문서(/docs 등)는 끈다: 전환 전과 같은 경로만 연다 (내부 서비스, Spring만 호출)
    app = FastAPI(title='MealFit AI', docs_url=None, redoc_url=None, openapi_url=None)
    settings = app.state.config = {}
    extensions = app.state.extensions = {}
    # 자체 LLM(D14): 비어 있으면 503 → Spring이 검수 레시피로 대체한다 (운영 EC2는 LLM을 돌리지 않는다)
    settings.update(MAX_CONTENT_LENGTH=1024 * 1024,  # 기본 본문 한도 (BodySizeLimitMiddleware)
                    LLM_BASE_URL=os.getenv('LLM_BASE_URL', ''),
                    LLM_MODEL=os.getenv('LLM_MODEL', 'gemma4:e2b'),
                    # 테스트는 GENERATOR·MEAL_GENERATOR·TODAY를 바꿔 끼워 LLM 없이 검증한다
                    GENERATOR=generate, MEAL_GENERATOR=generate_meals,
                    # 식단 생성 그래프: 검증 실패 시 재시도 횟수(0이면 끔)와 시간 예산(초)
                    MEAL_GRAPH_RETRIES=int(os.getenv('MEAL_GRAPH_RETRIES', '1')),
                    MEAL_GRAPH_BUDGET=float(os.getenv('LLM_TIMEOUT_SECONDS', '18')),
                    TODAY=lambda: datetime.now(KST).date())
    settings.update(VISION_MODEL_PATH=os.getenv('VISION_MODEL_PATH', ''),
                    VISION_MODEL_SHA256=os.getenv('VISION_MODEL_SHA256', ''),
                    VISION_MODEL_VERSION=os.getenv('VISION_MODEL_VERSION', 'efficientnet-b0-stage3-epoch19'),
                    VISION_TTA=os.getenv('VISION_TTA', 'false'))
    settings.update(OCR_PYTHON=os.getenv('OCR_PYTHON', sys.executable),
                    OCR_DET_MODEL_DIR=os.getenv('OCR_DET_MODEL_DIR', ''),
                    OCR_REC_MODEL_DIR=os.getenv('OCR_REC_MODEL_DIR', ''),
                    LABEL_OCR_DET_MODEL_DIR=os.getenv('LABEL_OCR_DET_MODEL_DIR', ''),
                    LABEL_OCR_REC_MODEL_DIR=os.getenv('LABEL_OCR_REC_MODEL_DIR', ''),
                    OCR_TIMEOUT_SECONDS=8,
                    OCR_AUX_ENABLED=os.getenv('OCR_AUX_ENABLED', 'false').lower() == 'true',
                    OCR_AUX_REC_MODEL_DIR=os.getenv('OCR_AUX_REC_MODEL_DIR', ''),
                    # 전체 재인식: 기본 꺼짐. 켜면 v3 제한(8초) 뒤 최대 예산(초)만큼 더 쓸 수 있음
                    OCR_AUX_FULL_ENABLED=os.getenv('OCR_AUX_FULL_ENABLED', 'false').lower() == 'true',
                    OCR_AUX_FULL_BUDGET_SECONDS=os.getenv('OCR_AUX_FULL_BUDGET_SECONDS', '4'))
    # 자세 판별 모델 폴더(manifest.json). 비어 있으면 판정 요청에 503 POSE_003
    settings.update(POSE_MODEL_DIR=os.getenv('POSE_MODEL_DIR', ''),
                    POSE_MODEL_VERSION=os.getenv('POSE_MODEL_VERSION', 'pose-20261123-41'))
    # 영수증·사진 인식 원격 위임(선택). 비우면 기존 로컬 처리, 실패해도 로컬 처리로 대체한다
    settings.update(RECOGNITION_BASE_URL=os.getenv('RECOGNITION_BASE_URL', ''),
                    RECOGNITION_TIMEOUT_SECONDS=float(os.getenv('RECOGNITION_TIMEOUT_SECONDS') or 0))  # 0이면 기본 12초
    # 레시피 임베딩(RAG 2단계): bge-m3는 팀 GPU PC에서만 실행한다. 운영 EC2는 비워 두고 RECOGNITION_BASE_URL로 위임한다
    settings.update(EMBEDDING_MODEL=os.getenv('EMBEDDING_MODEL', ''), EMBEDDING_DEVICE=os.getenv('EMBEDDING_DEVICE', ''),
                    EMBEDDING_MODEL_VERSION=os.getenv('EMBEDDING_MODEL_VERSION', 'bge-m3'))
    settings.update(EXPIRY_RULES_ENABLED=os.getenv('EXPIRY_RULES_ENABLED', 'true').lower() == 'true')
    settings.update(config or {})
    extensions['expiry_predictor'] = StorageRuleService(settings)
    extensions['vision_lock'] = threading.Lock()
    extensions['pose_lock'] = threading.Lock()
    extensions['embedding_lock'] = threading.Lock()
    if 'OCR_PREDICTOR' not in settings:
        # 영수증과 공유하는 기존 v3 워커. 사진 라벨용 v5 설정이 있으면 라벨만 별도 워커를 씀.
        extensions['shared_ocr'] = LabelOcrService(settings)
        extensions['shared_ocr'].warmup()
        label_ocr = LabelOcrService(settings, label_models=True)
        if label_ocr.det_name:
            label_ocr.warmup()
        else:
            label_ocr = extensions['shared_ocr']
        extensions['label_ocr'] = label_ocr
    if 'RECEIPT_PREDICTOR' not in settings:
        extensions['receipt_ocr'] = ReceiptOcrService(settings, worker=extensions.get('shared_ocr'))
        extensions['receipt_ocr'].warmup()
    # 경로별 본문 한도: 이미지(영수증·사진)와 자세 좌표는 기본 1MB보다 크게 받는다
    app.state.body_limits = {**RECEIPT_BODY_LIMITS, **VISION_BODY_LIMITS, **POSE_BODY_LIMITS}
    app.add_middleware(BodySizeLimitMiddleware)
    for router in (expiry_router, receipt_router, vision_router, health_router, quick_recipe_router,
                   meal_plan_router, pose_router, embedding_router):
        app.include_router(router)
    register_error_handlers(app)
    return app
