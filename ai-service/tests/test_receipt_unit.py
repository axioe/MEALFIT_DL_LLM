import io
import json
import queue
import threading
import time
import unittest
from unittest.mock import Mock

from PIL import Image
from mealfit_ai.services.receipt_parser import parse_receipt, product_name_parts
from mealfit_ai.services.receipt_ocr_service import ReceiptOcrService
from mealfit_ai.services.receipt_unit_service import ReceiptUnitService, unit_targets


# 개인정보 없는 OCR 조각과 가격 열을 생성함
def fragments(name='감자6009', each='3980', count='1', total='3980'):
    values = [(name, 10, 190), (each, 220, 270), (count, 300, 320), (total, 360, 420)]
    return [dict(text=text, confidence=.99, box=[[left,10],[right,10],[right,40],[left,40]]) for text,left,right in values]


class ReceiptUnitTest(unittest.TestCase):
    # 정확한 브랜드 별칭만 후보로 연결하고 표시명·불확실 수량은 보존함
    def test_seoul_milk_alias_preserves_product_and_uncertain_quantity(self):
        for name in ('서울우유', '서울우유1'):
            with self.subTest(name=name):
                parts = product_name_parts(name, .99)
                self.assertEqual(parts['cleanedProductName'], name)
                self.assertEqual(parts['ingredientCandidateName'], '우유')
                item = parse_receipt(fragments(name, each='2800', count='2', total='5600'))['items'][0]
                self.assertEqual(item['productName'], name)
                self.assertEqual(item['ingredientName'], '우유')
                self.assertIsNone(item['quantity'])
                self.assertIsNone(item['unit'])
                self.assertIsNone(item['netQuantity'])
                self.assertEqual(item['purchaseQuantity'], '2')
                self.assertEqual(item['quantityStatus'], 'UNCERTAIN')

    # 명시된 규격만 분리하며 구매 수량이 명확할 때만 총용량을 계산함
    def test_seoul_milk_explicit_volume_uses_existing_quantity_rules(self):
        item = parse_receipt(fragments('서울우유1000ml', each='2800', count='2', total='5600'))['items'][0]
        self.assertEqual(item['productName'], '서울우유')
        self.assertEqual(item['ingredientName'], '우유')
        self.assertEqual((item['netQuantity'], item['netUnit']), ('1000', 'mL'))
        self.assertEqual((item['quantity'], item['unit']), ('2000', 'mL'))

    # 맛 우유·과자·임의 접미 숫자를 일반 우유로 확정하지 않음
    def test_milk_product_types_do_not_collapse_to_plain_milk(self):
        for name, expected in [('딸기우유', '딸기우유'), ('초코우유', '초코우유'),
                               ('서울우유 딸기우유', '딸기우유'), ('서울우유 초코우유', '초코우유'),
                               ('우유맛과자', ''), ('우유 맛 과자', ''), ('서울우유맛과자', ''),
                               ('딸기우유맛과자', ''), ('서울우유2', ''), ('서울우유1234', '')]:
            with self.subTest(name=name):
                item = parse_receipt(fragments(name))['items'][0]
                self.assertEqual(item['ingredientName'], expected)
                self.assertIsNone(item['quantity'])
                self.assertIsNone(item['unit'])

    # 기존 코드 정제·상품 유형·미확인 후보를 유지함
    def test_existing_ingredient_candidate_regressions(self):
        for name, expected in [('080감자', '감자'), ('대추방울토마토', '방울토마토'),
                               ('두부', '두부'), ('맛있는콩두부부', ''), ('치즈라면', '라면'), ('삼겹살', '삼겹살')]:
            with self.subTest(name=name):
                item = parse_receipt(fragments(name))['items'][0]
                self.assertEqual(item['ingredientName'], expected)
                self.assertIsNone(item['quantity'])
                self.assertIsNone(item['unit'])

    # 명시된 두 열 머리말에서만 같은 줄 구매 수량을 규격에 곱함
    def test_inline_two_columns_use_header_and_purchase(self):
        for name,quantity,unit in [('두부 300g','600','g'),('팽이버섯 3봉','6','봉'),('우유 1L','2','L')]:
            lines=[dict(text=value,confidence=.99) for value in ('상품명 수량 금액',name+' 2 3980')]
            item=parse_receipt(lines)['items'][0]
            self.assertEqual((item['quantity'],item['unit']),(quantity,unit))
            item=parse_receipt([dict(text=name+' 2 3980',confidence=.99)])['items'][0]
            self.assertIsNone(item['quantity'])

    # 표의 금액 글자가 훼손되면 단일 포장 중량을 총량으로 제안하지 않음
    def test_missing_or_corrupted_table_values_hold_total_quantity(self):
        for values in [('상품명 단가 수량 금액','두부 300g','11,300 3 33,9O0'),
                       ('상품명 단가 수량 금액','우유 1L')]:
            item=parse_receipt([dict(text=v,confidence=.99) for v in values])['items'][0]
            self.assertIsNone(item['quantity'])
            self.assertEqual(item['quantityStatus'],'UNCERTAIN')

    # 가격 표가 맞아도 명확한 생활용품은 미확인 식품 후보로 넣지 않음
    def test_household_products_stay_excluded_in_two_columns(self):
        for name in ('키친타올 4롤','키친타월 4롤','고무장갑'):
            self.assertEqual(parse_receipt([dict(text=v,confidence=.99) for v in ('상품명 수량 금액',name+' 1 3980')])['items'],[])

    # 수량이 미확정이고 상품명·우측 가격 문맥이 모두 있는 경우만 선택함
    def test_context_requires_geometry_and_verified_prices(self):
        lines = fragments()
        items = parse_receipt(lines)['items']
        self.assertEqual(unit_targets(lines, items)[0]['quantity'], '600')
        for values in [fragments('5009감자'), fragments('8801234500099'), fragments('감자', '5009', '1', '5009'),
                       fragments(count='2'), [lines[0]], [dict(text='감자6009 3980 1 3980',confidence=.99)]]:
            with self.subTest(values=values):
                self.assertEqual(unit_targets(values, parse_receipt(values)['items']), [])

    # 명시된 중량과 실제 상품 숫자는 원문 그대로 두며 단정한 보정은 하지 않음
    def test_no_blanket_nine_conversion(self):
        for name in ('감자600g', '365우유', '감자50099', '삼겹살600g'):
            lines = fragments(name)
            self.assertEqual(unit_targets(lines, parse_receipt(lines)['items']), [])
        lines = fragments()
        before = json.dumps(lines)
        unit_targets(lines, parse_receipt(lines)['items'])
        self.assertEqual(before, json.dumps(lines))

    # 같은 상품의 대응 품목이 여러 개면 잘못 연결하지 않음
    def test_ambiguous_item_and_invalid_geometry_are_ignored(self):
        lines = fragments()
        item = parse_receipt(lines)['items'][0]
        self.assertEqual(unit_targets(lines, [item, dict(item)]), [])
        lines[0]['box'][0][0] = float('nan')
        self.assertEqual(unit_targets(lines, [item]), [])
        self.assertEqual(unit_targets([None], []), [])

    # 같은 검산 문맥의 실제 상품코드는 구별 불가하므로 여전히 확인 후보일 뿐임
    def test_attached_product_code_never_becomes_inventory_quantity(self):
        item = parse_receipt(fragments())['items'][0]
        self.assertIsNone(item['quantity'])
        self.assertIsNone(item['unit'])
        self.assertEqual(item['productName'], '감자6009')

    # 실제 모델 대신 준비된 프로토콜 응답만 연결함
    def auxiliary(self, response):
        service = ReceiptUnitService(dict(OCR_AUX_ENABLED=True, OCR_AUX_REC_MODEL_DIR='configured'))
        service.ready = True
        service.process = Mock()
        service.process.poll.return_value = None
        service.responses = Mock()
        service.responses.get.return_value = response
        return service

    # 재인식에서 g와 원래 숫자가 함께 확인돼도 실제 입고 수량은 반환하지 않음
    def test_recognized_weight_is_confirmation_candidate_only(self):
        lines = fragments()
        target = unit_targets(lines, parse_receipt(lines)['items'])
        service = self.auxiliary(dict(status='SUCCESS', results=[dict(text='감자600g',confidence=.96)]))
        result = service.suggest(Image.new('RGB', (450,60), 'white'), target, time.perf_counter()+8)
        self.assertEqual(result['candidates'][0]['quantity'], '600')
        self.assertTrue(result['candidates'][0]['requiresConfirmation'])
        self.assertNotIn('image', result['candidates'][0])

    # 단위·숫자·문자 신뢰도가 맞지 않으면 후보로 승격하지 않음
    def test_disagreement_low_confidence_and_malformed_reply(self):
        lines = fragments()
        targets = unit_targets(lines, parse_receipt(lines)['items'])
        for text,confidence in [('감자6009',.99), ('감자500g',.99), ('감자600g',.6)]:
            service = self.auxiliary(dict(status='SUCCESS', results=[dict(text=text,confidence=confidence)]))
            self.assertEqual(service.suggest(Image.new('RGB',(450,60)), targets, time.perf_counter()+8)['candidates'], [])

    # 남은 예산이 부족하거나 보조 워커가 바쁘면 v3를 기다리게 하지 않음
    def test_deadline_and_busy_skip_without_writing(self):
        lines = fragments()
        targets = unit_targets(lines, parse_receipt(lines)['items'])
        service = self.auxiliary({})
        self.assertEqual(service.suggest(Image.new('RGB',(450,60)),targets,time.perf_counter()+.01)['status'],'SKIPPED')
        service.process.stdin.write.assert_not_called()
        service.lock.acquire()
        try:
            self.assertEqual(service.suggest(Image.new('RGB',(450,60)),targets,time.perf_counter()+8)['status'],'SKIPPED')
        finally:
            service.lock.release()

    # 시간 초과는 보조 워커만 정리하고 기본 결과를 버리지 않음
    def test_auxiliary_timeout_preserves_base_worker(self):
        service = self.auxiliary({})
        service.responses.get.side_effect = queue.Empty
        service.close = Mock()
        lines = fragments()
        result = service.suggest(Image.new('RGB',(450,60)),unit_targets(lines,parse_receipt(lines)['items']),time.perf_counter()+8)
        self.assertEqual(result['status'],'TIMEOUT')
        service.close.assert_called_once()

    # 서비스 결합 후에도 수량·상품명은 유지하고 선택 필드만 추가함
    def test_combined_service_and_failure_fallback(self):
        lines = fragments()
        worker = Mock(ready=True)
        worker.timeout = 8
        worker.lock.acquire.return_value = True
        worker.process.poll.return_value = None
        worker.responses.get.return_value = dict(status='SUCCESS',lines=lines)
        auxiliary = Mock(enabled=True)
        auxiliary.suggest.return_value = dict(status='SUCCESS',regions=1,elapsedMs=30,candidates=[
            dict(itemIndex=0,quantity='600',unit='g',textConfidence=.99,source='V5_CONTEXT',scope='PACKAGE_WEIGHT',requiresConfirmation=True)])
        result = ReceiptOcrService({},worker,auxiliary).recognize(Image.new('RGB',(450,60),'white'))
        item = result['items'][0]
        self.assertEqual(item['productName'],'감자6009')
        self.assertIsNone(item['quantity'])
        self.assertIsNone(item['unit'])
        self.assertEqual(item['weightCandidate']['quantity'],'600')
        auxiliary.suggest.side_effect = RuntimeError('원문 없는 의도적 오류')
        result = ReceiptOcrService({},worker,auxiliary).recognize(Image.new('RGB',(450,60),'white'))
        self.assertEqual(result['status'],'SUCCESS')
        self.assertNotIn('weightCandidate',result['items'][0])
        worker.close.assert_not_called()

    # 설정 누락 시 모델을 로드하지 않고 기존 v3 동작을 유지함
    def test_default_disabled(self):
        service = ReceiptUnitService({})
        service.warmup()
        self.assertFalse(service.enabled)
        self.assertIsNone(service.process)


if __name__ == '__main__':
    unittest.main()
