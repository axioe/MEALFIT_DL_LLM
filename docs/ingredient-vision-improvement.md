# 식재료 사진 인식(EfficientNet-B0) 점검과 개선 계획

기준일 2026-12-02. 범위: 재료 한 개를 찍어 분류하는 기능(서비스 51클래스, 학습 확장본 56클래스)과 상품 라벨 OCR 보조 후보.
진행 순서(사용자 결정): **EfficientNet + 라벨 OCR 성능 개선 → 그다음 YOLO(여러 재료 탐지)**. 이번 작업에는 YOLO 코드를 넣지 않았다.

## 1. 현재 구조 점검 결과

| 항목 | 상태 | 근거 |
|---|---|---|
| 정규화·입력 크기 | 일치 | 학습·평가·서비스 모두 `timm.data.resolve_model_data_config(efficientnet_b0.ra_in1k)` 평가 변환(224, crop_pct 0.875, bicubic, ImageNet mean/std). timm 1.0.22 동일. EXIF 회전·RGB 변환도 동일 |
| 서비스 전처리 차이(경미) | 유지 | 서비스는 변환 전 `thumbnail(1024)`로 축소. 이후 256 리사이즈라 영향은 작다고 판단(측정 안 함). 투명 PNG는 RGB 변환 시 배경이 검게 되며 학습 쪽도 같음 |
| 클래스 수 | 수정 | 서비스가 51을 하드코딩해 56클래스 체크포인트는 503 → 매핑에서 클래스 수를 읽고 51 또는 56(신규 5종 51~55번)만 허용 |
| 한국어 표시명 | 수정 | 프론트에 확장 5종(사과·배·바나나·딸기·귤) 표시명 없음 → 추가 |
| 신뢰도·"모름" 처리 | 수정 | 확신이 낮아도 같은 화면 → 확신 수준(HIGH/MEDIUM/LOW) 안내 추가, HIGH일 때만 1순위를 이름 입력칸에 미리 채움(수정·확인 후에만 저장) |
| Top-k 계약 | 유지 | AI 서비스 → Spring → 프론트 모두 후보 3개 검증. 계약 변경 없음 |
| 증강 | 재학습 필요 | timm 기본 학습 변환(RandomResizedCrop scale 0.08~1, 좌우 반전, ColorJitter 0.4). 재료 한 개 사진에는 0.08 크롭이 공격적일 수 있음 |
| 클래스 불균형 | 양호 | 역제곱근 손실 가중치(기본), 균형 샘플링 선택 가능, 중복 적용 차단 |
| 학습률 | 재학습 필요 | AdamW 고정 lr 1e-3, 스케줄러·워밍업·label smoothing 없음 |
| 평가 지표 | 보강 | Top-1/Top-3/Macro-F1, 클래스별 P/R/F1, 혼동행렬은 기존에 있음 → 임계값별 정확도·커버리지, ECE, 자주 헷갈리는 쌍, TTA 옵션 추가 |
| 시드·재현성 | 양호 | seed 42, cudnn deterministic, DataLoader generator 고정, 데이터 해시 기록 |
| 속도·타임아웃 | 확인 필요 | 모델은 첫 요청에서 지연 로딩, DL 뒤 OCR(최대 8초) 순차 실행, Spring 읽기 20초. 운영 이미지에는 torch가 없어 운영에서는 인식이 동작하지 않음(AGENTS.md 1장) |
| 라벨 OCR 사전 | 보강 | 확장 과일 중 딸기·귤(감귤·밀감) 없음 → 추가. '배'는 한 글자 오탐 우려로 제외 |

## 2. 이번에 바꾼 코드 (재학습 없음)

- `ai-service/mealfit_ai/services/ingredient_classifier.py`: `class_names`(51/56 매핑 검사), `top_candidates`, `tta_views`, 선택형 좌우 반전 TTA(`VISION_TTA`, 기본 꺼짐).
- `ai-service/ml/evaluate.py`: `--tta`, `thresholds.csv`(임계값별 coverage·top1 정확도·나머지 표본 top3 정확도), `top_confusions.csv`, `summary.json`의 `ece`·`thresholds`.
- `ai-service/mealfit_ai/services/label_ingredient_service.py`: 딸기·귤 별칭.
- 프론트: `models/ingredientRecognition.js`(`recognitionCertainty`, 안내 문구), 훅에서 HIGH일 때 1순위를 미리 채움, 대화상자 안내, `lib/ingredientLabels.js` 확장 5종.

