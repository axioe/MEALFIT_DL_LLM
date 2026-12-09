import json
import unittest
from datetime import date

from app import create_app
from mealfit_ai.errors import ServiceError
from tests.test_meal_service import request_body, response_body
from fastapi.testclient import TestClient

GOOD = json.dumps(response_body(), ensure_ascii=False)
BAD = json.dumps([{'mealType': 'BREAKFAST'}])
RESTRICTED = json.dumps([dict(m, ingredients=[{'name': '땅콩버터', 'quantity': '10', 'unit': 'g'}])
                         for m in response_body()], ensure_ascii=False)


class MealPlanGraphTest(unittest.TestCase):
    def make(self, outputs, retries=1, budget=18.0):
        self.calls = []
        self.timeouts = []

        def generator(body, url, model, timeout=None):
            self.calls.append(body)
            self.timeouts.append(timeout)
            out = outputs[min(len(self.calls) - 1, len(outputs) - 1)]
            if isinstance(out, Exception):
                raise out
            return out

        app = create_app({'TESTING': True, 'MEAL_GENERATOR': generator, 'MEAL_GRAPH_RETRIES': retries,
                          'MEAL_GRAPH_BUDGET': budget, 'TODAY': lambda: date(2026, 10, 22)})
        return TestClient(app, raise_server_exceptions=False)

    def post(self, client):
        return client.post('/ai/meal-plans', json=request_body())

    def test_valid_first_try_calls_once(self):
        response = self.post(self.make([GOOD]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(self.calls), 1)
        self.assertNotIn('retryFeedback', self.calls[0])

    def test_invalid_then_valid_retries_with_feedback(self):
        response = self.post(self.make([BAD, GOOD]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(self.calls), 2)
        self.assertIn('retryFeedback', self.calls[1])

    def test_retry_waits_only_for_the_remaining_time(self):
        from mealfit_ai.services import meal_plan_graph, meal_plan_service
        ticks = iter([0.0, 8.5, 8.5, 10.0])  # 첫 호출 8.5초, 재시도 1.5초
        outputs, timeouts = iter([BAD, GOOD]), []

        def generator(body, url, model, timeout=None):
            timeouts.append(timeout)
            return next(outputs)

        meal_plan_graph.run(meal_plan_service.validate_request(request_body(), date(2026, 10, 22)),
                            generator, meal_plan_service.validate_response, '', 'm',
                            max_retries=1, budget=18.0, clock=lambda: next(ticks))
        self.assertEqual(timeouts, [None, 11.0])  # 18 + 1.5 - 8.5

    def test_cook_time_range_is_part_of_the_response_schema(self):
        from mealfit_ai.services import meal_plan_service
        for requested, maximum in ((20, 20), (None, 300)):
            field = meal_plan_service.response_schema({'cookTimeMin': requested})['items']['properties']['cookTimeMin']
            self.assertEqual((field['minimum'], field['maximum']), (1, maximum))
        self.assertNotIn('maximum', meal_plan_service.RESPONSE_SCHEMA['items']['properties']['cookTimeMin'])

    def test_restricted_ingredient_is_retried_then_accepted(self):
        self.assertEqual(self.post(self.make([RESTRICTED, GOOD])).status_code, 200)

    def test_still_invalid_after_retry_returns_ai_004(self):
        response = self.post(self.make([BAD, RESTRICTED]))
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()['code'], 'AI_004')

    def test_retry_disabled(self):
        response = self.post(self.make([BAD, GOOD], retries=0))
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(response.status_code, 502)

    def test_llm_call_error_is_not_retried(self):
        response = self.post(self.make([ServiceError(504, 'AI_005', '시간 초과'), GOOD]))
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(response.status_code, 504)

    def test_no_retry_when_budget_would_be_exceeded(self):
        clock = iter(x * 10.0 for x in range(100))  # 호출 한 번이 10초
        from mealfit_ai.services import meal_plan_graph, meal_plan_service
        calls = []

        def generator(body, url, model):
            calls.append(body)
            return BAD

        with self.assertRaises(ServiceError):
            meal_plan_graph.run(meal_plan_service.validate_request(request_body(), date(2026, 10, 22)),
                                generator, meal_plan_service.validate_response, '', 'm',
                                max_retries=1, budget=18.0, clock=lambda: next(clock))
        self.assertEqual(len(calls), 1)


if __name__ == '__main__':
    unittest.main()
