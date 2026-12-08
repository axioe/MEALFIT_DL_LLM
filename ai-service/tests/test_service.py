import copy
import json
import unittest
from datetime import date
import socket
import urllib.error
from unittest.mock import patch
from app import create_app
from mealfit_ai.clients.ollama_client import generate
from mealfit_ai.errors import ServiceError
from mealfit_ai.services.quick_recipe_service import validate_response
from mealfit_ai.schemas.validation import validate_request
from fastapi.testclient import TestClient

TODAY = date(2026, 10, 22)
BODY = {'ingredients': [{'name': '달걀', 'quantity': 4, 'unit': '개', 'expirationDate': '2026-10-25'},
                         {'name': '양파', 'quantity': '0.3', 'unit': 'kg'}],
        'selectedIngredients': ['달걀'], 'maxCookingMinutes': 15, 'recommendationCount': 1}
RESPONSE = {'recipes': [{'title': '달걀 양파 볶음', 'description': '간단한 볶음 요리', 'cookingMinutes': 10,
                        'servings': 1, 'ingredients': [{'name': '달걀', 'quantity': '2', 'unit': '개'},
                                                     {'name': '양파', 'quantity': '50', 'unit': 'g'}],
                        'steps': ['양파를 썰어 주세요.', '달걀과 함께 충분히 익혀 주세요.'], 'reason': '보유 재료 활용'}]}


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        def fake(request, key, model):
            self.calls.append(request)
            return json.dumps(RESPONSE, ensure_ascii=False)
        self.app = create_app({'TESTING': True, 'LLM_BASE_URL': '', 'GENERATOR': fake, 'TODAY': lambda: TODAY})
        self.client = TestClient(self.app, raise_server_exceptions=False)

    def send(self, body):
        return self.client.post('/ai/quick-recipes', content=json.dumps(body, ensure_ascii=False), headers={'Content-Type': 'application/json'})

    def test_health_without_llm(self):
        self.assertEqual(self.client.get('/health').json(), {'status': 'ok', 'service': 'mealfit-ai'})
        self.assertFalse(self.calls)

    def test_success_and_exact_unit_conversion(self):
        response = self.send(BODY)
        self.assertEqual(response.status_code, 200)
        onion = response.json()['recipes'][0]['ingredients'][1]
        self.assertEqual(onion['inventory']['quantity'], '300')
        self.assertEqual(onion['inventory']['unit'], 'g')
        self.assertEqual(response.json()['source'], 'AI_GENERATED')

    def test_invalid_json(self):
        self.assertEqual(self.client.post('/ai/quick-recipes', content='{', headers={'Content-Type': 'application/json'}).status_code, 400)

    def test_wrong_content_type(self):
        self.assertEqual(self.client.post('/ai/quick-recipes', content='{}').status_code, 415)

    def test_invalid_input_cases(self):
        for field, value in [('ingredients', []), ('selectedIngredients', []), ('selectedIngredients', ['없는 재료']),
                             ('recommendationCount', 6), ('recommendationCount', True), ('maxCookingMinutes', 16), ('maxCookingMinutes', 0)]:
            with self.subTest(field=field, value=value):
                body = copy.deepcopy(BODY); body[field] = value
                self.assertEqual(self.send(body).status_code, 400)
        self.assertFalse(self.calls)

    def test_invalid_ingredient_cases(self):
        for field, value in [('name', ''), ('quantity', 0), ('quantity', -1), ('quantity', True), ('quantity', '0.0001'),
                             ('quantity', '1000000000'), ('unit', ''), ('unit', 'x' * 21), ('expirationDate', '2026-02-30')]:
            with self.subTest(field=field, value=value):
                body = copy.deepcopy(BODY); body['ingredients'][0][field] = value
                self.assertEqual(self.send(body).status_code, 400)

    def test_decimal_number_precision(self):
        raw = json.dumps(BODY).replace('"quantity": 4', '"quantity": 0.125')
        response = self.client.post('/ai/quick-recipes', content=raw, headers={'Content-Type': 'application/json'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.calls[0]['ingredients'][0]['quantity'], '0.125')

    def test_expired_excluded_and_today_included(self):
        body = copy.deepcopy(BODY); body['ingredients'][0]['expirationDate'] = '2026-10-21'
        self.assertEqual(self.send(body).status_code, 400)
        body['selectedIngredients'] = ['양파']; self.send(body)
        self.assertEqual([item['name'] for item in self.calls[-1]['ingredients']], ['양파'])
        body['ingredients'][0]['expirationDate'] = '2026-10-22'; self.send(body)
        self.assertEqual(len(self.calls[-1]['ingredients']), 2)

    def test_count_and_time_and_steps_and_quantity_validated(self):
        for edit in [lambda x: x.update(recipes=[]), lambda x: x['recipes'][0].update(cookingMinutes=16),
                     lambda x: x['recipes'][0].update(steps=[]), lambda x: x['recipes'][0]['ingredients'][0].update(quantity='0'),
                     lambda x: x['recipes'][0].update(servings=True)]:
            response = copy.deepcopy(RESPONSE); edit(response)
            self.app.state.config['GENERATOR'] = lambda *_: json.dumps(response)
            self.assertEqual(self.send(BODY).status_code, 502)

    def test_missing_ingredient_and_unit_mismatch(self):
        response = copy.deepcopy(RESPONSE)
        response['recipes'][0]['ingredients'][0]['unit'] = 'g'
        response['recipes'][0]['ingredients'].append({'name': '치즈', 'quantity': '1', 'unit': '장'})
        result = validate_response(json.dumps(response), validate_request(BODY, TODAY))
        items = result['recipes'][0]['ingredients']
        self.assertEqual(items[0]['inventory']['status'], 'UNIT_MISMATCH')
        self.assertIsNone(items[0]['inventory']['shortageQuantity'])
        self.assertEqual(items[2]['inventory']['status'], 'NONE')

    def test_allergy_and_exclusions(self):
        for field in ['allergies', 'excludedIngredients']:
            body = copy.deepcopy(BODY); body[field] = ['달걀']
            self.assertEqual(self.send(body).status_code, 502)

    def test_restriction_matches_partial_and_synonym_names(self):
        cases = [('땅콩', '땅콩버터'), ('땅콩', ' 땅콩 '), ('달걀', '계란'), ('계란', '달걀'), ('우유', 'Milk')]
        for restricted, name in cases:
            for field in ['allergies', 'excludedIngredients']:
                with self.subTest(restricted=restricted, name=name, field=field):
                    body = copy.deepcopy(BODY); body[field] = [restricted]
                    response = copy.deepcopy(RESPONSE)
                    response['recipes'][0]['ingredients'].append({'name': name, 'quantity': '1', 'unit': '개'})
                    # 달걀이 금지 대상일 때는 기존 재료도 걸리므로 선택 재료와 무관하게 거부돼야 한다
                    with self.assertRaises(ServiceError):
                        validate_response(json.dumps(response), validate_request(body, TODAY))

    def test_restriction_allows_unrelated_ingredients(self):
        body = copy.deepcopy(BODY); body['excludedIngredients'] = ['땅콩']
        result = validate_response(json.dumps(RESPONSE), validate_request(body, TODAY))
        self.assertEqual(len(result['recipes']), 1)

    def test_invalid_ai_json(self):
        self.app.state.config['GENERATOR'] = lambda *_: '비밀 예외 내용'
        response = self.send(BODY)
        self.assertEqual(response.status_code, 502)
        self.assertNotIn('비밀', response.text)

    def test_error_format_does_not_leak(self):
        def fail(*_):
            raise RuntimeError('secret-value')
        self.app.state.config['GENERATOR'] = fail
        response = self.send(BODY)
        self.assertEqual(response.status_code, 500)
        self.assertEqual(set(response.json()), {'status', 'code', 'message', 'errors', 'timestamp'})
        self.assertNotIn('secret-value', response.text)

    def test_missing_llm_url(self):
        self.app.state.config['GENERATOR'] = generate
        response = self.send(BODY)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()['code'], 'AI_002')

    @patch('mealfit_ai.clients.ollama_client.post')
    def test_ollama_structured_output_and_timeout_config(self, post):
        post.return_value = {'message': {'content': json.dumps(RESPONSE)}}
        raw = generate(validate_request(BODY, TODAY), 'http://llm.test:11434/', 'gemma4:e2b', timeout=18)
        self.assertEqual(json.loads(raw), RESPONSE)
        url, body, timeout = post.call_args.args
        self.assertEqual(url, 'http://llm.test:11434/api/chat')
        self.assertEqual(timeout, 18)
        self.assertEqual(body['model'], 'gemma4:e2b')
        self.assertFalse(body['stream'])
        self.assertIn('recipes', body['format']['properties'])
        self.assertEqual(body['messages'][0]['role'], 'system')
        self.assertEqual(json.loads(body['messages'][1]['content'])['maxCookingMinutes'], 15)

    @patch('mealfit_ai.clients.ollama_client.post', side_effect=socket.timeout('secret-url'))
    def test_timeout_is_safe(self, _post):
        self.app.state.config['LLM_BASE_URL'] = 'http://llm.test:11434'; self.app.state.config['GENERATOR'] = generate
        response = self.send(BODY)
        self.assertEqual(response.status_code, 504)
        self.assertNotIn('secret-url', response.text)

    @patch('mealfit_ai.clients.ollama_client.post', side_effect=RuntimeError('secret-url'))
    def test_upstream_failure(self, _post):
        self.app.state.config['LLM_BASE_URL'] = 'http://llm.test:11434'; self.app.state.config['GENERATOR'] = generate
        self.assertEqual(self.send(BODY).status_code, 502)

    @patch('mealfit_ai.clients.ollama_client.post', return_value={'message': {'content': ''}})
    def test_empty_llm_content_is_upstream_failure(self, _post):
        self.app.state.config['LLM_BASE_URL'] = 'http://llm.test:11434'; self.app.state.config['GENERATOR'] = generate
        self.assertEqual(self.send(BODY).status_code, 502)

    def test_unknown_fields_and_routes(self):
        body = copy.deepcopy(BODY); body['email'] = 'not-forwarded@example.test'
        self.assertEqual(self.send(body).status_code, 400)
        self.assertEqual(self.client.get('/missing').status_code, 404)
        self.assertEqual(self.client.get('/ai/quick-recipes').status_code, 405)

    def test_expired_selection_not_forwarded(self):
        body = copy.deepcopy(BODY)
        body['selectedIngredients'] = ['달걀', '양파']
        body['ingredients'][0]['expirationDate'] = '2026-10-21'
        value = validate_request(body, TODAY)
        self.assertEqual(value['selectedIngredients'], ['양파'])

    def test_volume_conversion_and_exact_decimal_sum(self):
        from mealfit_ai.services.quick_recipe_service import compare
        inventory = [{'name': '우유', 'quantity': '0.1', 'unit': 'L'}, {'name': '우유', 'quantity': '0.2', 'unit': 'ml'}]
        result = compare({'name': '우유', 'quantity': '100.2', 'unit': 'ml'}, inventory)
        self.assertEqual(result['quantity'], '100.2')
        self.assertEqual(result['status'], 'SUFFICIENT')

    def test_size_limit(self):
        self.app.state.config['MAX_CONTENT_LENGTH'] = 10
        self.assertEqual(self.send(BODY).status_code, 413)

    @patch('mealfit_ai.clients.ollama_client.post')
    def test_ollama_http_errors(self, post):
        self.app.state.config.update(LLM_BASE_URL='http://llm.test:11434', GENERATOR=generate)
        cases = [(urllib.error.HTTPError('u', 404, 'model not found secret-detail', None, None), 502),
                 (urllib.error.HTTPError('u', 500, 'secret-detail', None, None), 502),
                 (urllib.error.URLError(ConnectionRefusedError('secret-detail')), 502),
                 (urllib.error.URLError(socket.timeout('secret-detail')), 504)]
        for error, status in cases:
            post.side_effect = error
            response = self.send(BODY)
            self.assertEqual(response.status_code, status)
            self.assertNotIn('secret-detail', response.text)

    def test_default_model_is_self_hosted_gemma(self):
        import os
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('LLM_MODEL', None)
            self.assertEqual(create_app({'OCR_PREDICTOR': object(), 'RECEIPT_PREDICTOR': object()}).state.config['LLM_MODEL'],
                             'gemma4:e2b')

    @patch('mealfit_ai.clients.ollama_client.post', side_effect=socket.timeout('secret-prompt-and-url'))
    def test_failure_logs_only_safe_diagnostics(self, _post):
        with self.assertLogs('mealfit_ai.clients.ollama_client', level='WARNING') as captured:
            with self.assertRaises(ServiceError):
                generate({'note': 'private-input'}, 'http://private-host:11434', 'gemma4:e2b')
        output = ' '.join(captured.output)
        self.assertIn('TimeoutError', output)
        self.assertIn('elapsed_ms=', output)
        self.assertNotIn('private-input', output)
        self.assertNotIn('private-host', output)
        self.assertNotIn('secret-prompt-and-url', output)

if __name__ == '__main__':
    unittest.main()