TTA는 **기본 꺼짐**. 3장 평가에서 Macro-F1·ECE 개선을 확인한 뒤에만 `VISION_TTA=true`로 켠다(CPU 추론 시간 약 2배).

## 3. 사용자가 실행할 평가 (가중치 변경 없음, CPU 가능)

```powershell
cd D:\MEALFIT_DL_LLM\ai-service\ml
python evaluate.py --model efficientnet --dataset D:\MealFit_ingredient_data\foods_ingredients_v11_stage3 --checkpoint <서비스 best.pt> --output D:\MealFit_ingredient_runs\eval_20261202_base
python evaluate.py --model efficientnet --dataset D:\MealFit_ingredient_data\foods_ingredients_v11_stage3 --checkpoint <서비스 best.pt> --output D:\MealFit_ingredient_runs\eval_20261202_tta --tta
```

### 3-1. 결과 (2026-12-02, CPU, valid 1,727장, test 미사용)

모델: 서비스 51클래스 `efficientnet-b0-stage3-epoch19`, SHA-256 `e9273dfa…ef1cb`(`D:\MealFit_ingredient_runs\validation_audit_20261124\efficientnet\best.pt`, Colab `initial51.pt`와 같은 파일). 데이터: `foods_ingredients_v11_stage3` valid.
결과 폴더: `D:\MealFit_ingredient_runs\eval_20261202_base`, `..._tta` (가중치 해시 변경 없음).

| 실행 | Top-1 | Top-3 | Macro-F1 | ECE | 오답 |
|---|---|---|---|---|---|
| 기본 | 0.8164 | 0.9427 | 0.8030 | 0.0720 | 317 |
| 좌우 반전 TTA | 0.8199 | 0.9421 | 0.8100 | 0.0592 | 311 |

기본 결과는 2026-11-24 검증 감사(Top-1 0.8164, Macro-F1 0.8030)와 같아 재현됨을 확인했다.
TTA 차이는 오답 6장(0.35%p)이라 의미 있는 개선으로 보기 어렵다. CPU 시간이 2배라 **기본 꺼짐 유지**를 권장한다(보정 ECE는 개선됨).

1순위 확률 임계값별(기본 / TTA):

| 임계값 | 자동 제안 비율 | 그 안의 Top-1 정확도 | 나머지의 Top-3 정확도 |
|---|---|---|---|
| 0.4 | 96.8% / 96.3% | 83.6% / 84.4% | 56.4% / 60.9% |
| 0.5 | 93.5% / 92.2% | 85.2% / 86.3% | 74.1% / 69.4% |
| 0.7 | 83.1% / 81.7% | 89.4% / 90.1% | 81.5% / 83.5% |
| 0.8 | 78.5% / 75.9% | 91.7% / 92.9% | 81.9% / 84.4% |
| 0.9 | 71.3% / 69.0% | 93.8% / 95.4% | 85.5% / 86.0% |

결정(51클래스 모델 기준): 프론트 HIGH 기준을 0.7 → 0.9로 올렸다. 이후 6장의 61클래스 모델로 바꾸면서 기준을 다시 정했다(HIGH 0.6, LOW 0.3).
목표였던 HIGH 구간 95%는 기본 모델 기준 0.9에서도 93.8%라 미달이다. 4장의 재학습(특히 label smoothing·temperature scaling)으로 보정한 뒤 다시 정한다.

자주 헷갈리는 쌍(기본, 상위): 바지락→마늘 14, 마늘→바지락 11, 바지락→표고버섯 9, 청경채→애호박 6, 표고버섯→바지락 6, 마늘→낙지 5, 토마토→파프리카 5, 소고기→고추 4, 양배추→배추 4.
바지락·마늘·표고버섯 세 클래스가 오답의 큰 비중을 차지한다. 이 세 클래스의 데이터 보강(다양한 각도·포장 상태)과 라벨 재검토를 1순위 데이터 작업으로 제안한다.

## 4. 재학습이 필요한 개선안 (실행하지 않음, 승인 필요)

효과가 크고 위험이 작은 순서. `preliminary` 실험과 retention guard를 유지하고, 서비스 교체는 PL이 승인한다.

