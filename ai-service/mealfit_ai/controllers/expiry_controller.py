from fastapi import APIRouter, Depends, Request

from mealfit_ai.controllers.json_response import json_response
from mealfit_ai.controllers.request_body import optional_json, raw_body

expiry_router = APIRouter()


# 재고나 이력을 변경하지 않고 보관 권장 기간만 반환함.
@expiry_router.post('/ai/expiry/predict')
def predict_expiry(request: Request, raw: bytes = Depends(raw_body)):
    state = request.app.state
    predictor = state.config.get('EXPIRY_PREDICTOR') or state.extensions['expiry_predictor']
    body = optional_json(request, raw)
    if isinstance(body, dict) and body.get('purpose') == 'STOCK_IN':
        return json_response(predictor.preview_stock_in(body))
    return json_response(predictor.predict(body))


# 표준59종의 근거 확보와 조건별 지원 여부를 반환함.
@expiry_router.get('/ai/expiry/coverage')
def expiry_coverage(request: Request):
    state = request.app.state
    predictor = state.config.get('EXPIRY_PREDICTOR') or state.extensions['expiry_predictor']
    return json_response(predictor.coverage())
