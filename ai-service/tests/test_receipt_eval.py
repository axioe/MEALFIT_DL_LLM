import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'ml' / 'receipt'))
from receipt_capture import capture_metadata, mask_text
from receipt_eval import evaluate, match_items, same_quantity, score_receipt
from receipt_fixture import FixtureError, load_fixtures, save_fixture, validate_fixture
from receipt_synth import generate


# 정답 식품만 반환하는 검증용 파서를 만듦
def truth_parser(fixture):
    # 정답을 그대로 돌려주는 가짜 파서
    def parse(lines, diagnostics):
        return {'purchaseDate': fixture['truth']['purchaseDate'],
                'items': [dict(item) for item in fixture['truth']['items'] if item['food']]}
    return parse


class ReceiptSynthTest(unittest.TestCase):
    # 같은 시드는 같은 데이터를 만들고 모든 건이 형식 검사를 통과함
    def test_deterministic_and_valid(self):
        first, second = generate(12, seed=7), generate(12, seed=7)
        self.assertEqual(first, second)
        self.assertNotEqual(first, generate(12, seed=8))
        for fixture in first:
            validate_fixture(fixture)
        self.assertEqual({f['format'] for f in first}, {'mart_3col', 'mart_2col', 'convenience'})

    # 가짜 매장 정보만 쓰고 정답 합계가 품목 금액과 할인으로 맞춰짐
    def test_truth_has_food_and_total(self):
        for fixture in generate(9, seed=3):
            self.assertTrue(any(item['food'] for item in fixture['truth']['items']))
            self.assertIsNotNone(fixture['truth']['total'])
            self.assertTrue(all(line['box'] for line in fixture['ocr']['lines']))


class ReceiptFixtureTest(unittest.TestCase):
    # 독립된 정답 샘플을 반환함
    def sample(self):
        return copy.deepcopy(generate(1, seed=1)[0])

    # 수량만 있는 정답을 거부하는지 검사함
    def test_rejects_quantity_without_unit(self):
        fixture = self.sample()
        fixture['truth']['items'][0].update(quantity='1', unit=None)
        with self.assertRaises(FixtureError):
            validate_fixture(fixture)

    # 잘못된 스키마·단위를 거부하는지 검사함
    def test_rejects_wrong_schema_and_unit(self):
        fixture = self.sample()
        fixture['schema'] = 'other'
        with self.assertRaises(FixtureError):
            validate_fixture(fixture)
        fixture = self.sample()
        fixture['truth']['items'][0].update(quantity='1', unit='단')
        with self.assertRaises(FixtureError):
            validate_fixture(fixture)

    # 개인정보 검토 전 실제 영수증은 기본으로 평가에서 빠짐
    def test_skips_unreviewed_real_receipts(self):
        with tempfile.TemporaryDirectory() as directory:
            synthetic = self.sample()
            real = dict(self.sample(), id='real-0001', source='team_real', reviewed=False)
            save_fixture(synthetic, Path(directory) / 'a.json')
            save_fixture(real, Path(directory) / 'b.json')
            fixtures, skipped = load_fixtures(directory)
            self.assertEqual([f['id'] for f in fixtures], [synthetic['id']])
            self.assertEqual(skipped, ['real-0001'])
            self.assertEqual(len(load_fixtures(directory, include_unreviewed=True)[0]), 2)

    # 중복 ID를 거부하는지 검사함
    def test_rejects_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = self.sample()
            for name in ('a.json', 'b.json'):
                (Path(directory) / name).write_text(json.dumps(fixture, ensure_ascii=False), encoding='utf-8')
            with self.assertRaises(FixtureError):
                load_fixtures(directory)