| 순서 | 개선 | 설정 | 예상 효과(추정) |
|---|---|---|---|
| 1 | 코사인 lr + 1에포크 워밍업 | 정점 1e-3 → 1e-5, 20에포크 | 후반 진동 감소, Macro-F1 소폭 상승 |
| 2 | label smoothing 0.1 | `CrossEntropyLoss(label_smoothing=0.1, weight=...)` | 과신 감소, ECE 개선 → 임계값 안정 |
| 3 | 크롭 완화 + RandAugment | `create_transform(..., scale=(0.35, 1.0), auto_augment='rand-m7-mstd0.5')` | 일부만 보이는 학습 표본 감소 |
| 4 | Temperature scaling | valid로 T 하나를 맞추고 서비스에서 logits/T 적용 | 확률 보정(순위 불변), 재학습 불필요 |
| 5 | 56클래스 정식 학습 | 신규 5종 독립 valid 확보 후 `balanced_old_new_macro_f1` | 과일 5종 지원. 서비스 코드는 이번 변경으로 56 수용 가능 |

1~3은 `ml/train.py` 변경이 필요하므로 별도 PR로 하고, 실행 전 사용자 확인을 받는다.

## 5. 다음 단계: YOLO (EfficientNet·OCR 개선 후)

- 목적: 냉장고 안 여러 재료 탐지. `ml/train.py`·`ml/evaluate.py`에 YOLOv8n 학습·평가 경로는 이미 있다(서비스 연결 없음).
- 권장 구조: YOLO로 박스 탐지 → 박스마다 EfficientNet 재분류(2단계). 이번 확신 수준·TTA·평가 지표를 그대로 다시 쓸 수 있다.
- 서비스 의존성(ultralytics, AGPL 라이선스 확인 필요)과 CPU 지연(640 입력)은 도입 전 PL과 상의한다.

## 6. 61클래스 모델 (2026-12-02, CPU 출력층 재학습)

### 6-1. 원인
- 사과→토마토: 서비스 51클래스 모델에는 사과 클래스가 없다.
- 당근→햄 등: 학습 데이터(Roboflow v11 크롭)와 실제 폰 사진(비닐 포장·라벨·조명)의 차이(도메인 차이). 기존 51클래스 모델의 매장 사진(packeat 7종 140장) 1순위 정확도는 12.1%(17/140)였다(토마토 2/20, 당근 6/20, 파프리카 9/20, 과일 4종은 클래스가 없어 0/80).
- 서비스 모델의 특징으로 61클래스 출력층만 다시 학습하면 매장 사진 22.1%에 그쳤다(과일은 일부 맞히지만 기존 재료가 떨어짐, 6-3 표). 도메인 차이·과적합 가능성으로 보며 원인은 확정하지 않았다.

### 6-2. 추가한 데이터 (저장소 밖, 커밋하지 않음)
Wikimedia Commons에서 검색한 사진을 썸네일로 한 장씩 사람이 보고, 해당 재료가 주인 실사진만 통과시켰다(토마토·그림·나무·요리·문서 제외). 파일별 출처·작성자·라이선스(CC0/PD/CC BY/CC BY-SA)·SHA-256은 각 폴더의 `metadata.csv`, 통과 목록은 `accepted.json`.

| 폴더 | 재료(통과/수집) |
|---|---|
| `D:\MealFit_ingredient_data\commons_fruit_train_20261202` | 사과 59/248, 배 43/239, 바나나 80/260, 딸기 92/217, 귤 107/260 |
| `D:\MealFit_ingredient_data\commons_db_train_20261202` | 블루베리 48/85, 호두 41/106, 렌틸콩 31/160, 레몬 27/119, 식빵 47/160 |
| (제외, 25장 미만) | 시금치 12, 병아리콩 15, 대구 13, 바질 2, 파슬리 6, 오트밀 21, 퀴노아 12 |

분할: 촬영자(작성자) 단위 CRC32 해시로 80% 학습 / 20% 검증(같은 촬영자 사진이 양쪽에 섞이지 않음). packeat 140장은 진단 평가에만 썼다(학습 미사용). 다만 백본 선택에 packeat 결과를 참고했으므로 최종 성능 주장용 독립 평가는 아니다.

