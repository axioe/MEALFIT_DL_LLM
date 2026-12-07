# 영수증 인식 평가 데이터와 개선 설계

영수증 파서를 "영수증 한 장 보고 규칙 추가" 방식으로 고치면 다른 영수증이 깨진다.
같은 평가 데이터로 매번 점수를 재고, 점수가 오를 때만 변경을 받아들인다.

- 코드: `ai-service/ml/receipt/` (평가·실험 전용. 서비스 코드는 이 폴더를 import하지 않음)
- 테스트: `ai-service/tests/test_receipt_eval.py`
- 의존성: 표준 라이브러리만 사용. `receipt_capture.py`만 OCR 환경(`requirements-ocr.txt`)과 Pillow·numpy 필요

## 1. 데이터 종류와 저장 위치

| source | 내용 | 저장 위치 | 저장소 커밋 |
|---|---|---|---|
| `synthetic` | `receipt_synth.py`가 만든 합성 영수증. 정답 자동 생성, 매장·카드 정보는 가짜 | 필요할 때 재생성 (시드 고정) | 하지 않음 (스크립트만) |
| `team_real` | 팀원이 동의하고 직접 모은 실제 영수증의 OCR 결과 | 저장소 밖 `D:\MealFit_receipt_eval\team_real\` + 팀 Drive | 하지 않음 |
| `public` | 외부 공개 데이터 (라이선스 확인 후) | 저장소 밖 | 하지 않음 |

- 원본 사진은 평가 데이터에 넣지 않는다. OCR 텍스트·좌표·정답만 저장한다.
- 서비스로 들어온 사용자 영수증은 쓰지 않는다 (D16).
- 외부 데이터를 쓰면 출처·라이선스를 이 문서 7장에 적는다.

## 2. JSON 형식 (`mealfit-receipt-eval/v1`)

영수증 한 장 = JSON 파일 하나. 파일 이름은 `{id}.json`.

```json
{
  "schema": "mealfit-receipt-eval/v1",
  "id": "real-emart-0001",
  "source": "team_real",
  "format": "mart_3col",
  "reviewed": true,
  "tags": ["tilted", "dim"],
  "ocr": {
    "engine": "PP-OCRv3_mobile_det+korean_PP-OCRv3_mobile_rec",
    "lines": [
      {"text": "001 국산양파 1.5kg망", "confidence": 0.97,
       "box": [[40, 300], [298, 300], [298, 328], [40, 328]]},
      {"text": "3,980", "confidence": 0.99, "box": [[555, 300], [620, 300], [620, 328], [555, 328]]}
    ]
  },
  "truth": {
    "purchaseDate": "2026-11-30",
    "total": "23450",
    "items": [
      {"productName": "국산양파 1.5kg망", "ingredientName": "양파",
       "quantity": "1.5", "unit": "kg", "price": "3980", "food": true},
      {"productName": "신라면 5입", "ingredientName": "",
       "quantity": null, "unit": null, "price": "4480", "food": true},
      {"productName": "주방세제 1.2L", "ingredientName": "",
       "quantity": null, "unit": null, "price": "5900", "food": false}
    ]
  }
}
```

| 필드 | 규칙 |
|---|---|
| `id` | 영문·숫자·`_.-`, 80자 이하, 전체에서 유일 |
| `format` | `mart_3col`(상품명 단가 수량 금액), `mart_2col`(상품명 수량 금액), `convenience`(한 줄에 이름·수량·금액), `other` |
| `reviewed` | 사람이 개인정보가 남아 있지 않은지 확인했으면 `true`. `team_real`은 `false`면 평가에서 빠짐 |
| `tags` | 촬영 조건 등 자유 태그. 태그별 점수가 따로 나옴. 권장: `tilted`, `crumpled`, `dim`, `long`, `faded` |
| `ocr.lines` | OCR 조각. `box`는 네 꼭짓점 `[[x,y]×4]`(없으면 생략) |
| 숫자 | 수량·금액은 모두 **문자열**(`"1.5"`, `"3980"`). 쉼표 없이 |

### 정답(`truth`) 작성 규칙

1. **품목은 영수증에 찍힌 모든 상품 줄**을 적는다. 식품이 아니면 `food: false` (파서가 제안하면 감점).
2. `productName`: 영수증 표기에서 상품 번호·바코드만 뺀 이름. OCR 오인식이 아니라 **실제 인쇄된 글자** 기준.
3. `ingredientName`: 이 상품을 등록할 **표준 식재료명**. 표준 사전에 없으면 `""` (예: 라면, 햇반).
4. `quantity`/`unit`: 냉장고에 들어갈 **총량**. 영수증 글자만으로 정할 수 있을 때만 적고, 아니면 둘 다 `null`.
   - 규격 × 구매 수량: `두부 300g` 2개 → `"600"`, `"g"`
   - 규격이 없으면 구매 수량: `애호박` 1개 → `"1"`, `"개"`
   - `30구` → `"30"`, `"개"` / `3입` → `"3"`, `"개"` / `1단`, `1송이`처럼 단위가 애매하면 `null`
   - 단위: `g kg mL L 개 팩 봉 봉지 망 모 마리 판`
5. `price`: 그 줄의 금액(단가×수량, 할인 전). `total`: 영수증 합계(할인 후).
6. 할인·쿠폰·봉투값 줄은 품목으로 적지 않는다.

## 3. 지표

| 지표 | 정의 | 의미 |
|---|---|---|
| `item_recall` | 맞힌 식품 수 / 정답 식품 수 | 품목을 얼마나 빠뜨리지 않는가 |
| `item_precision` | 맞힌 식품 수 / 예측 품목 수 | 쓸데없는 품목(비식품·노이즈)을 얼마나 안 내는가 |
| `ingredient_accuracy` | 표준명이 맞은 수 / 표준명이 있는 정답 수 (연결된 품목만) | 재료명 매핑 정확도 |
| `unexpected_mapping` | 정답 표준명이 `""`인데 이름을 낸 수 | 사전에 없는 상품을 엉뚱하게 연결한 수 |
| `quantity_accuracy` | 수량·단위가 맞은 수 / 정답 수량이 있는 수. g↔kg, mL↔L 환산 허용 | 수량 정확도 |
| `quantity_proposed_wrong` | 수량을 제안했는데 틀린 수 | **안전 지표**. 틀린 제안은 비워 두는 것보다 나쁨 |
| `price_accuracy`, `date_accuracy` | 금액·구매일 일치율 | |
| `receipt_perfect_rate` | 빠짐·오답·불필요 품목이 하나도 없는 영수증 비율 | 사용자가 고칠 게 없는 비율 |

예측 품목과 정답은 상품명 유사도(difflib, 0.6 이상) 또는 표준명 일치로 1:1 연결한다.
결과는 전체·형식별·출처별·태그별로 나오고, `--out`으로 영수증별 오류 목록을 저장한다.

## 4. 사용법

```powershell
cd ai-service