class ReceiptScoringTest(unittest.TestCase):
    # g↔kg, mL↔L 환산은 같은 수량으로 보고 단위가 다르면 틀림
    def test_quantity_units(self):
        self.assertTrue(same_quantity({'quantity': '1500', 'unit': 'g'}, {'quantity': '1.5', 'unit': 'kg'}))
        self.assertTrue(same_quantity({'quantity': '0.9', 'unit': 'L'}, {'quantity': '900', 'unit': 'mL'}))
        self.assertFalse(same_quantity({'quantity': '2', 'unit': '개'}, {'quantity': '2', 'unit': '봉'}))
        self.assertTrue(same_quantity({'quantity': None, 'unit': None}, {'quantity': None, 'unit': None}))
        self.assertFalse(same_quantity({'quantity': '1', 'unit': '개'}, {'quantity': None, 'unit': None}))

    # 상품명 일대일 연결 결과를 검사함
    def test_matches_by_name_one_to_one(self):
        predicted = [{'productName': '두부 2', 'ingredientName': '두부'}, {'productName': '양파망'}]
        expected = [{'productName': '국산양파 1.5kg망', 'ingredientName': '양파'},
                    {'productName': '두부 300g', 'ingredientName': '두부'}]
        self.assertEqual(sorted(match_items(predicted, expected)), [(0, 1)])

    # 정답을 그대로 내면 모든 지표가 1이고 영수증도 완전 성공으로 셈
    def test_perfect_parser(self):
        fixtures = generate(6, seed=5)
        overall = evaluate(fixtures, parse=lambda lines, d, it=iter(fixtures): truth_parser(next(it))(lines, d))['overall']
        self.assertEqual(overall['item_recall'], 1.0)
        self.assertEqual(overall['item_precision'], 1.0)
        self.assertEqual(overall['quantity_accuracy'], 1.0)
        self.assertEqual(overall['receipt_perfect_rate'], 1.0)

    # 누락·비식품 제안이 오류로 집계되는지 검사함
    def test_empty_parser_and_nonfood(self):
        fixture = generate(1, seed=2)[0]
        stats, errors = score_receipt(fixture, lambda lines, d: {'items': []})
        self.assertEqual(stats['matched_food'], 0)
        self.assertEqual(stats['receipt_perfect'], 0)
        fixture['truth']['items'].append({'productName': '주방세제 1.2L', 'ingredientName': '', 'quantity': None,
                                          'unit': None, 'price': '3000', 'food': False})
        stats, errors = score_receipt(fixture, lambda lines, d: {'items': [{'productName': '주방세제 1.2L'}]})
        self.assertEqual(stats['matched_nonfood'], 1)
        self.assertIn('nonfood_proposed', {e['kind'] for e in errors})

    # 파서 예외가 보고서에 기록되는지 검사함
    def test_parser_exception_is_recorded(self):
        # 의도적으로 파서 예외를 발생시킴
        def broken(lines, diagnostics):
            raise ValueError('boom')
        stats, errors = score_receipt(generate(1)[0], broken)
        self.assertEqual(stats['parser_error'], 1)
        self.assertEqual(errors[0]['kind'], 'parser_error')

    # 현재 브랜치의 실제 파서로 합성 데이터를 끝까지 채점할 수 있음
    def test_runs_with_current_parser(self):
        report = evaluate(generate(9, seed=11))
        self.assertEqual(report['overall']['parser_error'], 0)
        self.assertEqual(report['overall']['receipts'], 9)


class ReceiptCaptureMaskTest(unittest.TestCase):
    # 개인 번호와 민감한 줄이 가려지는지 검사함
    def test_masks_sensitive_lines_and_numbers(self):
        self.assertEqual(mask_text('카드번호 9410-1234-5678-0000'), '카드 [MASKED]')
        self.assertEqual(mask_text('TEL 02-123-4567'), 'TEL [MASKED]')
        self.assertEqual(mask_text('주문 12345678901'), '주문 ###########')
        self.assertEqual(mask_text('9410 1234 5678 0000'), '#### #### #### ####')

    # 검산 가능한 상품 열의 바코드를 보존하는지 검사함
    def test_keeps_valid_product_barcode(self):
        self.assertEqual(mask_text('8801234567893 3,980 1 3,980'), '8801234567893 3,980 1 3,980')