DB 재료 기준표(V15, 59종) 반영:
- 사진 인식: 위 10종(과일 5 + DB 5) 추가 → 서비스 클래스 순서 `EXPANDED_CLASSES`(51~60번).
- 라벨 OCR(사진 인식의 라벨 후보에서만, `extract_label_candidates(..., extended=True)`. 영수증 파서는 기존 사전 그대로라 영수증 결과는 바뀌지 않음): 포장 상품·조미료 27종과 별칭(우유·두유·그릭요거트·참치 통조림·통밀 식빵·또띠아·메밀면·간장·참기름·들기름·올리브유·소금·후추 등).
- 제외: 조리된 밥(현미밥·잡곡밥·보리밥), 물.

### 6-3. 결과

| 모델 | 기존 valid(1,727) | 새 10종 검증(106) | 실제 매장 사진(packeat 140) |
|---|---|---|---|
| 서비스 51클래스 (e9273dfa…) | 81.6% | 인식 불가 | 12.1% (17/140) |
| 61클래스, 서비스 특징 + 출력층 재학습 | 84.1% | 84.0% | 22.1% (31/140) |
| **61클래스, ImageNet 특징 + 출력층 재학습** | **82.9%** | **93.4% (99/106)** | **37.9% (53/140)** |

ImageNet 특징 모델의 매장 사진 재료별 1순위(기존 51클래스 → 선정 모델, 같은 140장): 토마토 2→8/20, 당근 6→6/20, 파프리카 9→9/20, 사과 0→10/20, 바나나 0→8/20, 귤 0→10/20, 배 0→2/20. 기존 모델에 있던 3종만 보면 28.3% → 38.3%. 기존 51종 검증 Top-3는 94.3% → 93.7%로 소폭 하락했다. 51→61 비교에는 클래스 추가와 특징 변경이 함께 포함된다.

수정 기록(2026-12-02): 처음 보고에서 기존 모델의 매장 사진 정확도를 22%로 적었으나, 22.1%는 "61클래스·서비스 특징" 모델의 값이었다. 같은 140장으로 다시 재서 12.1%로 고쳤다. 검수 통과 사진은 656장(선정 10종 575장 = 학습 469 / 검증 106)이다.

임계값(ImageNet 61클래스, 1순위 확률 기준):

| 1순위 ≥ | 기존 valid 비율 / 정확도 | 실사진 비율 / 정확도 |
|---|---|---|
| 0.3 | 84% / 90.6% | 46% / 70.8% |
| 0.5 | 66% / 95.8% | 26% / 89.2% |
| 0.6 | 56% / 97.5% | 21% / 93.1% |
| 0.7 | 46% / 98.6% | 11% / 100% |

→ 프론트 기준: HIGH(1순위 미리 선택) 0.6 + 2순위와 차이 0.2, LOW(직접 입력·다시 찍기 안내) 0.3 미만.

체크포인트(저장소 밖): `D:\MealFit_ingredient_runs\head56_20261202\efficientnet61_imagenet_head.pt`, SHA-256 `8dd777188d4a5ff072d8b5de5101f3d7ad464838fca2464b7a0745ce136d8a8c`. 서비스 코드(`class_names`)가 그대로 읽는 것을 확인했다(로딩 9초, 한 장 약 0.3초, CPU).

### 6-4. 재현 명령
```powershell
cd D:\MEALFIT_DL_LLMi-service\ml
python collect_commons.py --output D:\MealFit_ingredient_data\commons_fruit_train_20261202   # 이후 썸네일 검수로 accepted.json 작성
D:\MealFit_ml_env\Scripts\python.exe train_head_cached.py extract --backbone imagenet --threads 4          # 약 35분
D:\MealFit_ml_env\Scripts\python.exe train_head_cached.py extract --backbone imagenet --part db
D:\MealFit_ml_env\Scripts\python.exe train_head_cached.py train --backbone imagenet --max-old-drop 1.0 --epochs 60
```
설정: seed 42, 학습 증강 RandomResizedCrop(scale 0.35~1)·좌우 반전·ColorJitter 0.3, 기존 클래스 1 view·신규 6 view, AdamW lr 1e-3·wd 1e-4, OneCycle, label smoothing 0.1, 역제곱근 클래스 가중치, 선정 = (기존 Macro-F1 + 신규 Macro-F1)/2 최고 에포크(12).

