"""영수증 원문을 보관하지 않고 상품 행만 보수적으로 구조화함."""
import math
import re
import unicodedata
from datetime import date
from decimal import Decimal

from mealfit_ai.services.label_ingredient_service import extract_label_candidates

VERSION = 'receipt-rules-v6-milk-alias-safe-ppocr3'
EXCLUDED = re.compile(r'합계|합산|총액|결제|승인|카드|현금|거스름|할인|쿠폰|포인트|부가세|과세|면세|취소|반품|회원|전화|사업자|대표|주소|고객|영수증|감사|적립|카카오|네이버|매장|매출|바코드|TOTAL|TAX|CASH|VISA|MASTERCARD', re.I)
NONFOOD = re.compile(r'세제|샴푸|휴지|봉투|수세미|치약|칫솔|건전지|물티슈|키친타올|키친타월|고무장갑|주방세정|욕실용|욕실세정|세정제|비누')
NUMBER = r'\d[\d,]*(?:\.\d+)?'
TRIPLE = re.compile(rf'^(.*?)\s+({NUMBER})\s+({NUMBER})\s+({NUMBER})\s*원?$')
DOUBLE = re.compile(rf'^(.*?)\s+({NUMBER})\s+({NUMBER})\s*원?$')
COUNT = re.compile(rf'(?<![\d.])({NUMBER})\s*(개|팩|봉지|봉|망|모|마리)(?![가-힣])')
WEIGHT = re.compile(rf'(?<![\d.])({NUMBER})\s*(kg|g|ml|mL|L|리터)(?![A-Za-z])', re.I)
DATE = re.compile(r'(?<!\d)(20\d{2})[./-](\d{1,2})[./-](\d{1,2})(?!\d)')
# 행 앞 순번 열(001 P)의 오인식형: 00p, 00BP, O07 p, 이10p, 0110 등. 상품명과 다른 조각일 때만 제거함
ROW_INDEX = re.compile(r'[0Oo이]\s*[0-9OoBDIl]{1,2}\s*[Pp]|0\d{2,3}')
# 바코드 열: 일부 숫자가 문자로 오인식돼도 숫자가 9개 이상인 10~14자리만 인정함
BARCODE = re.compile(r'[\dOoBDgIl?]{10,14}')
# 바코드 막대가 만든 짧은 잡음 조각
BAR_NOISE = re.compile(r'[|!Il:\-]{1,2}|\d|\|\d')


# 같은 위치의 중첩 OCR만 제거하며 다른 위치의 반복 구매는 유지함
def same_fragment(a, b):
    if re.sub(r'\s+', '', a['text']) != re.sub(r'\s+', '', b['text']):
        return False
    left, top = max(a['left'], b['left']), max(a['top'], b['top'])
    right, bottom = min(a['right'], b['right']), min(a['bottom'], b['bottom'])
    intersection = max(0, right-left) * max(0, bottom-top)
    area_a = max(1, (a['right']-a['left'])*(a['bottom']-a['top']))
    area_b = max(1, (b['right']-b['left'])*(b['bottom']-b['top']))
    return intersection / min(area_a, area_b) >= .6


