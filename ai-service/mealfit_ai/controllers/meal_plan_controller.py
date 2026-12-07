from fastapi import APIRouter, Depends, Request

from mealfit_ai.controllers.json_response import json_response
from mealfit_ai.controllers.request_body import json_body, read_json_body
from mealfit_ai.services import meal_plan_graph, meal_plan_service

meal_plan_router = APIRouter()


# LLM 호출이 오래 걸리므로 async가 아닌 일반 함수로 두어 스레드에서 처리한다 (다른 요청을 막지 않음)
@meal_plan_router.post('/ai/meal-plans')
def recommend_meals(request: Request, body: bytes = Depends(json_body)):
    """하루 식단 추천: 요청한 끼니마다 식단 초안을 만든다 (Spring이 최종 검증)."""
    config = request.app.state.config
    validated = meal_plan_service.validate_request(read_json_body(body), config['TODAY']())
    meals = meal_plan_graph.run(validated, config['MEAL_GENERATOR'], meal_plan_service.validate_response,
                                config['LLM_BASE_URL'], config['LLM_MODEL'],
                                max_retries=config['MEAL_GRAPH_RETRIES'], budget=config['MEAL_GRAPH_BUDGET'])
    return json_response(meals)
