"""영수증 파서를 평가 데이터로 채점한다 (OCR 결과 → parse_receipt → 정답 비교).

OCR 모델은 실행하지 않는다. 같은 OCR 결과로 파서만 바꿔 가며 비교할 수 있다.
현재 체크아웃된 브랜치의 mealfit_ai.services.receipt_parser를 그대로 불러온다. 실행 예:

    python ml/receipt/receipt_eval.py D:/MealFit_receipt_eval --out report.json
"""
import argparse
import difflib
import json
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from receipt_fixture import FixtureError, load_fixtures, normalize_name, to_decimal, validate_fixture

UNIT_ALIASES = {'ml': 'mL', 'l': 'L', '리터': 'L', 'kg': 'kg', 'g': 'g'}
SCALE = {('kg', 'g'): Decimal(1000), ('g', 'kg'): Decimal('0.001'),
         ('L', 'mL'): Decimal(1000), ('mL', 'L'): Decimal('0.001')}
MATCH_THRESHOLD = 0.6
SCORING_VERSION = 'mealfit-receipt-score/v2-diagnostics'


# 현재 작업 폴더의 서비스 파서를 읽기 전용으로 불러옴
def default_parser():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from mealfit_ai.services.receipt_parser import parse_receipt
    return parse_receipt


# 비교할 단위 표기만 통일함
def unit_key(unit):
    return UNIT_ALIASES.get((unit or '').lower(), unit) if unit else None


# 호환 단위 환산 후 같은 수량인지 반환함
def same_quantity(predicted, expected):
    """수량·단위가 같은지. g↔kg, mL↔L 환산은 같은 값으로 본다."""
    if expected.get('quantity') is None:
        return predicted.get('quantity') is None
    value, unit = to_decimal(predicted.get('quantity')), unit_key(predicted.get('unit'))
    want, want_unit = to_decimal(expected['quantity']), unit_key(expected['unit'])
    if value is None or unit is None:
        return False
    if unit != want_unit:
        if (unit, want_unit) not in SCALE:
            return False
        value = value * SCALE[(unit, want_unit)]
    return value == want


# 기존 상품명·재료명 연결 점수를 유지함
def similarity(predicted, expected):
    a, b = normalize_name(predicted.get('productName')), normalize_name(expected['productName'])
    score = difflib.SequenceMatcher(None, a, b).ratio() if a and b else 0.0
    if expected.get('ingredientName') and predicted.get('ingredientName') == expected['ingredientName']:
        score = max(score, 0.75)
    return score


# 기존 유사도 순서대로 예측과 정답을 일대일 연결함
def match_items(predicted, expected):
    """유사도가 높은 쌍부터 1:1로 연결한다. 반환: [(예측 index, 정답 index)]"""
    pairs = sorted(((similarity(p, e), pi, ei) for pi, p in enumerate(predicted) for ei, e in enumerate(expected)),
                   reverse=True)
    used_p, used_e, matched = set(), set(), []
    for score, pi, ei in pairs:
        if score < MATCH_THRESHOLD:
            break
        if pi not in used_p and ei not in used_e:
            used_p.add(pi)
            used_e.add(ei)
            matched.append((pi, ei))
    return matched