# 한 조각의 낮은 점수가 상품 행 전체를 버리지 않도록 신뢰도를 분리함
def grouped_rows(lines):
    fragments, plain = [], []
    for line in lines[:512]:
        if not isinstance(line, dict):
            continue
        text, score = line.get('text'), line.get('confidence')
        if (not isinstance(text, str) or not text.strip() or len(text) > 256 or isinstance(score, bool)
                or not isinstance(score, (float, int)) or not math.isfinite(score) or not 0 <= score <= 1):
            continue
        text = ' '.join(unicodedata.normalize('NFKC', text).split())
        box = line.get('box')
        if (isinstance(box, list) and len(box) == 4 and all(isinstance(p, list) and len(p) == 2
                and all(not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v) for v in p) for p in box)):
            xs, ys = [p[0] for p in box], [p[1] for p in box]
            fragment = dict(left=min(xs), right=max(xs), top=min(ys), bottom=max(ys), text=text, score=score)
            duplicate = next((i for i, previous in enumerate(fragments) if same_fragment(previous, fragment)), None)
            if duplicate is not None:
                if score > fragments[duplicate]['score']:
                    fragments[duplicate] = fragment
            else:
                fragments.append(fragment)
        else:
            plain.append([dict(text=text, score=score)])
    rows = []
    for fragment in sorted(fragments, key=lambda f: ((f['top']+f['bottom'])/2, f['left'])):
        center = (fragment['top']+fragment['bottom'])/2
        match = next((row for row in reversed(rows) if abs((row[0]['top']+row[0]['bottom'])/2-center)
                      <= min(max(1,row[0]['bottom']-row[0]['top']), max(1,fragment['bottom']-fragment['top']))*.45), None)
        if match is None:
            rows.append([fragment])
        else:
            match.append(fragment)
    result = []
    for row in rows + plain:
        row.sort(key=lambda f: f.get('left', 0))
        if len(row) > 1 and 'left' in row[0] and ROW_INDEX.fullmatch(row[0]['text']) and re.search('[가-힣]', row[1]['text']):
            row = row[1:]
        weights = [max(1,len(f['text'].replace(' ',''))) for f in row]
        confidence = sum(f['score']*weight for f,weight in zip(row,weights))/sum(weights)
        names = [f for f in row if re.search('[가-힣A-Za-z]',f['text'])]
        name_confidence = sum(f['score']*len(f['text']) for f in names)/sum(len(f['text']) for f in names) if names else confidence
        result.append(dict(text=' '.join(f['text'] for f in row), confidence=round(confidence,6),
                           name_confidence=name_confidence, uncertain=any(f['score']<.5 for f in row),
                           fragments=[dict(text=f['text'], score=f['score']) for f in row]))
    return result


# 기존 위치 그룹 함수의 반환 형식을 유지함
def ordered_rows(lines):
    return [(row['text'], row['confidence']) for row in grouped_rows(lines)]


# 체크섬이 맞는 상품 코드 또는 행 앞의 상품 코드만 원문에서 제거함
def strip_product_codes(text):
    text = re.sub(r'^\s*\d{8,14}\s+(?=[가-힣A-Za-z])', '', text)
    # 검증된 코드만 지워 가격 숫자를 상품 코드로 오인하지 않음
    def replace(match):
        digits = match.group()
        total = sum(int(value)*(3 if i%2 == 0 else 1) for i,value in enumerate(reversed(digits[:-1])))
        return ' ' if (total+int(digits[-1]))%10 == 0 else digits
    return re.sub(r'(?<![\d.,])\d{8,14}(?![\d.,])', replace, text)


# 상품 유형을 먼저 판별해 맛·원재료 단어를 재고명으로 오인하지 않음
def receipt_ingredient(product, confidence):
    # 우유맛 과자는 우유 상품과 구분하고 부분 재료명으로 후퇴하지 않음
    if re.search(r'우유\s*맛\s*(?:과자|쿠키|비스킷|캔디|사탕|초콜릿)', product):
        return None
    if re.search(r'라면|신라면|불닭볶음면', product):
        return '라면'
    if re.search(r'딸기\s*(?:맛\s*)?우유', product):
        return '딸기우유'
    # 확인된 브랜드 상품명만 연결하며 끝의 1은 규격·구매 수량으로 추정하지 않음
    if re.fullmatch(r'서울\s*우유(?:\s*1\s*[Ll나니]?)?', product):
        return '우유'
    if re.search(r'우유(?:\s|$)', product):
        flavored = re.search(r'(흰|딸기|초코|바나나)\s*(?:맛\s*)?우유', product)
        return flavored.group(1) + '우유' if flavored else '우유'
    candidates = extract_label_candidates([{'text': product, 'confidence': confidence}])
    return candidates[0]['ingredientName'] if len(candidates) == 1 else None


