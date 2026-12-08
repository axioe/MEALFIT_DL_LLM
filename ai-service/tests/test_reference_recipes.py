"""RAG 1단계: Spring이 보낸 참고 레시피(referenceRecipes)를 검증하고 LLM 요청에 그대로 넘기는지 확인한다."""
import copy
import json
import unittest
from datetime import date

from app import create_app
from mealfit_ai.services import meal_plan_service, quick_recipe_service
from tests.test_meal_service import request_body, response_body
from tests.test_service import BODY, RESPONSE, TODAY
from fastapi.testclient import TestClient

REFERENCE = {'name': '두부 조림', 'cookTimeMin': 15, 'ingredients': ['두부 300g', '간장 5g'], 'steps': ['두부를 굽는다.', '간장을 넣어 졸인다.']}


class ReferenceRecipeTests(unittest.TestCase):
    def setUp(self):
        self.received = []

        def meal_generator(body, key, model):
            self.received.append(body)
            return json.dumps(response_body(), ensure_ascii=False)

        def quick_generator(body, key, model):
            self.received.append(body)
            return json.dumps(RESPONSE, ensure_ascii=False)

        self.app = create_app({'TESTING': True, 'LLM_BASE_URL': '', 'MEAL_GENERATOR': meal_generator,
                               'GENERATOR': quick_generator, 'TODAY': lambda: TODAY})
        self.client = TestClient(self.app, raise_server_exceptions=False)

    def post(self, path, body):
        return self.client.post(path, content=json.dumps(body, ensure_ascii=False), headers={'Content-Type': 'application/json'})

    def test_meal_plan_forwards_references_to_llm(self):
        body = dict(request_body(), referenceRecipes=[REFERENCE])
        self.assertEqual(self.post('/ai/meal-plans', body).status_code, 200)
        self.assertEqual(self.received[0]['referenceRecipes'], [REFERENCE])

    def test_quick_recipe_forwards_references_to_llm(self):
        body = dict(copy.deepcopy(BODY), referenceRecipes=[REFERENCE])
        self.assertEqual(self.post('/ai/quick-recipes', body).status_code, 200)
        self.assertEqual(self.received[0]['referenceRecipes'], [REFERENCE])

    def test_missing_references_means_empty_list(self):
        self.assertEqual(self.post('/ai/meal-plans', request_body()).status_code, 200)
        self.assertEqual(self.post('/ai/quick-recipes', copy.deepcopy(BODY)).status_code, 200)
        self.assertEqual([r['referenceRecipes'] for r in self.received], [[], []])

    def test_invalid_references_rejected(self):
        bad = [
            [REFERENCE] * 4,                                   # 4개 이상
            [dict(REFERENCE, userId=7)],                       # 모르는 필드
            [dict(REFERENCE, ingredients=[])],                 # 재료 없음
            [dict(REFERENCE, steps=['a'] * 5)],                # 단계 5개 이상
            [dict(REFERENCE, name='x' * 101)],                 # 이름 길이 초과
            [dict(REFERENCE, cookTimeMin=0)],                  # 조리 시간 범위 밖
            'not a list',
        ]
        for value in bad:
            with self.subTest(value=str(value)[:40]):
                self.assertEqual(self.post('/ai/meal-plans', dict(request_body(), referenceRecipes=value)).status_code, 400)
                self.assertEqual(self.post('/ai/quick-recipes', dict(copy.deepcopy(BODY), referenceRecipes=value)).status_code, 400)
        self.assertEqual(self.received, [])

    def test_prompts_explain_reference_usage(self):
        for prompt in (meal_plan_service.SYSTEM_PROMPT, quick_recipe_service.SYSTEM_PROMPT):
            self.assertIn('referenceRecipes', prompt)
            self.assertIn('베끼지', prompt)


if __name__ == '__main__':
    unittest.main()
