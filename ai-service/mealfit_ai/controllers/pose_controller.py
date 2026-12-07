import logging
import time

from fastapi import APIRouter, Depends, Request

from mealfit_ai.clients.pose_model_client import PoseModelClient, UNAVAILABLE
from mealfit_ai.clients.recognition_client import delegate_pose
from mealfit_ai.controllers.json_response import json_response
from mealfit_ai.controllers.request_body import json_body, read_json_body
from mealfit_ai.errors import ServiceError
from mealfit_ai.schemas.pose import MAX_BYTES, validate_pose_request

ANALYZE_PATH = '/ai/pose/analyze'
# 좌표 프레임이 많아 기본 1MB 대신 이 한도를 쓴다 (BodySizeLimitMiddleware)
POSE_BODY_LIMITS = {ANALYZE_PATH: MAX_BYTES}

pose_router = APIRouter()
logger = logging.getLogger('mealfit_ai')


def pose_client(state):
    client = state.config.get('POSE_CLIENT')
    if client is None:
        # 모델은 판정 요청이 있을 때만 앱 단위로 준비한다
        with state.extensions['pose_lock']:
            client = state.extensions.get('pose_client')
            if client is None:
                client = PoseModelClient(state.config.get('POSE_MODEL_DIR', ''))
                state.extensions['pose_client'] = client
    return client


@pose_router.get('/ai/pose/exercises')
# 지원 운동 목록(모델 manifest 기준). Spring 이 판정 요청 전에 지원 여부를 확인하고, 화면의 운동 선택 목록에도 쓴다.
def pose_exercises(request: Request):
    state = request.app.state
    remote = delegate_pose(state.config, '/ai/pose/exercises')
    if remote is not None:
        result, status = remote
        return json_response(result, status)
    items = pose_client(state).exercises()
    return json_response({'modelVersion': state.config['POSE_MODEL_VERSION'],
                          'exercises': [{'name': name, 'conditions': conditions} for name, conditions in items]})


@pose_router.post(ANALYZE_PATH)
# 관절 좌표만 받아 판정한다. 영상·이미지·회원 정보는 받지 않고 좌표도 저장하지 않는다.
# ONNX 추론이 CPU를 오래 쓰므로 async가 아닌 일반 함수로 두어 스레드에서 처리한다.
def analyze_pose(request: Request, body: bytes = Depends(json_body)):
    state = request.app.state
    exercise, fps, frames = validate_pose_request(read_json_body(body, parse_float=float))
    remote = delegate_pose(state.config, ANALYZE_PATH, {'exercise': exercise, 'fps': fps, 'frames': frames})
    if remote is not None:
        result, status = remote
        return json_response(result, status)
    try:
        from mealfit_ai.services.pose_service import analyze
    except ImportError:  # numpy 가 없는 기본 이미지
        raise ServiceError(503, *UNAVAILABLE) from None
    started = time.perf_counter()
    result = analyze(pose_client(state), exercise, fps, frames, state.config['POSE_MODEL_VERSION'])
    logger.info('pose analyze exercise=%s status=%s reps=%d ms=%d model=%s', exercise, result['status'],
                result['repCount'], round((time.perf_counter() - started) * 1000), result['modelVersion'])
    return json_response(result)