# 영수증 번호와 과세 구분은 알려진 상품명 앞의 영으로 시작하는 세 자리에서만 분리함
def product_name_parts(raw_product, confidence):
    cleaned = ' '.join(unicodedata.normalize('NFKC', raw_product).split())
    numbered = re.fullmatch(r'0\d{2}[.)]?\s*(?:P\s*)?([가-힣].*)', cleaned)
    if numbered and receipt_ingredient(numbered.group(1), confidence):
        cleaned = numbered.group(1)
    # 수량 없는 단독 g 표시는 번호가 확인된 품목에서만 단위 머리말로 분리함
    if numbered and re.search(r'\s+[gG]$', cleaned):
        cleaned = re.sub(r'\s+[gG]$', '', cleaned)
    return dict(rawProductName=raw_product, cleanedProductName=cleaned,
                ingredientCandidateName=receipt_ingredient(cleaned, confidence))


# 양수·저장 정밀도를 만족하는 수량만 문자열로 반환함
def inventory_number(value):
    if value <= 0 or value > Decimal('999999999.999') or value != value.quantize(Decimal('.001')):
        return None
    return format(value.normalize(), 'f')


# 규격·구매 묶음·금액을 분리하고 확인 가능한 조합만 실제 재고로 환산함
def parse_product(text, confidence, purchase_columns=None):
    if EXCLUDED.search(text) or NONFOOD.search(text) or re.search(r'(?:^|\s)-\s*\d', text) or confidence < .35:
        return None
    verified_table = False
    uncertain_purchase = False
    quantity, unit, price = None, None, None
    purchase, purchase_unit, package = None, None, None
    product = product_name_parts(strip_product_codes(text), confidence)['cleanedProductName']
    product = re.sub(r'^\s*\d{1,3}[.)]?\s+', '', product)
    match = TRIPLE.fullmatch(product)
    if match:
        product, raw_each, raw_count, raw_total = match.groups()
        each, count, total = (Decimal(v.replace(',', '')) for v in (raw_each, raw_count, raw_total))
        if 0 < count <= 999 and each >= 0 and each * count == total:
            verified_table = True
            purchase, price = count, str(total)
        else:
            uncertain_purchase = True
    # 두 열은 수량·금액 머리말이 확인된 경우에만 구매 정보로 받음
    if purchase_columns is not None:
        purchase, price = purchase_columns
        verified_table = True
    elif not verified_table and DOUBLE.fullmatch(product):
        # 머리말 없는 두 숫자는 규격의 구매 배수인지 확인할 수 없어 총량을 보류함
        uncertain_purchase = True
    # 곱셈 표기가 없는 포장 규격은 구매한 묶음 수로 추정하지 않음
    multiply = re.search(rf'[×xX*]\s*({NUMBER})\s*(개|팩|봉지|봉|판|망|모|마리)(?![가-힣])', product)
    if multiply:
        if purchase is not None:
            # 표 수량과 명시된 곱셈의 관계가 불명확해도 품목은 수정 후보로 남김
            uncertain_purchase = True
        else:
            purchase = Decimal(multiply.group(1).replace(',', ''))
            purchase_unit = multiply.group(2)
        product = product[:multiply.start()] + product[multiply.end():]
    package_match = re.search(rf'({NUMBER})\s*(?:개입|구)(?![가-힣])', product)
    if package_match:
        package = Decimal(package_match.group(1).replace(',', ''))
        product = product[:package_match.start()] + product[package_match.end():]
    weights = list(WEIGHT.finditer(product))
    weight = weights[0] if len(weights) == 1 else None
    net_quantity = weight.group(1).replace(',', '') if weight else None
    net_unit = ({'kg': 'kg', 'g': 'g', 'ml': 'mL', 'l': 'L', '리터': 'L'}.get(weight.group(2).lower())) if weight else None
    product = WEIGHT.sub(' ', product)
    counts = list(COUNT.finditer(product))
    if len(counts) == 1:
        count = counts[0]
        if not package_match and not weights:
            # 상품에 적힌 개수와 표의 구매 묶음 수가 모두 명확할 때만 곱함
            explicit_count = Decimal(count.group(1).replace(',', ''))
            quantity = inventory_number(explicit_count * (purchase if purchase is not None else 1))
            unit = count.group(2)
        # "1kg 2팩"처럼 곱셈이 없는 표현은 총중량인지 팩당 중량인지 미확정임
        product = COUNT.sub(' ', product)
    if purchase is not None and not counts and len(weights) <= 1:
        if package is not None and weight is None:
            quantity, unit = inventory_number(package * purchase), '개'
        elif weight and package is None:
            quantity, unit = inventory_number(Decimal(net_quantity) * purchase), net_unit
        elif package is None and not weights:
            # 표의 구매 수량은 재고 단위가 아니므로 개 단위로 임의 환산하지 않음
            quantity, unit = None, None
    elif weight and not counts and not package_match and purchase is None:
        quantity, unit = inventory_number(Decimal(net_quantity)), net_unit
    unresolved_spec = bool(multiply and not (weight or package_match) and re.search(r'\d', product))
    if price is None:
        tail = re.search(rf'\s+({NUMBER})\s*원?$', product)
        if tail and not unresolved_spec:
            price = tail.group(1).replace(',', '')
            product = product[:tail.start()]
    product = ' '.join(product.split())
    if not product or len(product) > 100 or re.search(r'\d{7,}', product):
        return None
    names = product_name_parts(product, confidence)
    product = names['cleanedProductName']
    ingredient = names['ingredientCandidateName']
    if ingredient is None:
        if not verified_table or not re.search(r'[가-힣]{2,}', product):
            return None
        ingredient = ''
    if uncertain_purchase or unresolved_spec or re.search(r'[×xX*]', product) or re.search(r'-\s*\d', product):
        quantity = None
    if quantity is not None:
        quantity = inventory_number(Decimal(quantity))
    if quantity is None:
        unit = None
    return {'productName': product, 'ingredientName': ingredient,
            'quantity': quantity, 'unit': unit, 'netQuantity': inventory_number(Decimal(net_quantity)) if net_quantity else None, 'netUnit': net_unit,
            'packageCount': inventory_number(package) if package is not None else None,
            'purchaseQuantity': inventory_number(purchase) if purchase is not None else None,
            'purchaseUnit': purchase_unit, 'quantityStatus': 'PROPOSED' if quantity else 'UNCERTAIN',
            'price': price, 'textConfidence': confidence,
            'parsingStatus': 'CHECK_REQUIRED', 'requiresConfirmation': True, 'mappingStatus': 'UNMAPPED'}


