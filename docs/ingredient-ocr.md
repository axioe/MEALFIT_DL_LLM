# 상품 라벨 OCR 보조 인식

기존 EfficientNet Top-3는 유지하고 사진 인식 응답의 선택 필드 `ocr`로 라벨 후보를 분리함.
문자 신뢰도는 분류 확률과 합산하지 않으며, 사용자 확인 후 기존 입고 API로만 저장함.
공용 재료 정규화 사전·표준 식재료 ID·영수증 품목 추출·바코드는 이번 구현에서 제외함.

## 실행 환경

Python 3.12, PaddleOCR 3.3.2, PaddlePaddle 3.2.2, PaddleX 3.3.13을 별도 OCR 환경에서 검증함.
AI 서비스의 기존 실행 환경과 EfficientNet 의존성은 유지함.

```powershell
cd D:\MEALFIT_DL_LLM\ai-service
$env:OCR_PYTHON='D:\MealFit_ocr_env\Scripts\python.exe'
$env:OCR_DET_MODEL_DIR='D:\MealFit_ocr_models\ppocr_v3\det'
$env:OCR_REC_MODEL_DIR='D:\MealFit_ocr_models\ppocr_v3\rec'
D:\MealFit_ml_env\Scripts\python.exe app.py
```

다른 PC는 승인 후 `requirements-ocr.txt`로 별도 환경을 설치하고 아래 공식 모델을 별도 저장함.
서비스는 지정한 로컬 모델만 사용하며 요청 중 자동 다운로드하지 않음.
설정이 없거나 초기 로딩 중이면 `UNAVAILABLE`로 반환하고 기존 Top-3를 유지함.
초기 로딩은 요청 밖에서 최대 45초, 준비 후 OCR 처리는 최대 8초로 제한함.
시간 초과 시 OCR 워커를 종료하며 다음 준비 재시도에는 30초 간격을 둠.
Spring 연결 3초·읽기 20초는 유지함. DL 초기 로딩·CPU 부하에 따른 전체 지연은 별도로 확인해야 함.

## 응답

`POST /ai/vision/ingredients`, `POST /api/v1/inventory/recognitions/photo`의 기존 필드를 유지함.

```json
{
  "modelVersion": "efficientnet-b0-stage3-epoch19",
  "candidates": [
    {"className": "paprika", "confidence": 0.837, "mappingStatus": "UNMAPPED"},
    {"className": "pork", "confidence": 0.039, "mappingStatus": "UNMAPPED"},
    {"className": "squid", "confidence": 0.032, "mappingStatus": "UNMAPPED"}
  ],
  "ocr": {
    "status": "SUCCESS",
    "candidates": [{"ingredientName": "토마토", "textConfidence": 0.9998}],
    "elapsedMs": 4385
  }
}
```

DL 후보는 기존대로 세 개이며 `mappingStatus`는 Spring 응답에서만 추가함.
OCR 상태: SUCCESS, NO_TEXT, NO_MATCH, TIMEOUT, UNAVAILABLE, ERROR.
OCR 필드가 없는 이전 응답도 허용함. 손상된 OCR 필드만 ERROR로 처리하고 검증된 DL 결과는 보존함.
동일 식재료가 두 출처에 있어도 각 출처에서 표시하며 확률을 합치지 않음.

## 검증과 한계

제공된 저해상도 사진 중 비닐 포장 토마토는 라벨 후보 추출에 성공함.
플라스틱 토마토·포장 당근·상추/깻잎 사진은 글자를 일부 읽었지만 재료명 추출에는 실패함.
비포장 토마토는 NO_TEXT이며 기존 분류 결과를 유지함.
실제 브라우저에서 OCR 후보 선택·이름 수정·기존 등록 폼 연결 후 승인된 검증 재료 1개를 로컬 PostgreSQL에 저장하고 새로고침 후 유지됨을 확인함.
375×812 모바일 화면의 줄바꿈·내부 스크롤·취소 동작도 확인함.
합성 텍스트의 복수 재료 추출은 테스트했지만 실제 혼합 포장 사진의 복수 재료 추출은 성공하지 못함.
작은 글자·장식 글꼴·반사광에 대한 성능 개선과 공용 정규화 사전 연계는 후속 검토 사항임.
이미지 및 OCR 원문은 서비스 로그·파일·DB에 저장하지 않음. 처리 시간만 기록함.