class ReceiptReviewRegressionTest(unittest.TestCase):
    # 독립된 유효 날짜·시간만 남기고 민감 번호 문맥은 우선 가림
    def test_dates_and_sensitive_context(self):
        for text in ('2026-11-30 14:22', '2026.11.30', '2026/11/30', '26-11-30',
                     '[매출] 2026-11-30 14:22', '구매일: 2026-11-30'):
            with self.subTest(text=text):
                self.assertEqual(mask_text(text), text)
        for text in ('카드 2026-11-30', '승인번호 20261130', 'TEL 010-1234-5678',
                     '전화 01012345678', '9410 1234 5678 0000', '9410-1234-5678-0000',
                     '상품코드 2026-11-30', '2026-99-30', '2026-11-30 99:22', '12345678',
                     '8801234567893'):
            with self.subTest(text=text):
                self.assertNotEqual(mask_text(text), text)
        self.assertNotIn('2026', mask_text('카드 2026-11-30'))

    # 머리말 없는 주소·매장과 POS가 포함된 영문 상품명을 구분함
    def test_address_store_and_english_product(self):
        for text in ('서울시 중구 세종대로 110', '강남구 테헤란로 123', '밀핏마트 테스트점', 'POS 1234'):
            self.assertIn('MASKED', mask_text(text))
        for text in ('POST CEREAL 500g', 'POSITIVE MILK', 'COMPOSTABLE BAG', '감자 3,980 1 3,980'):
            self.assertEqual(mask_text(text), text)

    # 정답 필드 누락은 채점 전에 파일·품목 위치를 포함해 거부함
    def test_missing_food_ingredient_is_validation_error(self):
        fixture = generate(1)[0]
        index = next(i for i, item in enumerate(fixture['truth']['items']) if item['food'])
        del fixture['truth']['items'][index]['ingredientName']
        with self.assertRaisesRegex(FixtureError, rf'truth.items\[{index}\].*ingredientName'):
            validate_fixture(fixture, 'nested/example.json')
        with self.assertRaises(FixtureError):
            evaluate([fixture], parse=lambda lines, d: self.fail('검증 전 파서를 실행하면 안 됨'))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'broken_truth.json'
            path.write_text(json.dumps(fixture), encoding='utf-8')
            with self.assertRaises(FixtureError) as caught:
                load_fixtures(directory)
            self.assertIn(str(path), str(caught.exception))

    # 사전 미지원 식품은 생략 대신 명시적인 빈 표준명을 허용함
    def test_unknown_food_uses_explicit_empty_name(self):
        fixture = generate(1)[0]
        for item in fixture['truth']['items']:
            if item['food']:
                item['ingredientName'] = ''
        validate_fixture(fixture)
        self.assertEqual(evaluate([fixture], truth_parser(fixture))['overall']['unexpected_mapping'], 0)

    # JSON 구문 오류는 원문 없이 파일·행·열을 안내함
    def test_json_error_reports_file_location(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'syntax.json'
            path.write_text('{\n invalid', encoding='utf-8')
            with self.assertRaises(FixtureError) as caught:
                load_fixtures(directory)
            self.assertIn(str(path), str(caught.exception))
            self.assertIn('행 2', str(caught.exception))

    # 미검토 자료도 중복 ID 검사에서 제외하지 않음
    def test_duplicate_unreviewed_id_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = dict(generate(1)[0], source='team_real', reviewed=False)
            save_fixture(fixture, Path(directory) / 'a.json')
            save_fixture(fixture, Path(directory) / 'b.json')
            with self.assertRaises(FixtureError) as caught:
                load_fixtures(directory)
            self.assertIn(fixture['id'], str(caught.exception))
            self.assertIn('a.json', str(caught.exception))
            self.assertIn('b.json', str(caught.exception))

    # 잘못된 금액·날짜를 기록하면서 기존 완전 성공률은 별도로 유지함
    def test_price_date_errors_and_strict_metric(self):
        fixture = generate(1)[0]
        result = truth_parser(fixture)([], {})
        result['purchaseDate'] = '2026-01-01' if fixture['truth']['purchaseDate'] != '2026-01-01' else None
        result['items'][0]['price'] = '0'
        stats, errors = score_receipt(fixture, lambda lines, d: result)
        self.assertEqual(stats['receipt_perfect'], 1)
        self.assertEqual(stats['receipt_strict_perfect'], 0)
        self.assertEqual({'price', 'date'}, {e['kind'] for e in errors})
        self.assertIn('productName', next(e for e in errors if e['kind'] == 'price'))

    # 표준명 없는 정답에 임의 표준명을 제안하면 오류 목록에 남김
    def test_unexpected_mapping_is_recorded(self):
        fixture = generate(1)[0]
        for item in fixture['truth']['items']:
            item['ingredientName'] = ''
        result = truth_parser(fixture)([], {})
        result['items'][0]['ingredientName'] = '임의표준명'
        stats, errors = score_receipt(fixture, lambda lines, d: result)
        self.assertEqual(stats['unexpected_mapping'], 1)
        self.assertIn('unexpected_mapping', {e['kind'] for e in errors})

    # 날짜 변형은 별도 버전이며 기본 생성 결과를 바꾸지 않음
    def test_opt_in_date_variants(self):
        baseline = generate(60, seed=42)
        variants = generate(60, seed=42, date_variants=True)
        self.assertEqual(baseline, generate(60, seed=42))
        self.assertFalse({f['id'] for f in baseline} & {f['id'] for f in variants})
        self.assertEqual(len({tag for f in variants for tag in f['tags'] if tag.startswith('date-')}), 6)
        for fixture, old in zip(variants, baseline):
            validate_fixture(fixture)
            self.assertEqual(fixture['truth'], old['truth'])
            self.assertEqual(fixture['ocr']['generatorVersion'], 'receipt-synth/v2-dates')

    # 수집 도구는 서비스와 다른 전처리 및 설치 버전을 명시함
    def test_capture_records_preprocessing(self):
        metadata = capture_metadata()
        self.assertEqual(metadata['preprocessing']['version'], 'capture-width-only-v1')
        self.assertFalse(metadata['preprocessing']['receiptTiles'])
        self.assertIn('paddleocr', metadata['packages'])

    # 달력에 없는 정답 날짜는 채점 전에 거부함
    def test_invalid_truth_calendar_date(self):
        fixture = generate(1)[0]
        fixture['truth']['purchaseDate'] = '2026-02-30'
        with self.assertRaisesRegex(FixtureError, '유효한 날짜'):
            validate_fixture(fixture)


if __name__ == '__main__':
    unittest.main()