# 개인정보·비식품·제목·숫자 전용 행은 후보와 구분해 집계함
def row_reason(text, confidence):
    if EXCLUDED.search(text) or re.search(r'\d{2,4}[-)]\d{3,4}-\d{4}|@', text):
        return 'excluded_private_or_financial'
    if NONFOOD.search(text):
        return 'excluded_nonfood'
    if DATE.search(text) or re.fullmatch(r'(?:상품명|품명|단가|수량|금액|\s)+',text):
        return 'excluded_header_or_date'
    if confidence < .35:
        return 'excluded_low_confidence'
    if re.fullmatch(r'\d{8,14}',text):
        return 'excluded_barcode_only'
    return None


# 코드·단가·수량·금액 열만 해석하고 수량 문자 보정은 반드시 확인 대상으로 남김
def numeric_columns(text):
    parts=text.split()
    if not 1<=len(parts)<=4:
        return None
    uncertain=False
    if len(parts)>=3 and re.fullmatch(r'\*?\d{5,14}[\]\)]?',parts[0]):
        proper=False
        if len(parts)==3:
            try:
                numbers=[Decimal(p.replace(',','')) for p in parts]
                proper=numbers[0]*numbers[1]==numbers[2]
            except Exception:
                pass
        if len(parts)==4 or (not proper and re.fullmatch(r'\d{1,3}',parts[-1])):
            parts=parts[1:]
    values=[]
    for index,part in enumerate(parts):
        if len(parts)==3 and index==1 and part in ('I','l','|','!',':'):
            values.append('1')
            uncertain=True
            continue
        # 숫자 사이의 쉼표 오인식만 제한적으로 복원함
        if re.fullmatch(r'\d{1,3}[%]\d{3}',part):
            part=part.replace('%',',')
            uncertain=True
        if not re.fullmatch(NUMBER,part):
            return None
        values.append(part)
    return values,uncertain


