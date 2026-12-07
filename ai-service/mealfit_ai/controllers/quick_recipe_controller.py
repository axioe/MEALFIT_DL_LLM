from fastapi import APIRouter, Depends, Request

from mealfit_ai.controllers.json_response import json_response
from mealfit_ai.controllers.request_body import json_body, read_json_body
from mealfit_ai.schemas.validation import validate_request
from mealfit_ai.services.quick_recipe_service import validate_response

quick_recipe_router = APIRouter()


# LLM 호출이 오래 걸리므로 async가 아닌 일반 함수로 두어 스레드에서 처리한다 (다른 요청을 막지 않음)
@quick_recipe_router.post('/ai/quick-recipes')
def recommend(request: Request, body: bytes = Depends(json_body)):
    """15분 요리 추천: 선택 재료로 레시피 초안을 만든다 (Spring이 최종 검증)."""
    config = request.app.state.config
    validated = validate_request(read_json_body(body), config['TODAY']())
    raw = config['GENERATOR'](validated, config['LLM_BASE_URL'], config['LLM_MODEL'])
    return json_response(validate_response(raw, validated))
