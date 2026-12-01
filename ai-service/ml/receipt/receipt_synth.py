"""정답이 자동으로 붙는 합성 영수증 평가 데이터(OCR 결과 수준)를 만든다.

이미지를 그리지 않고 OCR이 돌려줄 법한 text·confidence·box를 바로 만든다.
매장명·주소·전화·카드번호는 모두 가짜 값이다. 실행 예:

    python ml/receipt/receipt_synth.py --out D:/MealFit_receipt_eval/synthetic --count 60 --seed 42
"""
import argparse
import copy
import random
from decimal import Decimal
from pathlib import Path

from receipt_fixture import SCHEMA, save_fixture

# (상품 표기, 정답 표준명 또는 '', 규격 수량, 규격 단위, 규격이 셀 수 있는 단위인지)
# 규격이 없으면 구매 수량(개)이 정답 수량이다. 정답 수량을 영수증만으로 정할 수 없으면 net=None, unit='?'.
FOOD = [
    ('국산양파 1.5kg망', '양파', '1.5', 'kg', False),
    ('깐마늘 500g', '마늘', '500', 'g', False),
    ('햇감자 1kg', '감자', '1', 'kg', False),
    ('감자 800g', '감자', '800', 'g', False),
    ('국산콩두부 300g', '두부', '300', 'g', False),
    ('두부 300g', '두부', '300', 'g', False),
    ('대란 30구', '달걀', '30', '개', True),
    ('계란 10구', '달걀', '10', '개', True),
    ('서울우유 1L', '우유', '1', 'L', False),
    ('흰우유 900ml', '흰우유', '900', 'mL', False),
    ('국내산 삼겹살 600g', '삼겹살', '600', 'g', False),
    ('닭가슴살 1kg', '닭가슴살', '1', 'kg', False),
    ('애호박', '애호박', None, None, False),
    ('방울토마토 500g', '방울토마토', '500', 'g', False),
    ('콩나물 300g', '콩나물', '300', 'g', False),
    ('오이 3입', '오이', '3', '개', True),
    ('팽이버섯 3봉', '팽이버섯', '3', '봉', True),
    ('고등어 2마리', '고등어', '2', '마리', True),
    ('대파 1단', '대파', None, '?', False),
    ('바나나 1송이', '바나나', None, '?', False),
    ('양배추', '양배추', None, None, False),
    ('브로콜리', '브로콜리', None, None, False),
    ('신라면 5입', '', None, '?', False),
    ('햇반 210g', '', '210', 'g', False),
    ('배추김치 1kg', '김치', '1', 'kg', False),
]
NONFOOD = ['주방세제 1.2L', '종량제봉투 20L', '키친타올 4롤', '물티슈 100매', '고무장갑']
CONFUSIONS = [('g', '9'), ('kg', 'k9'), (',', '.'), ('0', 'O'), ('감', '갑'), ('양', '앙'), ('파', '따'), ('1', 'l')]
FORMAT_HEADERS = {'mart_3col': '상품명 단가 수량 금액', 'mart_2col': '상품명 수량 금액', 'convenience': '상품명 수량 금액'}


# 금액을 영수증 쉼표 표기로 반환함
def money(value):
    return f'{value:,}'


# 체크섬이 맞는 가상 상품 바코드를 생성함
def ean13(rng):
    body = [8, 8, 0] + [rng.randrange(10) for _ in range(9)]
    total = sum(d * (3 if i % 2 else 1) for i, d in enumerate(body))
    return ''.join(map(str, body)) + str((10 - total % 10) % 10)


# 한글·영문별 가상 문자 폭을 계산함
def text_width(text):
    return sum(24 if '\uac00' <= ch <= '\ud7a3' else 13 for ch in text)


