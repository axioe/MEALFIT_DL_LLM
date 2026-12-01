"""팀이 직접 모은 실제 영수증 사진에서 평가 데이터 초안(OCR 결과 + 빈 정답)을 만든다.

- 사진은 메모리에서만 읽고 저장하지 않는다. 결과 JSON에는 OCR 텍스트·좌표만 들어간다.
- 카드·승인·전화·사업자·주소 같은 줄과 긴 숫자는 자동으로 가리지만 완벽하지 않다.
  사람이 JSON을 열어 확인한 뒤 "reviewed": true로 바꿔야 평가에 들어간다.
- 결과는 저장소 밖(예: D:/MealFit_receipt_eval/team_real)에만 저장한다.
- OCR 환경(requirements-ocr.txt)과 로컬 모델 폴더가 필요하다:

    $env:MEALFIT_OCR_DET_DIR='D:\\MealFit_ocr_models\\ppocr_v3\\det'
    $env:MEALFIT_OCR_REC_DIR='D:\\MealFit_ocr_models\\ppocr_v3\\rec'
    D:\\MealFit_ocr_env\\Scripts\\python.exe ml/receipt/receipt_capture.py 사진.jpg --id real-emart-0001 --format mart_3col --out D:/MealFit_receipt_eval/team_real
"""
import argparse
from datetime import datetime
from importlib.metadata import PackageNotFoundError, version
import re
import sys
from pathlib import Path

from receipt_fixture import FORMATS, SCHEMA, save_fixture

SENSITIVE_LINE = re.compile(r'(카드|승인|회원|전화|(?<![A-Za-z])TEL(?![A-Za-z])|사업자|대표|주소|고객|적립|포인트|가맹|단말|(?<![A-Za-z])POS(?![A-Za-z])|거래번호)', re.I)
# 공백은 넣지 않음: 바코드와 옆 가격 열이 한 덩어리로 묶여 가격까지 가려지는 것을 막음
LONG_DIGITS = re.compile(r'\d[\d\-*/.]{6,}\d')
CARD_SPACED = re.compile(r'\b[\d*]{4}(?: [\d*]{4}){3}\b')
DATE_LINE = re.compile(r'(?:(?:구매일시?|거래일시?|일시|일자|\[매출\])\s*[:：]?\s*)?'
                       r'((?:20\d{2}|\d{2})([-./])\d{2}\2\d{2})(?:\s+(\d{2}:\d{2}(?::\d{2})?))?')
ADDRESS = re.compile(r'(?:[가-힣]+(?:시|도|구|군)\s+)+(?:[가-힣0-9]+(?:로|길|동)\s*)+\d+(?:-\d+)?')
STORE = re.compile(r'[가-힣A-Za-z0-9· ]+(?:마트|슈퍼|편의점|백화점)(?:\s*[가-힣0-9]+점)?')
MAX_SIDE = 1280


# 상품 바코드(GTIN 체크섬이 맞는 8~14자리)는 개인정보가 아니라 파서 평가에 필요하므로 남김
def is_product_code(digits):
    if not re.fullmatch(r'\d{8,14}', digits):
        return False
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(digits[:-1])))
    return (total + int(digits[-1])) % 10 == 0


# 민감한 줄은 머리말만 남기고, 그 밖의 긴 숫자열은 #으로 가림
def mask_text(text):
    keyword = SENSITIVE_LINE.search(text)
    if keyword:
        return keyword.group(1) + ' [MASKED]'
    if ADDRESS.search(text):
        return '[ADDRESS MASKED]'
    if STORE.fullmatch(text.strip()):
        return '[STORE MASKED]'
    # 날짜처럼 보이는 번호 전체를 허용하지 않고 독립된 유효 일시만 보존함
    date = DATE_LINE.fullmatch(text.strip())
    if date:
        stamp = date.group(1).replace('.', '-').replace('/', '-')
        if len(stamp) == 8:
            stamp = '20' + stamp
        try:
            datetime.strptime(stamp + (' ' + date.group(3) if date.group(3) else ''),
                              '%Y-%m-%d' + (' %H:%M:%S' if date.group(3) and date.group(3).count(':') == 2 else ' %H:%M' if date.group(3) else ''))
            return text
        except ValueError:
            pass
    text = CARD_SPACED.sub(lambda m: re.sub(r'\d', '#', m.group()), text)
    # 체크섬만 맞는 개인 번호를 바코드로 오인하지 않도록 상품 열 문맥도 요구함
    barcode_row = re.fullmatch(r'\d{8,14}\s+[\d,]+\s+\d+\s+[\d,]+', text.strip())
    return LONG_DIGITS.sub(lambda m: m.group() if barcode_row and is_product_code(m.group())
                          else re.sub(r'\d', '#', m.group()), text)