# 1) 합성 데이터 60건 생성 (같은 시드 = 같은 데이터)
python ml/receipt/receipt_synth.py --out D:\MealFit_receipt_eval\synthetic --count 60 --seed 42

# 2) 실제 영수증 → 평가 데이터 초안 (OCR 환경 필요, 사진은 저장하지 않음)
$env:MEALFIT_OCR_DET_DIR='D:\MealFit_ocr_models\ppocr_v3\det'
$env:MEALFIT_OCR_REC_DIR='D:\MealFit_ocr_models\ppocr_v3\rec'
D:\MealFit_ocr_env\Scripts\python.exe ml/receipt/receipt_capture.py 사진.jpg --id real-emart-0001 --format mart_3col --tags tilted --out D:\MealFit_receipt_eval\team_real
#    → JSON을 열어 남은 개인정보 확인, truth 작성, reviewed를 true로

# 3) 채점 (현재 체크아웃된 브랜치의 receipt_parser를 사용)
#    보고서는 평가 데이터 폴더 밖에 저장 (안에 두면 다음 실행 때 데이터로 읽혀 거부됨)
python ml/receipt/receipt_eval.py D:\MealFit_receipt_eval --out D:\MealFit_receipt_reports\report.json
```

`receipt_capture.py`는 카드·승인·전화·사업자·주소·회원 같은 줄을 `머리말 [MASKED]`로 바꾸고,
체크섬이 맞는 상품 바코드를 뺀 8자리 이상 숫자를 `#`으로 가린다. 자동 가림은 완벽하지 않으므로
사람이 확인하기 전에는 `reviewed: false`로 저장되고 평가에서 빠진다.

