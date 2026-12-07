# 15분 AI 요리 연동 실행 안내

브라우저 → Spring `POST /api/v1/quick-recipes/recommend` → AI 서비스(FastAPI) `POST /ai/quick-recipes` → 자체 LLM(Ollama, gemma4:e2b) 흐름입니다. 외부 AI API는 쓰지 않습니다.
추천 결과는 저장하지 않으며 재고는 조리 단계에서 변경합니다. V19부터 Spring은 회원별 생성 시도 시각·종류·처리 상태를 기록합니다. 요청과 응답 본문은 호출 기록에 포함하지 않습니다.

## 실행

AI 서비스 터미널:
```powershell
cd C:\su\MealFit\ai-service
.\.venv\Scripts\python.exe app.py
```
키는 `ai-service/.env`에서만 설정합니다. 실제 값은 공유하지 마세요.

Spring 터미널:
```powershell
cd C:\su\MealFit\backend
$env:AI_SERVICE_URL = 'http://127.0.0.1:5000'
.\gradlew.bat bootRun
```
IntelliJ에서는 Spring Boot 실행 구성의 Environment variables에 `AI_SERVICE_URL=http://127.0.0.1:5000`을 설정하고 재시작하세요.
현재 `application.yml`에는 `optional:file:.env[.properties]` 및 `optional:file:../.env[.properties]`가 명시되어 있습니다.
루트 `.env`의 8000 값이 적용되는 것을 피하려고 명시적 환경변수를 권장합니다. 이번 작업은 루트 `.env`와 공용 설정을 수정하지 않습니다.
다른 작업 디렉터리에서 실행하면 상대 경로 `.env`를 찾지 못할 수 있습니다. OS 환경변수가 Spring 설정 파일보다 우선합니다.

프론트:
```powershell
cd C:\su\MealFit\frontend
npm run dev
```
로그인 → AI 식단 추천 → 냉장고 맞춤 15분 요리 → 재료 선택 → 추천받기 → 레시피 보기/요리 준비 → 사용량 수정 → 서버 미리보기 순서로 확인합니다.
실제 조리 완료·취소는 DB 쓰기이므로 검증용 데이터와 승인 범위에서 실행하세요.

## API 계약

JWT 인증과 기존 `@CurrentUserId`를 사용합니다. 요청 수량·이름·단위는 받지 않습니다.
```json
{"selectedLotIds":[1,2],"maxCookingMinutes":15,"recommendationCount":3}
```
Spring이 사용자 본인의 ACTIVE·양수·기한 미경과 재고를 조회하고 선택 ID의 소유권·사용 가능 여부를 확인합니다.
동일 재료명과 다른 단위의 재고는 별도 입력으로 AI 서비스에 전달합니다. AI 서비스 요청의 selectedIngredients가 이름 목록이므로 선택 단위만 제한하는 세부 선택 계약은 지원하지 않습니다.
보유 재고는 AI 서비스 입력 제한에 따라 최대 100개 묶음, 추천 수는 1~5개, 시간은 1~15분입니다.
프로필의 목표·알레르기·제외 재료를 기존 UserDietProfileProvider로 읽습니다. 구현 빈/프로필이 없으면 빈 조건을 사용합니다.
이름·이메일·토큰·사용자 ID는 AI 서비스로 보내지 않습니다.
응답은 AI 서비스의 `source, asOfDate, recipes` 구조를 유지합니다. 레시피의 `title,cookingMinutes,servings,ingredients,steps,reason`을 React 카드 모델로 변환합니다.
BigDecimal은 Spring JSON에서 숫자로 반환될 수 있습니다. React는 숫자와 십진 문자열 모두 표시 모델에서 처리합니다. DB recipeId·mealPlanId를 임의 생성하지 않습니다.

## 검증 및 오류

Spring이 AI_GENERATED 출처·필수 필드·시간·수량 정밀도·알레르기/제외 재료를 검증합니다. AI 서비스의 보유량 비교는 추천 표시용이며 실제 차감은 조리 API 판정이 우선합니다.
기존 공통 오류 형식 `{status,code,message,errors,timestamp}`를 재사용합니다.

| 코드 | HTTP | 의미 |
|---|---|---|
| COMMON_400 / QUICK_AI_001 | 400 | 잘못된 입력·현재 사용 불가능한 선택 |
| AI_QUOTA_001 | 429 | 한국 날짜 기준 생성 한도 도달. 다음 날 다시 요청 |
| QUICK_AI_002 | 503 | AI 서비스 연결 실패·서비스 설정 필요 |
| QUICK_AI_003 | 502 | AI upstream 오류 |
| QUICK_AI_004 | 504 | 응답 시간 초과 |
| QUICK_AI_005 | 502 | 잘못된 AI 결과·빈 결과·정책 위반 |

`AI_DAILY_GENERATION_LIMIT`을 비워 두면 횟수 제한 없이 이력만 저장합니다. 0은 호출을 허용하지 않으며, 양수는 회원별로 한국 날짜 하루에 허용하는 호출 횟수입니다. 하루 식단·한 끼 재추천·15분 요리의 Spring → AI 서비스 시도는 실패한 호출을 포함해 합산합니다. 한도에 도달하면 식단은 검수 레시피와 사유를 표시하고 15분 요리는 위 429로 응답합니다.
타임아웃은 AI 서비스 18초, Spring 연결 3초/읽기 20초, axios 30초입니다. 기존 값을 재사용하고 무제한·자동 추천 재시도를 추가하지 않습니다.
AI 응답 인분을 그대로 사용하며 AI 서비스는 요청 인분 환산 계약을 제공하지 않습니다. 추천 화면의 입력 인분은 제거했습니다.

## 팀 협의 사항

- Spring의 하루 식단과 15분 요리 클라이언트는 `AI_SERVICE_URL`을 공유합니다. AI 서비스 경로는 각각 `/ai/meal-plans`와 `/ai/quick-recipes`입니다.
- CPU에서 LLM 생성이 느려(2개 약 50–85초) 기본 제한(18초)을 넘으면 504로 실패합니다. 시연 때는 `LLM_TIMEOUT_SECONDS`·`AI_READ_TIMEOUT`을 늘립니다. 운영 EC2는 `LLM_BASE_URL`이 비어 있어 503입니다.
- 레시피는 임시 추천이며 새로고침 시 목록부터 다시 요청합니다. 조리 이벤트 조회 부재 등 18차 제한은 유지됩니다.