class Canvas:
    """줄 단위로 OCR 조각을 쌓고 기울기·오인식 잡음을 넣는다."""

    # 고정 난수와 잡음 수준으로 가상 캔버스를 준비함
    def __init__(self, rng, noise):
        self.rng, self.noise = rng, noise
        self.slope = rng.uniform(-0.012, 0.012) * noise
        self.y, self.lines = 60.0, []

    # 문자 오인식과 기울기가 있는 OCR 조각을 추가함
    def fragment(self, text, x, right_align=False, corrupt=True):
        confidence = self.rng.uniform(0.9, 0.995)
        if corrupt and self.noise and self.rng.random() < 0.06 * self.noise:
            candidates = [pair for pair in CONFUSIONS if pair[0] in text]
            if candidates:
                old, new = self.rng.choice(candidates)
                text = text.replace(old, new, 1)
                confidence = self.rng.uniform(0.42, 0.8)
        width = text_width(text)
        left = x - width if right_align else x
        top = self.y + self.slope * left + self.rng.uniform(-1.5, 1.5) * self.noise
        box = [[left, top], [left + width, top + self.slope * width],
               [left + width, top + 28 + self.slope * width], [left, top + 28]]
        self.lines.append({'text': text, 'confidence': round(confidence, 4),
                           'box': [[round(v, 1) for v in p] for p in box]})

    # 상품명을 한 조각 또는 분리 조각으로 추가함
    def name(self, text, x=40):
        # 상품명이 두 조각으로 갈라지는 경우를 흉내 냄
        if ' ' in text and self.noise and self.rng.random() < 0.15 * self.noise:
            head, tail = text.split(' ', 1)
            self.fragment(head, x)
            self.fragment(tail, x + text_width(head) + 14)
        else:
            self.fragment(text, x)

    # 다음 행으로 이동함
    def newline(self, gap=40):
        self.y += gap