## 5. 현재 기준점 (develop 파서, 합성 60건, seed 42)

2026-12-01, `receipt-rules-v2-ppocr3` 기준. 합성 데이터라 실제 영수증 점수와 다르다. **변경 전후 비교용**이다.

| 지표 | 전체 | mart_3col | mart_2col | convenience |
|---|---|---|---|---|
| item_recall | 0.749 | 0.824 | 0.705 | 0.706 |
| item_precision | 0.971 | | | |
| ingredient_accuracy | 0.965 | | | |
| quantity_accuracy | 0.423 | 0.543 | 0.383 | 0.292 |
| quantity_proposed_wrong | 70건 | | | |
| price_accuracy | 0.589 | | | |
| receipt_perfect_rate | 0.0 | | | |

주요 실패 (오류 유형별 건수: missed 101, quantity 149, ingredient 10, nonfood_proposed 5):
- `햇감자`, `깐마늘`, `배추김치`, `대란 30구`처럼 재료명 앞에 다른 글자가 붙으면 사전에 안 걸려 품목이 빠짐
- 2열(`수량 금액`)·편의점 형식에서 구매 수량을 몰라 `두부 300g` ×2를 300g으로 제안 (틀린 제안)
- 상품명에 수량 숫자가 남음 (`브로콜리 2`)

## 6. 이후 설계 (우선순위 순)

각 단계는 위 평가 데이터의 점수가 오를 때만 반영한다. 서비스 코드 변경은 각각 별도 PR로 한다.

### 단계 1. 평가 데이터 확보 (지금)
- 팀원별 실제 영수증 10장 → `team_real` 40~50장. 대형마트 3~4곳, 편의점, 동네 마트, 정육점 섞기.
- 정답 작성은 2명이 교차 확인. 애매한 사례는 이 문서 2장 규칙에 추가.
- 실제 데이터 기준점을 이 문서 5장에 추가.

### 단계 2. 입력 품질 (ai-service `services/`)
- 영수증 영역 찾기 + 원근 보정(OpenCV 외곽선 → perspective warp) + 기울기 보정.
- 검출·인식을 PP-OCRv5로 바꾼 버전과 v3를 같은 사진으로 비교(정확도·시간). 좋으면 교체하고 보조 워커는 제거.
- 평가: `receipt_capture.py`에 OCR 설정 옵션을 추가해 같은 사진을 설정별로 뽑아 비교.

### 단계 3. 줄 정규식 → 표 해석 (`receipt_parser.py`)
- 숫자 조각의 오른쪽 끝 x좌표를 묶어 단가·수량·금액 열 위치를 찾고 조각을 열에 배정.
- 줄 묶기 전에 기울기를 추정해 보정.
- 헤더로 형식(3열·2열·편의점)을 판별해 형식별 해석.
- 검산을 신뢰도로 사용: 단가×수량=금액, Σ금액−할인=합계. 합계가 안 맞으면 "누락 가능" 경고.

### 단계 4. 상품명 → 표준 재료명
1. 실제 영수증 표기로 별칭 사전 확장 (`햇양파`, `깐마늘`, `대란`, `배추김치`).
2. 접두어 허용 매칭: `햇·깐·국산·친환경` + 재료명.
3. 자모 단위 편집 거리로 OCR 오타 허용 (`갑자`→`감자`), 후보가 하나일 때만.
4. bge-m3 임베딩 유사도로 후보 찾기.
5. 자체 LLM(`clients/ollama_client.py`)에 정제된 상품명과 표준 목록만 주고 "목록 중 하나 또는 없음"을 받음. Spring이 목록에 있는지 다시 검증. 개인정보는 보내지 않음.

### 단계 5. 수량·단위
- OCR 혼동 표(`g→9`, `kg→k9`, `l→1`, `,→.`)를 일반 규칙으로 처리하되 검산이 맞을 때만 수량 제안.
- `30구`, `3입`, `x2`, `1.5kg망` 표기 사례를 평가 데이터로 고정.

