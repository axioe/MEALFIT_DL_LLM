import unittest
from copy import deepcopy
from mealfit_ai.services.storage_rule_service import StorageRuleService
from mealfit_ai.errors import ServiceError


class StorageRulesTest(unittest.TestCase):
    # 외부 호출 없이 실제 출처 기준표로 각 조건을 검증함.
    def setUp(self):
        self.service=StorageRuleService({})
        self.body=dict(ingredientId=11,ingredientName='닭가슴살',stockedOn='2026-12-01',asOfDate='2026-12-02',
            isOpened=False,openedDate=None,hasComplexStorageHistory=False,hasUserExpiry=False,
            continuousStorageConfirmed=True,storageStartConfirmed=True,foodState='RAW_FRESH',
            storageLocation='FRIDGE',storageTemperatureC=4)

    # 59종을 빠짐없이 검토하고 근거 없는 기간을 채우지 않음.
    def test_catalog_and_coverage(self):
        coverage=self.service.coverage()
        self.assertEqual(len(coverage['ingredients']),59)
        self.assertEqual(sum(e['status']=='PARTIAL' for e in coverage['ingredients']),50)
        self.assertEqual(sum(e['status']=='GUIDANCE_ONLY' for e in coverage['ingredients']),9)
        self.assertEqual(coverage['counts']['unsupported'],0)
        for e in self.service.entries.values():
            self.assertEqual(bool(e['rules']),e['status']=='PARTIAL')

    # 출처의 범위와 짧은 기간을 사용하며 분위수 필드를 만들지 않음.
    def test_published_range(self):
        result=self.service.predict(self.body)
        self.assertEqual((result['recommendedMinDays'],result['recommendedMaxDays']),(1,2))
        self.assertEqual(result['recommendedDate'],'2026-12-02')
        self.assertEqual(result['source'],'RULE_BASED')
        self.assertTrue(result['sourceReferences'])
        self.assertNotIn('q20Days',result)
        self.assertNotIn('modelVersion',result)

    # 달걀과 생통고기의 별도 식품 상태 조건을 확인함.
    def test_egg_and_meat(self):
        for identifier,name,state,low,high in [(13,'달걀','RAW_IN_SHELL',21,35),
                (18,'돼지 안심','RAW_WHOLE_CUT',3,5),(19,'소고기 우둔살','RAW_WHOLE_CUT',3,5)]:
            with self.subTest(name=name):
                result=self.service.predict(dict(self.body,ingredientId=identifier,ingredientName=name,foodState=state))
                self.assertEqual((result['recommendedMinDays'],result['recommendedMaxDays']),(low,high))

    # 알려진 자료가 없는 재료·조건은 날짜 없이 수동 입력으로 전환함.
    def test_manual_fallback(self):
        for change in [dict(ingredientId=44,ingredientName='우유'),dict(ingredientId=999),
                dict(ingredientId=11,ingredientName='삼겹살'),dict(storageLocation='FREEZER'),
                dict(storageLocation='PANTRY'),dict(foodState='COOKED'),dict(storageTemperatureC=5),
                dict(storageTemperatureC=-1),dict(storageTemperatureC=None),dict(storageTemperatureC=True),
                dict(storageTemperatureC=float('nan')),dict(hasComplexStorageHistory=True),
                dict(hasComplexStorageHistory=None),dict(continuousStorageConfirmed=False),dict(storageStartConfirmed=False),
                dict(isOpened=True,openedDate='2026-12-02'),dict(hasUserExpiry=True)]:
            with self.subTest(change=change):
                result=self.service.predict(dict(self.body,**change))
                self.assertFalse(result['predictable'])
                self.assertNotIn('recommendedDate',result)
                self.assertNotIn('proposalToken',result)

    # 입고일 누락·미래 날짜·개봉일 역전은 검사 오류로 처리함.
    def test_invalid_dates(self):
        for change in [dict(stockedOn=None),dict(stockedOn='2026-12-03'),
                dict(isOpened=None),dict(isOpened=True,openedDate='2026-11-30')]:
            with self.subTest(change=change),self.assertRaises(ServiceError):
                self.service.predict(dict(self.body,**change))

    # 신규 입고는 실제 상태를 단정하지 않고 기준 조건과 주의사항을 안내함.
    def test_stock_in_preview(self):
        result=self.service.preview_stock_in(dict(ingredientId=13,ingredientName='달걀',
            storageLocation='FRIDGE',stockedOn='2026-12-02',asOfDate='2026-12-02'))
        self.assertEqual(result['recommendedDate'],'2026-12-23')
        self.assertIn('껍질째 생달걀 기준',result['conditions'])
        self.assertIn('냉장0~4°C 보관 기준',result['conditions'])
        for changes in [dict(storageLocation='FREEZER'),dict(ingredientId=44,ingredientName='우유')]:
            body=dict(ingredientId=13,ingredientName='달걀',storageLocation='FRIDGE',stockedOn='2026-12-02',asOfDate='2026-12-02')
            self.assertFalse(self.service.preview_stock_in(dict(body,**changes))['predictable'])
        with self.assertRaises(ServiceError):
            self.service.preview_stock_in(dict(ingredientId=13,ingredientName='달걀',storageLocation='FRIDGE',asOfDate='2026-12-02'))

    # 원본 레코드와 기간·단위가 일치하며 구매일 열을 개봉일 열로 바꾸지 않음.
    def test_all_fifty_date_rules_have_traceable_periods(self):
        dated=0
        for entry in self.service.entries.values():
            if not entry['rules']:
                result=self.service.preview_stock_in(dict(ingredientId=entry['ingredientId'],ingredientName=entry['ingredientName'],
                    storageLocation='FRIDGE',stockedOn='2026-12-02',asOfDate='2026-12-02'))
                self.assertFalse(result['predictable'])
                self.assertTrue(result['message'])
                self.assertTrue(result['sourceReferences'])
                self.assertNotIn('recommendedDate',result)
                continue
            dated+=1
            for rule in entry['rules']:
                with self.subTest(name=entry['ingredientName'],storage=rule['storageLocation']):
                    result=self.service.preview_stock_in(dict(ingredientId=entry['ingredientId'],ingredientName=entry['ingredientName'],
                        storageLocation=rule['storageLocation'],stockedOn='2026-12-02',asOfDate='2026-12-02'))
                    self.assertTrue(result['predictable'])
                    low,high=self.service.period_dates(rule,__import__('datetime').date(2026,12,2))
                    self.assertEqual(result['recommendedDate'],str(low))
                    self.assertEqual(result['recommendedMaxDays'],(high-__import__('datetime').date(2026,12,2)).days)
                    self.assertTrue(result['conditions'])
                    record=rule.get('sourceRecord')
                    if record:
                        self.assertEqual((record['minimum'],record['maximum'],record['unit']),
                            (rule['durationMin'],rule['durationMax'],rule['durationUnit']))
                        self.assertNotIn('After_Opening',record['prefix'])
        self.assertEqual(dated,50)

    # 사과의 냉장·실온과 실제 입고일 변경을 구분함.
    def test_apple_storage_and_date(self):
        body=dict(ingredientId=39,ingredientName='사과',storageLocation='FRIDGE',stockedOn='2026-12-02',asOfDate='2026-12-02')
        result=self.service.preview_stock_in(body)
        self.assertEqual(result['recommendedDate'],'2026-12-30')
        self.assertEqual((result['recommendedMinDays'],result['recommendedMaxDays']),(28,42))
        self.assertEqual(self.service.preview_stock_in(dict(body,storageLocation='PANTRY'))['recommendedDate'],'2026-12-23')
        self.assertFalse(self.service.preview_stock_in(dict(body,storageLocation='FREEZER'))['predictable'])
        self.assertEqual(self.service.preview_stock_in(dict(body,stockedOn='2026-12-01'))['recommendedDate'],'2026-12-29')

    # 월말·윤년·연 단위를 실제 달력으로 계산하고 고정30일로 대체하지 않음.
    def test_calendar_periods(self):
        from datetime import date
        for stocked,unit,value,expected in [(date(2026,1,31),'Months',1,date(2026,2,28)),
                (date(2028,1,31),'Months',1,date(2028,2,29)),(date(2028,2,29),'Years',1,date(2029,2,28)),
                (date(2026,12,2),'Months',2,date(2027,2,2))]:
            self.assertEqual(self.service.period_dates(dict(durationMin=value,durationMax=value,durationUnit=unit),stocked),(expected,expected))

    # 제품 표시·고정 기간 없음·개봉일 필요를 임의 일수로 채우지 않음.
    def test_guidance_is_not_a_date(self):
        expected={43:'PRODUCT_LABEL',44:'PRODUCT_LABEL',48:'OPENING_DATE_REQUIRED',57:'NO_FIXED_PERIOD',59:'NO_FIXED_PERIOD'}
        for identifier,kind in expected.items():
            entry=self.service.entries[identifier]
            result=self.service.preview_stock_in(dict(ingredientId=identifier,ingredientName=entry['ingredientName'],
                storageLocation='FRIDGE',stockedOn='2026-12-02',asOfDate='2026-12-02'))
            self.assertEqual(result['guidanceType'],kind)
            self.assertNotIn('recommendedDate',result)
            self.assertNotIn('proposalToken',result)

    # 이미 지난 안내 날짜도 입고일부터 계산하며 경과 시간을 초기화하지 않음.
    def test_age_and_disabled(self):
        result=self.service.predict(dict(self.body,stockedOn='2026-11-20'))
        self.assertEqual(result['recommendedDate'],'2026-11-21')
        self.assertTrue(result['recommendationPast'])
        with self.assertRaises(ServiceError):
            StorageRuleService({'EXPIRY_RULES_ENABLED':False}).predict(self.body)
        self.assertEqual(self.body,deepcopy(self.body))