class Counter:
    FIELDS = ('receipts', 'food_truth', 'predicted', 'matched_food', 'matched_nonfood',
              'ingredient_total', 'ingredient_correct', 'unexpected_mapping',
              'quantity_total', 'quantity_correct', 'quantity_proposed_wrong',
                'price_total', 'price_correct', 'date_total', 'date_correct', 'receipt_perfect', 'receipt_strict_perfect', 'parser_error')

    # 모든 지표의 누적 건수를 초기화함
    def __init__(self):
        self.values = dict.fromkeys(self.FIELDS, 0)

    # 영수증 한 건의 지표를 누적함
    def add(self, other):
        for key, value in other.items():
            self.values[key] += value

    # 기존 비율과 새 엄격 완전 성공률을 분리해 반환함
    def summary(self):
        v = self.values

        # 분모가 없으면 미측정으로 반환함
        def ratio(top, bottom):
            return round(v[top] / v[bottom], 4) if v[bottom] else None
        return {**v,
                'item_recall': ratio('matched_food', 'food_truth'),
                'item_precision': round(v['matched_food'] / v['predicted'], 4) if v['predicted'] else None,
                'ingredient_accuracy': ratio('ingredient_correct', 'ingredient_total'),
                'quantity_accuracy': ratio('quantity_correct', 'quantity_total'),
                'price_accuracy': ratio('price_correct', 'price_total'),
                'date_accuracy': ratio('date_correct', 'date_total'),
                'receipt_perfect_rate': ratio('receipt_perfect', 'receipts'),
                'receipt_strict_perfect_rate': ratio('receipt_strict_perfect', 'receipts')}


# 정답 검증 후 품목·금액·날짜 오류를 따로 채점함
def score_receipt(fixture, parse):
    validate_fixture(fixture, f"fixture {fixture.get('id', '?')}" if isinstance(fixture, dict) else 'fixture')
    stats = dict.fromkeys(Counter.FIELDS, 0)
    stats['receipts'] = 1
    truth = fixture['truth']
    expected = truth['items']
    stats['food_truth'] = sum(item['food'] for item in expected)
    errors = []
    try:
        result = parse(fixture['ocr']['lines'], {})
    except Exception as error:  # 평가 도구는 파서 예외도 결과로 기록함
        stats['parser_error'] = 1
        return stats, [{'kind': 'parser_error', 'error': type(error).__name__}]
    predicted = result.get('items', [])
    stats['predicted'] = len(predicted)
    matched = dict((ei, pi) for pi, ei in match_items(predicted, expected))
    perfect = True
    for ei, item in enumerate(expected):
        pi = matched.get(ei)
        if pi is None:
            if item['food']:
                perfect = False
                errors.append({'kind': 'missed', 'productName': item['productName']})
            continue
        got = predicted[pi]
        if not item['food']:
            stats['matched_nonfood'] += 1
            perfect = False
            errors.append({'kind': 'nonfood_proposed', 'productName': item['productName']})
            continue
        stats['matched_food'] += 1
        if item['ingredientName']:
            stats['ingredient_total'] += 1
            if got.get('ingredientName') == item['ingredientName']:
                stats['ingredient_correct'] += 1
            else:
                perfect = False
                errors.append({'kind': 'ingredient', 'productName': item['productName'],
                               'expected': item['ingredientName'], 'got': got.get('ingredientName')})
        elif got.get('ingredientName'):
            stats['unexpected_mapping'] += 1
            errors.append({'kind': 'unexpected_mapping', 'productName': item['productName'],
                           'expected': '', 'got': got.get('ingredientName')})
        if item.get('quantity') is not None:
            stats['quantity_total'] += 1
            if same_quantity(got, item):
                stats['quantity_correct'] += 1
            else:
                perfect = False
                errors.append({'kind': 'quantity', 'productName': item['productName'],
                               'expected': f"{item['quantity']}{item['unit']}",
                               'got': f"{got.get('quantity')}{got.get('unit') or ''}"})
        if got.get('quantity') is not None and not same_quantity(got, item):
            stats['quantity_proposed_wrong'] += 1
        if item.get('price') is not None:
            stats['price_total'] += 1
            correct = to_decimal(got.get('price')) == to_decimal(item['price'])
            stats['price_correct'] += correct
            if not correct:
                errors.append({'kind': 'price', 'productName': item['productName'],
                               'expected': item['price'], 'got': got.get('price')})
    unmatched_predictions = len(predicted) - len(matched)
    if unmatched_predictions:
        perfect = False
        errors.append({'kind': 'extra_prediction', 'count': unmatched_predictions})
    if truth.get('purchaseDate'):
        stats['date_total'] = 1
        stats['date_correct'] = int(result.get('purchaseDate') == truth['purchaseDate'])
        if not stats['date_correct']:
            errors.append({'kind': 'date', 'expected': truth['purchaseDate'], 'got': result.get('purchaseDate')})
    stats['receipt_perfect'] = int(perfect)
    stats['receipt_strict_perfect'] = int(perfect and not stats['quantity_proposed_wrong']
        and not any(error['kind'] in ('price', 'date', 'unexpected_mapping') for error in errors))
    return stats, errors