# 기존 v1 난수 소비 순서와 상품·날짜 생성을 유지함
def build_receipt(rng, index, receipt_format, noise):
    canvas = Canvas(rng, noise)
    year, month, day = 2026, rng.randint(1, 12), rng.randint(1, 28)
    date_text = rng.choice(['{}-{:02d}-{:02d} {:02d}:{:02d}', '{}/{:02d}/{:02d} {:02d}:{:02d}'])
    for text in ['밀핏마트 테스트점', '사업자 000-00-00000 대표 홍길동', '서울시 가상구 예시로 1 TEL 02-000-0000',
                 date_text.format(year, month, day, rng.randint(9, 21), rng.randint(0, 59))]:
        canvas.fragment(text, 40, corrupt=False)
        canvas.newline()
    canvas.fragment(FORMAT_HEADERS[receipt_format], 40, corrupt=False)
    canvas.newline(48)

    truth_items, grand_total = [], 0
    picks = rng.sample(FOOD, rng.randint(4, 9)) + rng.sample(NONFOOD, rng.randint(0, 2))
    rng.shuffle(picks)
    for number, pick in enumerate(picks, 1):
        food = isinstance(pick, tuple)
        label = pick[0] if food else pick
        count = rng.choice([1, 1, 1, 2, 3])
        each = rng.randrange(9, 200) * 100 - rng.choice([0, 20])
        total = each * count
        grand_total += total
        if food:
            _, ingredient, net, unit, _ = pick
            if unit == '?':
                quantity, unit = None, None
            elif net is None:
                quantity, unit = str(count), '개'
            else:
                quantity = format((Decimal(net) * count).normalize(), 'f')
        else:
            ingredient, quantity, unit = '', None, None
        truth_items.append({'productName': label, 'ingredientName': ingredient, 'quantity': quantity,
                            'unit': unit, 'price': str(total), 'food': food})

        prefix = f'{number:03d} ' if receipt_format != 'convenience' else ''
        wrapped = receipt_format != 'convenience' and rng.random() < 0.5
        canvas.name(prefix + label)
        if wrapped:
            canvas.newline(34)
            canvas.fragment(ean13(rng), 60, corrupt=False)
        if receipt_format == 'mart_3col':
            canvas.fragment(money(each), 620, right_align=True)
        canvas.fragment(str(count), 700, right_align=True)
        canvas.fragment(money(total), 860, right_align=True)
        canvas.newline()
        if food and rng.random() < 0.12:
            discount = rng.choice([300, 500, 1000])
            grand_total -= discount
            canvas.fragment('행사할인', 80, corrupt=False)
            canvas.fragment('-' + money(discount), 860, right_align=True, corrupt=False)
            canvas.newline()

    canvas.newline(20)
    for label, value in [('합계', money(grand_total)), ('부가세', money(grand_total // 11)),
                         ('카드번호', '9410-****-****-0000'), ('승인번호', '00000000')]:
        canvas.fragment(label, 40, corrupt=False)
        canvas.fragment(value, 860, right_align=True, corrupt=False)
        canvas.newline()

    tags = [f'noise{noise}'] + (['tilted'] if abs(canvas.slope) > 0.005 else [])
    return {'schema': SCHEMA, 'id': f'synth-{receipt_format}-{index:04d}', 'source': 'synthetic',
            'format': receipt_format, 'reviewed': True, 'tags': tags,
            'ocr': {'engine': 'synthetic', 'lines': canvas.lines},
            'truth': {'purchaseDate': f'{year}-{month:02d}-{day:02d}', 'total': str(grand_total),
                      'items': truth_items}}


# 형식·잡음 수준을 고르게 섞어 결정적으로 생성함
def generate(count, seed=42, noise_levels=(0, 1, 2), date_variants=False):
    formats = sorted(FORMAT_HEADERS)
    receipts = []
    for index in range(count):
        rng = random.Random(seed * 100_003 + index)
        receipts.append(build_receipt(rng, index, formats[index % len(formats)],
                                      noise_levels[(index // len(formats)) % len(noise_levels)]))
    return [with_date_variant(fixture, index) for index, fixture in enumerate(receipts)] if date_variants else receipts


# v1 데이터는 유지하고 별도 ID·태그의 날짜 변형 v2만 생성함
def with_date_variant(fixture, index):
    fixture = copy.deepcopy(fixture)
    kinds = ('iso', 'dot', 'short_year', 'sales_prefix', 'ocr_corruption', 'split_time')
    kind = kinds[index % len(kinds)]
    date = fixture['truth']['purchaseDate']
    line = fixture['ocr']['lines'][3]
    time_text = line['text'].split()[-1]
    line['text'] = {'iso': date, 'dot': date.replace('-', '.'), 'short_year': date[2:],
                    'sales_prefix': '[매출] ' + date, 'ocr_corruption': date.replace('0', 'O', 1),
                    'split_time': date}[kind]
    if kind != 'split_time':
        line['text'] += ' ' + time_text
    else:
        time_line = copy.deepcopy(line)
        time_line['text'] = time_text
        time_line['box'] = [[x, y+36] for x, y in line['box']]
        for following in fixture['ocr']['lines'][4:]:
            following['box'] = [[x, y+40] for x, y in following['box']]
        fixture['ocr']['lines'].insert(4, time_line)
    fixture['id'] = fixture['id'].replace('synth-', 'synth-date-v2-', 1)
    fixture['tags'] += ['generator-v2-dates', 'date-' + kind]
    fixture['ocr']['generatorVersion'] = 'receipt-synth/v2-dates'
    return fixture


# 기본 v1 또는 명시적으로 선택한 날짜 변형 v2를 별도 저장함
def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--count', type=int, default=60)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--date-variants', action='store_true', help='기존 기준선과 다른 날짜 변형 v2 생성')
    args = parser.parse_args()
    if not 1 <= args.count <= 5000:
        parser.error('--count는 1~5000')
    args.out.mkdir(parents=True, exist_ok=True)
    for receipt in generate(args.count, args.seed, date_variants=args.date_variants):
        save_fixture(receipt, args.out / f"{receipt['id']}.json")
    print(f'{args.count}건 생성: {args.out}')


if __name__ == '__main__':
    main()