# 수집 도구의 기존 폭 제한·EXIF 처리를 적용하며 서비스와 동일하다고 간주하지 않음
def load_image(path):
    from PIL import Image, ImageOps
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source).convert('RGB')
    factor = min(1, MAX_SIDE / image.width)
    if factor < 1:
        image = image.resize((int(image.width * factor), int(image.height * factor)), Image.Resampling.LANCZOS)
    return image


# 현재 작업 폴더의 OCR 엔진으로 읽은 뒤 저장 전에 각 조각을 마스킹함
def run_ocr(image):
    import numpy as np
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from mealfit_ai.services.label_ocr_worker import load_engine

    engine = load_engine()
    pixels = np.asarray(image)[:, :, ::-1].copy()
    lines = []
    for result in engine.predict(input=pixels):
        boxes = result.get('rec_polys', [])
        for index, (text, score) in enumerate(zip(result.get('rec_texts', []), result.get('rec_scores', []))):
            if not isinstance(text, str) or not text.strip():
                continue
            line = {'text': mask_text(text[:256]), 'confidence': round(float(score), 4)}
            if index < len(boxes):
                line['box'] = [[round(float(x), 1), round(float(y), 1)] for x, y in boxes[index]]
            lines.append(line)
    return lines


# 실제 설치 버전과 전처리 차이를 원문 없이 기록함
def capture_metadata():
    packages = {}
    for name in ('paddleocr', 'paddlepaddle', 'paddlex', 'Pillow', 'numpy'):
        try:
            packages[name] = version(name)
        except PackageNotFoundError:
            packages[name] = None
    return {'packages': packages, 'preprocessing': {'version': 'capture-width-only-v1', 'exifTranspose': True,
            'maxWidth': MAX_SIDE, 'smallImageUpscale': False, 'receiptTiles': False, 'coordinateSpace': 'resized-image'}}


# 개인정보 미검토 상태의 초안만 저장소 밖에 저장함
def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('image', type=Path)
    parser.add_argument('--id', required=True, help='예: real-emart-0001')
    parser.add_argument('--format', choices=sorted(FORMATS), default='other')
    parser.add_argument('--tags', default='', help='쉼표 구분. 예: tilted,dim,crumpled')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    repository = Path(__file__).resolve().parents[3]
    if args.out.resolve().is_relative_to(repository):
        parser.error('실제 영수증 데이터는 저장소 밖에 저장해야 함')
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / f'{args.id}.json'
    if target.exists():
        parser.error(f'이미 있음: {target}')
    lines = run_ocr(load_image(args.image))
    fixture = {'schema': SCHEMA, 'id': args.id, 'source': 'team_real', 'format': args.format,
               'reviewed': False, 'tags': [t.strip() for t in args.tags.split(',') if t.strip()],
               'ocr': {'engine': 'PP-OCRv3_mobile_det+korean_PP-OCRv3_mobile_rec', 'lines': lines, **capture_metadata()},
               'truth': {'purchaseDate': None, 'total': None, 'items': []}}
    save_fixture(fixture, target)
    print(f'OCR {len(lines)}줄 저장: {target}')
    print('다음: JSON을 열어 가려지지 않은 개인정보가 없는지 확인하고 truth를 채운 뒤 reviewed를 true로 바꾸세요.')


if __name__ == '__main__':
    main()