### 6-5. 한계와 다음 단계
- 실사진 38%는 여전히 낮다. 가장 효과가 큰 다음 단계는 팀이 직접 찍은 사진(재료당 20~30장, 포장/비포장·냉장고 조명)을 학습에 넣는 것이다(`retail_collection_v01` 계획과 같음).
- 출력층만 학습했다. GPU(Colab)에서 마지막 블록까지 미세조정하면 추가 개선을 기대할 수 있다(4장 1~3번 설정과 함께).
- 운영 반영(모델 파일 배포)은 PL이 결정한다. 운영 이미지에는 아직 torch가 없다.
- YOLO(여러 재료 탐지)는 이 분류기 개선 뒤 2단계(탐지 → 박스별 분류)로 도입한다(5장).

## 7. 라벨 OCR 앞말 붙은 재료명 인식 (2026-12-02)

앱 시험에서 토마토 상자 라벨("손큰 토마토")이 "글자는 읽었지만 재료명 없음"으로 나왔다. 처음 추정한 원인: OCR이 "손큰토마토"처럼 붙여 읽으면 기존 규칙이 앞에 한글이 붙은 이름을 일부러 무시함(당근마켓·나무 같은 오탐 방지 목적). 실제 OCR 원문은 로그에 남기지 않으므로 확인하지 못했다(추정).

변경(사진 라벨 OCR `extended=True`에서만, 영수증 사전은 그대로):
- 두 글자 이상 재료명은 앞에 한글이 붙어도 인식: 손큰토마토→토마토, 서울우유→우유, 훈제연어→연어, 청양고추→고추, 동원참치→참치 통조림.
- 계속 막는 것: 뒤에 붙는 가공품(토마토케첩), 한 글자 재료(무·햄·꿀·귤: 단무지·나무·생햄), 다른 말 끝에 흔한 이름(여러가지→가지), 원재료 문장.

확인 결과(8장): 토마토 상자는 붙여 읽기 문제가 아니라 v3 OCR이 장식 글꼴 "손큰 토마토"를 아예 읽지 못한 것이었다. 앞말 허용 규칙은 흙당근→당근 같은 경우에 쓰인다.

## 8. 사진 라벨 OCR 모델 PP-OCRv5 경량 적용 (2026-12-02)

모델(저장소 밖): `D:\MealFit_ocr_models\ppocr_v5` — PaddleOCR 공식(HuggingFace PaddlePaddle), Apache-2.0, 파일별 SHA-256은 같은 폴더 `SHA256SUMS.txt`.

비교(사용자 제공 실사진 9장 중 라벨이 보이는 6장, 340px 내외):

| 조합 | 정답 | 오답 | 한 장 |
|---|---|---|---|
| v3 검출+v3 인식 (기존) | 2/6 | 0 | 0.18초 |
| **v5 경량 검출+v5 한국어 인식 + 작은 사진 2배 확대** | **3/6** (손큰토마토 추가) | 0 | 0.57초 |
| v5 정밀 검출+v5 한국어 인식 + 2배 | 3/6 | 0 | 2.66초 |

packeat 140장은 라벨 글자가 거의 없어 OCR 비교에 쓸 수 없었다. 표본이 6장뿐이라 일반화된 성능 주장은 아니다.

적용(사진 라벨 OCR만):
- `LABEL_OCR_DET_MODEL_DIR`, `LABEL_OCR_REC_MODEL_DIR`가 있으면 사진 라벨 OCR은 별도 워커에서 v5 경량 모델을 쓰고, 긴 변 960px 미만 사진은 최대 2배 확대한다.
- 영수증 OCR은 기존 v3 공유 워커(`shared_ocr`)를 그대로 쓴다. 설정이 없으면 라벨도 기존과 같다.
- 서비스 경로 확인: 같은 9장에서 v5 워커가 손큰토마토·토마토 봉지·미나리를 찾음, 한 장 0.3~1.4초.
- 두 워커가 동시에 뜨므로 메모리를 더 쓴다(로컬 기준).

로컬 설정 예:
```powershell
$env:LABEL_OCR_DET_MODEL_DIR='D:\MealFit_ocr_models\ppocr_v5\PP-OCRv5_mobile_det'
$env:LABEL_OCR_REC_MODEL_DIR='D:\MealFit_ocr_models\ppocr_v5\korean_PP-OCRv5_mobile_rec'
```