### 단계 6. 처리 방식 (PL 상의 필요)
- 동기 8초 제한 → 비동기 작업(업로드 → 작업 ID → 상태 조회)으로 바꿔 무거운 전처리·모델·LLM을 허용.
- Spring·AI 서비스·프론트 모두 바뀌고 타임아웃 규칙(가이드 4장)이 달라지므로 먼저 PL과 상의.

### 평가 도구 확장 (필요할 때)
- 합성 데이터 이미지 렌더링 (한글 폰트 + 구김·기울기·흐림) → 실제 OCR까지 포함한 끝단 평가.
- Spring 표준 사전 매핑까지 포함한 평가 (`standardMatchStatus` 기준).
- CI에서 합성 데이터로 `--min-recall` 기준 검사 (점수 하락 방지).

## 7. 외부 데이터 후보 (사용 전 라이선스 확인)

| 데이터 | 언어 | 라이선스 | 비고 |
|---|---|---|---|
| HumynLabs Korean_Receipts_Dataset (Hugging Face) | 한국어 | CC BY 4.0 | 라벨 유무·장수 불명확, 일부 합성. 받아서 확인 필요 |
| CORD (NAVER Clova) | 인도네시아 | CC BY 4.0 | 품목·수량·가격 라벨 있음. 표 해석 로직 검증용 |
| SROIE, WildReceipt | 영어 | 미확인 | 구조 참고용 |

## 8. 평가 도구 신뢰성 보완 (2026-12-01)

이 변경은 평가 도구 브랜치 전용이며 OCR 서비스·DB·표준 사전을 수정하지 않음.

### 정답 검증과 오류 위치

- `food: true` 품목은 `ingredientName` 키가 필수임. 표준 사전 미지원 식품은 키를 생략하지 않고 명시적으로 `""`를 기록함. `food: false`에서는 생략 가능함.
- 누락·잘못된 값은 채점 전에 `FixtureError`로 차단함. 파일에서 읽으면 전체 경로와 `truth.items[index]`를 안내함.
- JSON 문법 오류는 파일 경로·행·열만 표시하고 원문을 오류 메시지에 포함하지 않음.
- 중복 ID 검사는 미검토 자료를 제외하기 전에 수행함. 중복 ID와 두 파일 경로를 안내함.
- `truth.purchaseDate`는 실제 달력에 존재하는 `YYYY-MM-DD` 또는 null임.
- `truth.total`은 검증·보관만 하며 현재 합계 채점은 지원하지 않음. `price_accuracy`는 연결된 식품의 품목별 금액만 평가함.

### 지표 버전과 비교 가능성

- 보고서 `scoringVersion`: `mealfit-receipt-score/v2-diagnostics`.
- 금액·날짜·미지원 식품의 잘못된 매핑을 각각 `price`, `date`, `unexpected_mapping` 오류로 기록함.
- 기존 `receipt_perfect_rate`는 과거 계산식과 비교 가능하게 유지함. 과거 구현은 금액·날짜·미지원 매핑 오류를 이 지표에 모두 반영하지 않았음.
- 새 `receipt_strict_perfect_rate`는 기존 완전 성공 조건에 금액·날짜·미지원 매핑 오류 및 잘못된 수량 제안이 없는 조건을 추가함. 합계는 포함하지 않음.
- 연결되지 않은 품목은 기존 `missed`로 기록되며 해당 품목의 금액 정확도 분모에는 들어가지 않음. 상품 연결의 유사도·동점 정책은 이번에 변경하지 않음.

### 날짜 합성 데이터 버전

기본 `generate(60, seed=42)`와 CLI 명령은 기존 v1 데이터 및 난수 소비 순서를 유지함. 기본 seed 42 데이터는 수정 전 사본과 비교해 동일한지 검사함.

```powershell
# 별도 날짜 변형 v2이며 기존 기준선 점수와 직접 비교하지 않음
python ml/receipt/receipt_synth.py --out D:\MealFit_receipt_eval\synthetic_dates_v2 --count 60 --seed 42 --date-variants
```

v2는 ISO·점 구분·두 자리 연도·`[매출]`·날짜 OCR 오인식·날짜/시간 분리 6종을 추가함. ID는 `synth-date-v2-*`, 태그는 `generator-v2-dates`, `ocr.generatorVersion`은 `receipt-synth/v2-dates`임. 기존 v1 점수와 분리해 보고함. 짧은 연도/OCR 오인식은 서비스 파서의 미지원 상태가 드러날 수 있으며 평가 도구에서 정답을 보정해 통과시키지 않음.