# 바코드로 시작하는 두 줄 표의 숫자 행에서 단가·수량·금액을 검산해 구매 수량을 얻음
# 바코드 막대 잡음은 무시하고, 수량 칸을 못 읽었으면 신뢰도 높은 단가×n=금액이 정확히 맞을 때만 n을 사용함
def table_numbers(fragments):
    tokens = [(part, fragment['score']) for fragment in fragments for part in fragment['text'].split()]
    if not tokens or not BARCODE.fullmatch(tokens[0][0]) or sum(c.isdigit() for c in tokens[0][0]) < 9:
        return None
    tokens = tokens[1:]
    if not 2 <= len(tokens) <= 6:
        return None

    def number(token):
        text, score = token
        text = re.sub(r'^(\d{1,3})%(\d{3})$', r'\1,\2', text)
        return Decimal(text.replace(',', '')) if score >= .5 and re.fullmatch(NUMBER, text) else None

    total = number(tokens[-1])
    if len(tokens) < 3 or total is None or total <= 0 or total > Decimal('999999999999'):
        return None
    each, count = number(tokens[-3]), number(tokens[-2])
    if each is None or each <= 0 or not all(BAR_NOISE.fullmatch(text) for text, _ in tokens[:-3]):
        return None
    if count is not None:
        if count == count.to_integral_value() and 0 < count <= 99 and each*count == total:
            return count, str(total)
        return None
    ratio = total/each
    if len(tokens[-2][0]) <= 2 and ratio == ratio.to_integral_value() and 1 <= ratio <= 20:
        return ratio, str(total)
    return None