## 모델 출처·라이선스

- [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR): Apache-2.0.
- [PP-OCRv3_mobile_det](https://huggingface.co/PaddlePaddle/PP-OCRv3_mobile_det):
  Apache-2.0, revision `58f4e5b132e34e516486fb0d0266c662feb48ca1`.
- [korean_PP-OCRv3_mobile_rec](https://huggingface.co/PaddlePaddle/korean_PP-OCRv3_mobile_rec):
  Apache-2.0, revision `02b8bcc0041d794ecc5cf3cd8aa40fc23626ec87`.

승인된 모델 두 개만 다운로드했으며 파일별 출처·SHA-256은 외부 모델 폴더의 `manifest.json`에 기록함.
모델 파일은 저장소에 포함하지 않음.



## 영수증 단위 v5 보조 인식 (2026-12-01)

영수증 전체는 기존 v3로 처리함. 상품명 끝 의심 중량과 같은 행 우측의 검산된 가격 열을 모두 확인한 경우만 최대 4개 영역을 v5 한국어 인식기로 재확인함. 숫자 9를 g로 일괄 치환하지 않음.

응답의 선택 필드 `weightCandidate`는 포장 표시 중량의 확인 후보임. 기존 `quantity`, `unit`은 비워 두며 사용자가 화면에서 확인 후 적용해야 입력됨. 구매 묶음 총량은 사용자가 별도로 확인함. Spring·React는 잘못된 선택 필드를 버리고 정상 v3 품목을 유지함. 기존 클라이언트는 선택 필드 없이도 동작함.

모델은 요청 밖에서 한 번 준비하고 별도 재사용 프로세스로 실행함. 보조 실행은 최대 1초와 전체 요청 잔여 예산 중 짧은 값만 사용함. 기본 요청 8초·설정 상한 10초는 유지함. 보조 모델 미준비·오류·시간 초과·잔여 시간 부족 시 후보만 생략하고 v3 결과를 반환함. 이미지와 인식 원문은 로그·파일·DB에 저장하지 않음.

```powershell
# 기존 v3 OCR·EfficientNet 실행 설정은 유지함
$env:OCR_AUX_ENABLED='true'
$env:OCR_AUX_REC_MODEL_DIR='D:\MealFit_ocr_evaluation\model_comparison_20261201\models\korean_PP-OCRv5_mobile_rec'
D:\MealFit_ml_env\Scripts\python.exe app.py
```

팀 PC에서는 승인한 모델의 실제 로컬 경로를 지정함. 기본값은 비활성화임. 끄거나 되돌릴 때는 `OCR_AUX_ENABLED=false`로 서버를 재시작함. 기존 v3 모델·API 경로·재고 저장 구조는 그대로 유지됨. 운영 활성화는 서버 여유 메모리·실측 지연 시간을 검토한 뒤 팀과 별도 결정함.

### 전체 재인식 (시험 기능, 기본 꺼짐)

실제 사진 영수증은 v3가 상품명 전체를 깨뜨려 읽어 품목이 하나도 나오지 않는 경우가 많음. 같은 영역을 v5 인식기로 읽으면 대부분 알아볼 수 있어, 켜면 v3 검출 영역 전체를 v5로 다시 읽고 다시 파싱함.

- 대상: v3가 0.9 이상으로 읽은 숫자 전용 영역(가격·바코드·수량)을 뺀 모든 글자 영역. 한글 영역을 먼저 8개씩 읽음.
- 시간: v3 제한(8초)은 그대로 두고, 그 뒤 최대 `OCR_AUX_FULL_BUDGET_SECONDS`(기본 4초, 0.5~6초)를 더 씀. 요청 전체는 최대 약 12초로 Spring 읽기 제한 20초 안에 들어옴. 시간이 모자라면 읽은 영역까지만 쓰고 "일부 글자만 다시 읽었습니다" 안내를 붙임.
- 안전: v5 점수 0.5 미만은 쓰지 않음. 실패·시간 초과 시 기존 부분 재인식 경로로 돌아감. v5 글자로 품목이 하나도 나오지 않으면(v3에는 있는데) v3 결과를 유지함.
- 켜기: `OCR_AUX_ENABLED=true`와 `OCR_AUX_FULL_ENABLED=true`를 함께 설정하고 AI 서비스를 재시작함. 끄면 기존 동작과 같음.
- 시간 제한을 늘리는 변경이라 운영·시연에서 켤지는 PL과 정함.

- 모델: `korean_PP-OCRv5_mobile_rec`, Apache-2.0.
- 공식 모델 카드: https://huggingface.co/PaddlePaddle/korean_PP-OCRv5_mobile_rec
- 공식 다운로드: https://paddle-model-ecology.bj.bcebos.com/paddlex/official_inference_model/paddle3.0.0/korean_PP-OCRv5_mobile_rec_infer.tar
- 내려받은 TAR SHA-256: `a6261f800ad335aa6ef77b6f7c4dcedfd5e11b95f4d70982d41ee31c2ace5e66`.
- `inference.json`: `562404e3c590c50c93778d5f0a94df21b47b5ab8f3ea6d47c7f8a7930c3bc844`.
- `inference.pdiparams`: `cac3e5f12cf04aaa77f6a5bc704e4e736ef2908476551891d84b41b4e9090462`.
- `inference.yml`: `f757fa1c40e99edcf27e9cce879b93eb2a51fa46f5ef39095689b8c37dd75998`.

새 모델·패키지를 요청 중 자동 다운로드하지 않음. 기존 PaddleOCR 3.3.2·PaddlePaddle 3.2.2·PaddleX 3.3.13에서 별도 인식기를 검증함. 전체 v5 OCR은 이 CPU 환경의 8초 제한에 맞지 않아 사용하지 않음.

합성 이미지 55장·실제 영수증 2장 HTTP 결합 측정에서 중량 확인 후보 39건을 반환했고, 합성 정답 중량과 모두 일치했으며 실제 수량·단위는 모두 비어 있었음. 이는 실사용 일반화 성능이나 모든 영수증의 8초 응답 보장이 아님. 55장은 같은 상품의 품질 변형을 포함하며 별도 실제 영수증 정답 검증이 필요함.

Claude의 파서 평가 도구는 별도 작업분으로 유지함. 저장소 밖 복사본으로 고정 시드 60건을 채점하며 영수증 개선 소스에 포함하지 않음. 평가 정답의 단위 없는 구매 수량 정책과 현재 보수적 정책의 차이, 같은 재료의 다른 상품을 연결하는 채점기 모호성을 구분해 보고함.

최종 로컬 재검증: 합성 55장 순차 HTTP 200, 확인 후보 39/39 일치, 잘못된 실제 수량 자동 제안 0건. 전체 평균 4.88초·p95 7.06초·최대 7.37초, Flask+OCR 프로세스 트리 최대 약 1.30GiB임. 5조각 별도 합성 영수증은 4.75초에 19품목을 반환했으며 이 입력은 보조 후보가 없어 v5를 생략함. 동시 요청에서 503과 504가 각 한 번 발생했고 워커 복구 후 다음 요청은 성공했으므로 모든 요청의 8초 응답을 보장하지 않음. v5 단독 준비 7.48초·준비 후 3영역 375ms·별도 워커 약 300MiB는 이 PC의 단회 측정임.

실제 Chrome에서 중량 후보 적용 전 빈 수량·단위, 적용 후 600g, 수동 수정, 선택 품목 한 건 저장, 새로고침·재조회·이력 표시를 확인함. 개인 로컬 DB의 검증 로트 #6에 감자 600g·상품 정보·사용자 메모 및 입고 이력 각 한 건을 확인함. 실제 영수증 3장의 응답은 확인했으나 실제 500g·600g 개선은 확인하지 못함. 합성 40장 기본 품목 F1 80.93% 및 지연 목표는 아직 전체 품질 목표를 충족하지 못함.