### 마스킹과 수동 검토

- 카드·승인·전화 등 민감 문맥을 먼저 가림. 문맥 없이 독립적으로 적힌 유효 날짜·시간만 자동 보존함. 날짜처럼 생긴 상품 코드나 카드 문맥은 날짜 예외를 적용하지 않음.
- GTIN 체크섬만 맞는 긴 번호를 무조건 보존하지 않음. 단가·수량·금액이 있는 제한적인 상품 열 문맥에서만 바코드를 보존함. 독립 바코드 줄도 안전을 우선해 마스킹할 수 있음.
- 머리말 없는 일부 한국 도로명 주소와 마트형 매장명도 가림. `POS`는 영문 단어 경계에서만 민감 키워드로 취급해 `POST`, `POSITIVE` 같은 상품명을 보존함.
- 임의의 매장명·주소·개인정보를 전부 찾아낸다는 보장은 없음. 날짜 형식 번호도 단독으로 제시되면 의미를 완전히 판별할 수 없음. `reviewed:false`와 사람이 원문 대조·마스킹·정답을 확인하는 절차를 유지함.
- 실제 사용자 영수증 원문을 이 도구로 무단 수집하지 않음. 팀이 수집·평가에 동의한 자료만 별도 폴더에서 처리함.

### 서비스 전처리와의 차이 및 후속 인터페이스

현재 수집 도구는 EXIF 적용·RGB·폭 1280 제한만 수행하며, 작은 이미지 확대·긴 영수증 분할·좌표 오프셋 복원은 수행하지 않음. 기존 영수증 개선 브랜치의 서비스는 10MiB/16MP 검증, 폭·높이·4MP 제한, 제한적인 작은 이미지 확대, 흰 바깥 여백 제거, 최대 5조각 및 분할 전 준비 이미지 기준 좌표 복원을 사용함. 두 입력으로 얻은 점수는 동일한 전처리 실험으로 간주하지 않음.

수집 JSON의 `ocr.packages`에 설치 버전, `ocr.preprocessing`에 `capture-width-only-v1`·크기 제한·확대/분할 여부·`resized-image` 좌표계를 기록함. 모델 파일 해시·정확한 서비스 전처리 버전은 후속 연결 때 추가 확인해야 함.

영수증 개선 브랜치 병합 후에만 수집 어댑터에서 서비스의 `read_receipt_image(bytes)`, `prepare_receipt_image(image)`, `receipt_tiles(image)`를 호출하고 OCR 조각의 tile y 오프셋을 복원하는 방식으로 맞출 것을 권장함. 마스킹 전 문자·좌표를 메모리에서 조립한 뒤 저장 직전에 마스킹하고, 전처리 버전·입력 크기·조각 수·좌표계를 함께 기록해야 함. 현재 평가 브랜치에는 이 인터페이스 일부가 없으므로 다른 브랜치 코드를 복사하거나 동작이 다른 대체 함수로 조용히 후퇴하지 않음.

### 수정 재현 기록

`2026-11-30 14:22`가 `####-##-## 14:22`로 바뀌는 오류와, 식품 정답의 `ingredientName` 누락이 검증을 통과한 후 채점 중 `KeyError`가 발생하는 오류를 수정 전 실행으로 재현함. 날짜 보존·민감 문맥·누락 정답·금액/날짜 오류·별도 날짜 변형에 대한 회귀 테스트를 추가함. 실제 개인정보가 포함된 영수증은 이번 테스트 자료로 저장하지 않음.

검증: 평가 도구 25개를 포함한 전체 Python 테스트 263개 통과. 기존 저장된 합성 60개 파일 CLI 채점 성공, 누락 정답 CLI는 파일 경로를 포함한 검증 오류(종료 코드 2)로 종료함. 기본 seed 42 생성 데이터와 기존 모든 지표는 수정 전과 동일함. 별도 날짜 변형 v2의 날짜 정확도는 40/60(66.67%)이며 기준선과 직접 비교하지 않음. 사람이 검토한 실제 team_real 자료는 이번에 제공되지 않아 실제 영수증 캡처·수동 검토 완료를 주장하지 않음.