# 여러 줄 수량 표는 검산 가능한 인접 행에만 연결하고 할인은 결합하지 않음
def parse_receipt(lines, diagnostics=None):
    if not isinstance(lines, list) or len(lines)>512:
        raise ValueError('문자 인식 결과 형식 오류')
    rows = grouped_rows(lines)
    stats = dict(fragments=len(lines),rows=len(rows),excluded_private_or_financial=0,
                 excluded_nonfood=0,excluded_low_confidence=0,excluded_header_or_date=0,
                 excluded_barcode_only=0,unmatched_rows=0,product_candidates=0,partial_confidence=0)
    items, dates, pending = [], set(), None
    two_column_header = False
    table_header = False

    # 0.35 이상은 수정 후보로 보존하되 0.5 미만은 이름·수량 자동 제안을 보류함
    def append(text, confidence, uncertain=False, name_confidence=1, purchase_columns=None):
        item = parse_product(text, confidence, purchase_columns) if confidence>=.35 else None
        if not item:
            return False
        item['textConfidence'] = confidence
        if uncertain or confidence < .5:
            item.update(quantity=None,unit=None,quantityStatus='UNCERTAIN')
            stats['partial_confidence'] += 1
        if name_confidence<.5 or confidence<.5:
            item['ingredientName'] = ''
        if len(items)<50:
            items.append(item)
        return True

    # 다음 상품을 만나면 이전 미완성 행의 확인 가능한 정보만 보존함
    def flush():
        nonlocal pending
        if pending:
            numbers = pending['numbers']
            suffix = ' '+' '.join(numbers) if len(numbers) in (1,3) else ''
            purchase_columns = pending.get('purchase_columns')
            uncertain = pending['uncertain']
            if pending['table_header'] and not numbers and purchase_columns is None:
                # 표에서 숫자 행을 읽지 못했을 때 포장 중량을 구매 총량으로 확정하지 않음
                uncertain = True
            if len(numbers) == 2:
                count, total = (Decimal(number.replace(',', '')) for number in numbers)
                if pending['two_column_header'] and count == count.to_integral_value() and 0 < count <= 999 and 0 <= total <= Decimal('999999999999'):
                    purchase_columns = (count, str(total))
                else:
                    uncertain = True
            append(pending['text']+suffix,pending['confidence'],uncertain,pending['name_confidence'],purchase_columns)
        pending = None

    for row in rows:
        text, confidence = row['text'], row['confidence']
        for match in DATE.finditer(text):
            try:
                dates.add(date(*map(int,match.groups())).isoformat())
            except ValueError:
                pass
        if re.fullmatch(r'(?:상품명|품명|단가|수량|금액|\s)+', text) and '수량' in text and '금액' in text:
            flush()
            two_column_header = bool(re.fullmatch(r'(?:상품명|품명)?\s*수량\s*금액', text)) and confidence >= .5
            table_header = confidence >= .5
        reason = row_reason(text,confidence)
        if reason:
            stats[reason] += 1
            if reason!='excluded_barcode_only':
                flush()
            continue
        numeric=numeric_columns(text)
        table = table_numbers(row['fragments']) if numeric is None and pending and pending['table_header'] and not pending['numbers'] else None
        if table is not None:
            # 이름 행의 신뢰도만 유지하고 숫자 행의 바코드 막대 잡음은 불확실성에 넣지 않음
            pending['purchase_columns'] = table
            flush()
            continue
        if numeric is None and pending and all(BAR_NOISE.fullmatch(part) for part in text.split()):
            # 이름 행과 숫자 행 사이의 바코드 막대 잡음 행은 품목을 끊지 않음
            stats['unmatched_rows'] += 1
            continue
        if numeric is not None:
            if pending:
                pending['numbers'] += numeric[0]
                pending['confidence'] = min(pending['confidence'],confidence)
                pending['uncertain'] |= row['uncertain'] or numeric[1]
                if len(pending['numbers'])>=3:
                    flush()
            else:
                stats['unmatched_rows'] += 1
            continue
        # 명시된 원산지·맛의 줄바꿈만 결합하며 서로 다른 두 상품은 합치지 않음
        if pending and not pending['numbers'] and (re.fullmatch(r'(?:국내산|국산|수입산)',pending['text'])
                or re.fullmatch(r'[가-힣]{1,8}맛',text)):
            pending['text'] += ' '+text
            pending['confidence'] = min(pending['confidence'],confidence)
            pending['uncertain'] |= row['uncertain']
            continue
        flush()
        cleaned = strip_product_codes(text)
        if re.search('[가-힣A-Za-z]',cleaned) and len(cleaned)<=100:
            stats['product_candidates'] += 1
            if TRIPLE.fullmatch(cleaned):
                if not append(text,confidence,row['uncertain'],row['name_confidence']):
                    stats['unmatched_rows'] += 1
            else:
                double = DOUBLE.fullmatch(cleaned) if two_column_header else None
                if double:
                    product, count, total = double.groups()
                    count, total = Decimal(count.replace(',', '')), Decimal(total.replace(',', ''))
                    if count == count.to_integral_value() and 0 < count <= 999 and 0 <= total <= Decimal('999999999999'):
                        if not append(product,confidence,row['uncertain'],row['name_confidence'],(count,str(total))):
                            stats['unmatched_rows'] += 1
                        continue
                pending = dict(row,numbers=[],two_column_header=two_column_header,table_header=table_header)
        else:
            stats['unmatched_rows'] += 1
        if len(items)>=50:
            break
    flush()
    stats['items'] = len(items)
    if diagnostics is not None:
        diagnostics.update(stats)
    return dict(modelVersion=VERSION,status='SUCCESS' if items else 'NO_ITEMS' if rows else 'NO_TEXT',
                purchaseDate=next(iter(dates)) if len(dates)==1 else None,items=items,
                warnings=['추출된 상품·수량·단위·소비기한을 확인해 주세요. 미확인 품목과 누락 품목은 직접 수정·추가해야 합니다.'])
