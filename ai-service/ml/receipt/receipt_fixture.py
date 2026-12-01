"""영수증 평가 데이터(OCR 결과 + 정답) 형식을 읽고 검사함.

형식 설명은 docs/receipt-eval-dataset.md를 따른다. 원본 이미지는 이 형식에 넣지 않는다.
"""
import json
import math
import re
import unicodedata
from datetime import date as calendar_date
from decimal import Decimal, InvalidOperation
from pathlib import Path

SCHEMA = 'mealfit-receipt-eval/v1'
SOURCES = {'synthetic', 'team_real', 'public'}
FORMATS = {'mart_3col', 'mart_2col', 'convenience', 'other'}
UNITS = {'g', 'kg', 'mL', 'L', '개', '팩', '봉', '봉지', '망', '모', '마리', '판'}
DATE = re.compile(r'^20\d{2}-\d{2}-\d{2}$')


class FixtureError(ValueError):
    pass


# 비교용 이름: 폭·공백·대소문자만 통일함
def normalize_name(value):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', value or '')).lower()


# 문자열 숫자를 Decimal로 바꾸고 형식이 틀리면 None을 반환함
def to_decimal(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        number = Decimal(str(value).replace(',', ''))
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


# 선택 좌표의 숫자 형식을 검사함
def _check_box(box, where):
    if box is None:
        return
    if (not isinstance(box, list) or len(box) != 4
            or any(not isinstance(p, list) or len(p) != 2
                   or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in p)
                   for p in box)):
        raise FixtureError(f'{where}: box는 [[x,y]×4] 형식이어야 함')


# 선택 수량·금액의 문자열 숫자 형식을 검사함
def _check_amount(value, where, allow_null=True):
    if value is None and allow_null:
        return
    if not isinstance(value, str) or to_decimal(value) is None or to_decimal(value) < 0:
        raise FixtureError(f'{where}: 0 이상 숫자 문자열이어야 함')


# 평가 데이터 한 건의 필수 필드와 값 범위를 검사함
def validate_fixture(data, where='fixture'):
    if not isinstance(data, dict) or data.get('schema') != SCHEMA:
        raise FixtureError(f'{where}: schema가 {SCHEMA}가 아님')
    if not isinstance(data.get('id'), str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,80}', data['id']):
        raise FixtureError(f'{where}: id는 영문·숫자·_.- 80자 이하')
    if data.get('source') not in SOURCES:
        raise FixtureError(f'{where}: source는 {sorted(SOURCES)} 중 하나')
    if data.get('format') not in FORMATS:
        raise FixtureError(f'{where}: format은 {sorted(FORMATS)} 중 하나')
    if not isinstance(data.get('reviewed'), bool):
        raise FixtureError(f'{where}: reviewed(개인정보 검토 여부)는 true/false')
    tags = data.get('tags', [])
    if not isinstance(tags, list) or any(not isinstance(t, str) for t in tags):
        raise FixtureError(f'{where}: tags는 문자열 목록')
    ocr = data.get('ocr')
    if not isinstance(ocr, dict) or not isinstance(ocr.get('lines'), list) or len(ocr['lines']) > 2048:
        raise FixtureError(f'{where}: ocr.lines 목록이 필요함')
    for index, line in enumerate(ocr['lines']):
        at = f'{where}: ocr.lines[{index}]'
        if not isinstance(line, dict) or not isinstance(line.get('text'), str):
            raise FixtureError(f'{at}: text가 필요함')
        score = line.get('confidence')
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= 1:
            raise FixtureError(f'{at}: confidence는 0~1')
        _check_box(line.get('box'), at)
    truth = data.get('truth')
    if not isinstance(truth, dict) or not isinstance(truth.get('items'), list):
        raise FixtureError(f'{where}: truth.items 목록이 필요함')
    date = truth.get('purchaseDate')
    if date is not None and (not isinstance(date, str) or not DATE.match(date)):
        raise FixtureError(f'{where}: truth.purchaseDate는 YYYY-MM-DD 또는 null')
    if date is not None:
        try:
            calendar_date.fromisoformat(date)
        except ValueError:
            raise FixtureError(f'{where}: truth.purchaseDate는 유효한 날짜여야 함') from None
    _check_amount(truth.get('total'), f'{where}: truth.total')
    for index, item in enumerate(truth['items']):
        at = f'{where}: truth.items[{index}]'
        if not isinstance(item, dict) or not isinstance(item.get('productName'), str) or not item['productName'].strip():
            raise FixtureError(f'{at}: productName이 필요함')
        if not isinstance(item.get('food'), bool):
            raise FixtureError(f'{at}: food는 true/false')
        if item['food'] and 'ingredientName' not in item:
            raise FixtureError(f'{at}: 식품 정답의 ingredientName이 필요함(사전에 없으면 "")')
        if not isinstance(item.get('ingredientName', ''), str):
            raise FixtureError(f'{at}: ingredientName은 문자열(사전에 없으면 "")')
        quantity, unit = item.get('quantity'), item.get('unit')
        if (quantity is None) != (unit is None):
            raise FixtureError(f'{at}: quantity와 unit은 둘 다 있거나 둘 다 null')
        if quantity is not None:
            _check_amount(quantity, f'{at}.quantity', allow_null=False)
            if unit not in UNITS:
                raise FixtureError(f'{at}: unit은 {sorted(UNITS)} 중 하나')
        _check_amount(item.get('price'), f'{at}.price')
    return data


# 폴더(하위 포함)의 *.json 평가 데이터를 이름순으로 읽음
def load_fixtures(directory, include_unreviewed=False):
    fixtures, skipped, seen = [], [], {}
    for path in sorted(Path(directory).rglob('*.json')):
        try:
            raw = json.loads(path.read_text(encoding='utf-8'))
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            location = f'행 {error.lineno}, 열 {error.colno}' if isinstance(error, json.JSONDecodeError) else 'UTF-8 인코딩'
            raise FixtureError(f'{path}: JSON 읽기 오류 ({location})') from None
        data = validate_fixture(raw, str(path))
        if data['id'] in seen:
            raise FixtureError(f"id 중복: {data['id']} ({seen[data['id']]} / {path})")
        seen[data['id']] = path
        if data['source'] == 'team_real' and not data['reviewed'] and not include_unreviewed:
            skipped.append(data['id'])
            continue
        fixtures.append(data)
    return fixtures, skipped


# 평가 데이터를 UTF-8 JSON으로 저장함
def save_fixture(data, path):
    validate_fixture(data, str(path))
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
