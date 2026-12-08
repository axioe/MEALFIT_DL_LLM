import unittest
import json
import tempfile
from pathlib import Path
from datetime import date
from unittest.mock import Mock
from mealfit_ai import create_app
from mealfit_ai.errors import ServiceError
from mealfit_ai.services.expiry_service import ExpiryPredictor, features
from ml.expiry.prepare_data import validate, catalog_coverage, catalog_names
from ml.expiry.evaluate import evaluate
from fastapi.testclient import TestClient


class ExpiryTests(unittest.TestCase):
    # 모델 미준비 시 가짜 예측 대신 수동 입력 복귀 오류를 확인함.
    def test_disabled(self):
        with self.assertRaises(ServiceError) as context:
            ExpiryPredictor({}).predict({})
        self.assertEqual(context.exception.status, 503)

    # Flask 전용 경로와 외부 모델 없는 테스트 주입을 확인함.
    def test_api(self):
        predictor = Mock()
        predictor.predict.return_value = {'predictable': True, 'q20Days': 2, 'q50Days': 4}
        client = TestClient(create_app({'TESTING': True, 'OCR_PREDICTOR': Mock(),
            'RECEIPT_PREDICTOR': Mock(), 'EXPIRY_PREDICTOR': predictor}), raise_server_exceptions=False)
        result = client.post('/ai/expiry/predict', json={'ingredientName': '우유'})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()['q20Days'], 2)

    # 개봉·냉동 전환에도 실제 입고일부터 경과를 계산함.
    def test_feature_dates(self):
        body = dict(ingredientName='우유', storageLocation='FREEZER', stockedOn='2026-01-01',
            asOfDate='2026-01-11', isOpened=True, openedDate='2026-01-10')
        vector = features(body, ['우유'])
        self.assertAlmostEqual(vector[-4], 10/365)
        for changed in ({'stockedOn': '2027-01-01'}, {'isOpened': None}, {'openedDate': None},
                        {'storageLocation': 'UNKNOWN'}, {'ingredientName': '과자'}):
            with self.assertRaises(ServiceError): features(dict(body, **changed), ['우유'])

    # 사용자 입력 기한·폐기일·빈 데이터로 실제 관측 정답을 대체하지 못하게 함.
    def test_no_proxy_labels(self):
        with self.assertRaises(ValueError): validate([])
        with self.assertRaises(ValueError): validate([{'labelType': 'USER_SELECTED'}])

    # 관측 자료 검증의 사용자·실물·시간 누수를 각각 재현함.
    def test_observation_group_and_time_leakage(self):
        base = dict(ingredientName='우유', storageLocation='FRIDGE', isOpened=False, stockInSource='DIRECT',
            labelType='OBSERVED_ENDPOINT', censored=False, endpointType='QUALITY_OBSERVED',
            sourceUrl='https://example.invalid/test-fixture', license='TEST_ONLY', measurementProtocol='UNIT_TEST',
            sourceGroup='fixture')
        rows = []
        for index, (split, month) in enumerate((('train', 1), ('validation', 3), ('test', 5))):
            rows.append(dict(base, id=str(index), split=split, stockedOn=f'2026-{month:02d}-01',
                asOfDate=f'2026-{month:02d}-02', observedEndpointDate=f'2026-{month:02d}-10',
                userGroup=f'user-{index}', physicalGroup=f'physical-{index}', sessionGroup=f'session-{index}'))
        vocabulary, splits = validate(rows)
        self.assertEqual(vocabulary, ['우유'])
        self.assertEqual(len(splits['test']), 1)
        for field in ('userGroup', 'physicalGroup', 'sessionGroup'):
            changed = [dict(r) for r in rows]
            changed[1][field] = changed[0][field]
            with self.assertRaisesRegex(ValueError, '누수'): validate(changed)
        changed = [dict(r) for r in rows]
        changed[0]['observedEndpointDate'] = '2026-03-05'
        with self.assertRaisesRegex(ValueError, '시간 누수'): validate(changed)
        changed = [dict(r) for r in rows]
        changed[1]['endpointType'] = 'SAFETY_OBSERVED'
        with self.assertRaisesRegex(ValueError, '혼합'): validate(changed)

    # 비정상 평가 수치와 미승인 카드는 모델을 열기 전에 차단함.
    def test_card_rejects_invalid_metrics(self):
        with tempfile.TemporaryDirectory() as folder:
            card = dict(approvedForServing=True, featureVersion='expiry-features-v1', ingredients=['우유'],
                evaluation=dict(independentEvaluation=True, maeQ50=float('nan'), referenceMae=2, lateRateQ20=0, p95Ms=1))
            (Path(folder)/'model_card.json').write_text(json.dumps(card), encoding='utf-8')
            with self.assertRaises(ServiceError) as context:
                ExpiryPredictor(dict(EXPIRY_ENABLED=True, EXPIRY_MODEL_DIR=folder)).predict({})
            self.assertEqual(context.exception.status, 503)

    # 장시간 대기 중인 요청을 누적하지 않고 수동 입력 복귀를 허용함.
    def test_busy_model_is_bounded(self):
        predictor = ExpiryPredictor({})
        predictor.lock.acquire()
        try:
            with self.assertRaises(ServiceError): predictor.predict({})
        finally:
            predictor.lock.release()

    # 기준표보다 낮은 오차만으로 늦은 예측 기준을 우회하지 못하게 함.
    def test_gates_and_groups(self):
        row = dict(actualDays=4, q20=2, q50=4, referenceDays=8, latencyMs=1,
                   ingredientName='우유', storageLocation='FRIDGE', sourceGroup='observed')
        self.assertFalse(evaluate([row])['activationEligible'])
        self.assertTrue(evaluate([row], independent=True)['activationEligible'])
        self.assertFalse(evaluate([dict(row, q20=5,q50=5)], independent=True)['activationEligible'])

    # 데이터가 없는 재료도 전체 대상 목록과 부족 현황에서 누락하지 않음.
    def test_full_catalog_coverage(self):
        catalog = dict(scope='ALL_DATABASE_STANDARDS', standardCount=2,
                       standards=[dict(id=1,name='우유'),dict(id=2,name='두부')])
        coverage = catalog_coverage([], catalog)
        self.assertEqual(coverage['targetCount'], 2)
        self.assertEqual(coverage['missing']['test'], ['우유','두부'])
        self.assertFalse(coverage['allIngredientsEvaluated'])
        with self.assertRaises(ValueError):
            catalog_names(dict(catalog, standardCount=3))
        with self.assertRaises(ValueError):
            catalog_coverage([dict(ingredientName='임의재료',split='train')],catalog)

    # 일부 재료만 평가한 모델을 전체 지원 모델로 승인하지 못하게 함.
    def test_partial_model_cannot_activate(self):
        row = dict(actualDays=4,q20=2,q50=4,referenceDays=8,latencyMs=1,
                   ingredientName='우유',storageLocation='FRIDGE',sourceGroup='unit-test')
        report = evaluate([row],independent=True,target_ingredients=['우유','두부'])
        self.assertFalse(report['activationEligible'])
        self.assertEqual(report['missingIngredients'],['두부'])

    # 무한대·뒤집힌 분위수·빈 평가를 거부함.
    def test_invalid_metrics(self):
        with self.assertRaises(ValueError): evaluate([])
        with self.assertRaises(ValueError): evaluate([dict(actualDays=2,q20=3,q50=1,referenceDays=4,latencyMs=1)])


if __name__ == '__main__':
    unittest.main()
