"""하루 식단 생성 흐름을 LangGraph 상태 그래프로 표현한다.

    generate → validate ─ 통과 ──────────────→ 종료(검증된 식단)
                  └ 실패, 재시도 가능 → feedback → generate
                  └ 실패, 재시도 불가 ────────→ 종료(AI_004 → Spring이 검수 레시피로 대체)

- 검증은 기존 meal_plan_service.validate_response 를 그대로 쓴다 (알레르기·제외 재료·중복·형식).
  최종 검증은 여전히 Spring(IngredientRestriction)이 한다.
- 재시도는 '응답 형식 검증 실패'에서만 한다. LLM 호출 오류(502·503·504)는 바로 올려 보낸다.
- Spring 읽기 제한(기본 20초) 안에 끝내려고, 첫 시도에 쓴 시간의 두 배가 예산(LLM_TIMEOUT_SECONDS)을
  넘으면 재시도하지 않는다. 재시도하는 호출의 제한은 예산 + 1.5초에서 쓴 시간을 뺀 값이다.
"""
import time
from typing import Any, Callable, Optional, TypedDict

from langgraph.graph import END, StateGraph

from mealfit_ai.errors import ServiceError

FEEDBACK = ('직전 응답이 검사에 실패했다. mealTypes의 끼니를 정확히 한 번씩, 지정한 형식의 JSON 배열로만 답한다. '
            'allergies·excludedIngredients와 그 재료를 포함한 식품, keptMeals와 같은 메뉴명, '
            '요청 servings·cookTimeMin을 벗어나는 값을 쓰지 않는다.')


# 재시도 호출은 예산(18초)보다 조금 더 기다린다. 합계 19.5초로 Spring 읽기 제한(20초)보다는 짧다
RETRY_GRACE_SECONDS = 1.5


class MealState(TypedDict):
    request: dict
    attempt: int
    max_retries: int
    budget: float
    spent: float
    feedback: Optional[str]
    raw: Optional[str]
    meals: Optional[list]
    error: Optional[ServiceError]


def build_graph(generator: Callable[..., str], validator: Callable[[str, dict], list],
                base_url: str, model: str, clock: Callable[[], float] = time.monotonic):
    def generate(state: MealState) -> dict:
        body = dict(state['request'])
        if state['feedback']:
            body['retryFeedback'] = state['feedback']
        started = clock()
        # 호출 오류는 그대로 올라간다. 재시도는 남은 시간만큼만 기다린다 (첫 호출은 기본 제한 = 예산)
        limit = {'timeout': state['budget'] + RETRY_GRACE_SECONDS - state['spent']} if state['attempt'] else {}
        raw = generator(body, base_url, model, **limit)
        return {'raw': raw, 'attempt': state['attempt'] + 1, 'spent': state['spent'] + clock() - started}

    def validate(state: MealState) -> dict:
        try:
            return {'meals': validator(state['raw'], state['request']), 'error': None}
        except ServiceError as error:
            return {'meals': None, 'error': error}

    def route(state: MealState) -> str:
        if state['error'] is None:
            return 'done'
        per_attempt = state['spent'] / state['attempt']
        if state['attempt'] <= state['max_retries'] and state['spent'] + per_attempt <= state['budget']:
            return 'feedback'
        return 'done'

    def feedback(state: MealState) -> dict:
        return {'feedback': FEEDBACK}

    graph = StateGraph(MealState)
    graph.add_node('generate', generate)
    graph.add_node('validate', validate)
    graph.add_node('feedback', feedback)
    graph.set_entry_point('generate')
    graph.add_edge('generate', 'validate')
    graph.add_conditional_edges('validate', route, {'feedback': 'feedback', 'done': END})
    graph.add_edge('feedback', 'generate')
    return graph.compile()


def run(request: dict, generator, validator, base_url: str, model: str, *, max_retries: int = 1,
        budget: float = 18.0, clock: Callable[[], float] = time.monotonic) -> list:
    """검증을 통과한 식단을 돌려주고, 끝내 실패하면 마지막 ServiceError 를 올린다."""
    state: dict[str, Any] = build_graph(generator, validator, base_url, model, clock).invoke(
        {'request': request, 'attempt': 0, 'max_retries': max_retries, 'budget': budget, 'spent': 0.0,
         'feedback': None, 'raw': None, 'meals': None, 'error': None})
    if state['error'] is not None:
        raise state['error']
    return state['meals']