# 전체 정답을 먼저 검증하고 형식·출처·태그별 보고서를 생성함
def evaluate(fixtures, parse=None):
    fixtures = list(fixtures)
    for fixture in fixtures:
        validate_fixture(fixture, f"fixture {fixture.get('id', '?')}" if isinstance(fixture, dict) else 'fixture')
    parse = parse or default_parser()
    overall, by_format, by_source, by_tag = Counter(), defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    error_kinds, details = defaultdict(int), []
    for fixture in fixtures:
        stats, errors = score_receipt(fixture, parse)
        overall.add(stats)
        by_format[fixture['format']].add(stats)
        by_source[fixture['source']].add(stats)
        for tag in fixture.get('tags', []):
            by_tag[tag].add(stats)
        for error in errors:
            error_kinds[error['kind']] += 1
        if errors:
            details.append({'id': fixture['id'], 'errors': errors})
    return {'scoringVersion': SCORING_VERSION, 'overall': overall.summary(),
            'by_format': {k: v.summary() for k, v in sorted(by_format.items())},
            'by_source': {k: v.summary() for k, v in sorted(by_source.items())},
            'by_tag': {k: v.summary() for k, v in sorted(by_tag.items())},
            'error_kinds': dict(sorted(error_kinds.items())), 'receipts': details}


# 채점 요약을 콘솔 표로 표시함
def print_table(report):
    keys = ('receipts', 'item_recall', 'item_precision', 'ingredient_accuracy', 'quantity_accuracy',
            'price_accuracy', 'date_accuracy', 'receipt_perfect_rate')
    rows = [('전체', report['overall'])] + list(report['by_format'].items()) + list(report['by_tag'].items())
    print('구분'.ljust(14) + ''.join(key[:12].rjust(13) for key in keys))
    for name, values in rows:
        cells = ''.join(('-' if values[key] is None else str(values[key])).rjust(13) for key in keys)
        print(str(name)[:14].ljust(14) + cells)
    print('오류 유형:', report['error_kinds'])


# 잘못된 정답 파일은 경로가 포함된 검증 오류로 안내함
def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('fixtures', type=Path, help='평가 데이터 폴더 (하위 폴더 포함)')
    parser.add_argument('--out', type=Path, help='상세 보고서 JSON 저장 경로')
    parser.add_argument('--include-unreviewed', action='store_true', help='개인정보 미검토 실제 영수증도 포함')
    parser.add_argument('--min-recall', type=float, help='전체 item_recall이 이 값보다 낮으면 종료 코드 1')
    args = parser.parse_args()
    if args.out and args.out.resolve().is_relative_to(args.fixtures.resolve()):
        parser.error('보고서를 평가 데이터 폴더 안에 저장하면 다음 실행 때 데이터로 읽힘. 다른 폴더를 지정하세요')
    try:
        fixtures, skipped = load_fixtures(args.fixtures, args.include_unreviewed)
    except FixtureError as error:
        parser.error(str(error))
    if skipped:
        print(f'개인정보 미검토로 제외: {len(skipped)}건')
    if not fixtures:
        parser.error('평가할 데이터가 없음')
    report = evaluate(fixtures)
    print_table(report)
    if args.out:
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    recall = report['overall']['item_recall']
    if args.min_recall is not None and (recall is None or recall < args.min_recall):
        sys.exit(1)


if __name__ == '__main__':
    main()
