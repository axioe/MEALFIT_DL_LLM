# MealFit 블랙박스 테스트 (Playwright)

PL 담당 범위(알레르기 · 알레르기 반영 추천 · 레시피 알레르기 확인 · 웹 통합 검색 · 공통 오류 · 검수 레시피 품질)를
사용자 관점에서 확인한다. 케이스 ID(BB-xx-nn)는 「블랙박스 테스트 계획 및 결과서」와 같다.

| 프로젝트 | 폴더 | 방식 |
|---|---|---|
| `api` | `tests/api` | HTTP 호출로 경계값 · 권한 · 추천 결과 확인 |
| `ui` | `tests/ui` | 설치된 Chrome으로 화면 조작 · 캡처 (`results/screens`) |

## 실행

운영 서버 · 운영 DB에 연결하지 않는다. 루트 `.env`는 고치지 않고, 실행할 때 값만 넘긴다.

1. 백엔드 (테스트 프로필 · H2 파일 DB · LLM 꺼짐, 포트 18080)

   ```bash
   cd backend
   SPRING_PROFILES_ACTIVE=test AUTH_ALLOWED_ORIGINS=http://localhost:15173 FRONTEND_BASE_URL=http://localhost:15173 \
   AI_SERVICE_URL=http://127.0.0.1:59999 MAIL_PROVIDER=log GOOGLE_CLIENT_ID=disabled NAVER_CLIENT_ID=disabled KAKAO_CLIENT_ID=disabled \
   ./gradlew bootTestRun --args="--server.port=18080 --spring.datasource.url=jdbc:h2:file:<경로>/e2edb;MODE=PostgreSQL;DATABASE_TO_LOWER=TRUE;DEFAULT_NULL_ORDERING=HIGH;AUTO_SERVER=TRUE"
   ```

2. 프런트 개발 서버 (포트 15173)

   ```bash
   cd frontend
   VITE_API_PROXY_TARGET=http://localhost:18080 npx vite --port 15173 --strictPort
   ```

3. 테스트

   ```bash
   cd e2e
   npm install
   E2E_H2_JAR=<gradle 캐시의 h2-2.3.232.jar> E2E_H2_URL="<1번과 같은 H2 URL>" npm test
   ```

- `global-setup.js`가 시나리오별 테스트 계정을 회원가입으로 만들고, 메일 발송은 범위 밖이라 로컬 H2에서 이메일 인증만 완료 처리한 뒤 로그인한다.
  계정 정보는 `.auth/users.json`(git 제외)에만 남는다.
- 결과: `results/html`(실행 보고서) · `results/results.json` · `results/screens`(케이스별 캡처).
- PostgreSQL로 돌릴 때는 1번의 `spring.datasource.url`을 로컬 PostgreSQL로 바꾸고, `global-setup.js`의 인증 처리 부분을 psql로 바꾼다.

### 대시보드·체중·AI 복구 검증

위 H2 백엔드와 프론트에서 `npx playwright test local-integration.ui.spec.js --project=ui --trace off`를 실행한다. QA-22는 임박 재고 수량을 수정하고 장보기 구매를 완료한 뒤 실제 화면과 API를 대조한다. 체중은 추가·수정·새로고침·홈 표시·삭제를 검증한다.

복구 테스트는 처음에 비어 있는 로컬 포트에 테스트용 AI 응답 서버를 잠시 연다. Spring의 `AI_SERVICE_URL=http://127.0.0.1:59999`와 테스트의 포트가 일치해야 한다. 다른 빈 포트를 쓰면 `E2E_AI_STUB_PORT`도 같은 번호로 지정한다. 연결 실패와 무응답을 각각 확인한 뒤 정상 응답으로 전환해 수동 재시도 횟수와 화면을 검사한다. 빠른 검증에는 백엔드의 `AI_READ_TIMEOUT=1s`를 사용할 수 있다.

### 운동 안전·조정 · 자세 판별 (BB-WO · BB-PO, 유지훈)

MEALFIT-129(QA-27·31·33, D18 안전 기준)과 MEALFIT-130(QA-35)을 화면·API로 확인한다. 케이스 번호는 결과서에 운동 항목이 들어가기 전 임시 번호다.

| 파일 | 케이스 |
|---|---|
| `tests/api/workout.spec.js` | BB-WO-01~13: 조건 누락·범위 밖 거부, 주 3일·30분·덤벨 루틴, 그날만 15분 조정, 다른 회원 루틴·세션 404, 위험 신호 차단(119 안내·완료 거부·건너뜀만 허용), 무릎 통증 제외, 입문 강도 상한, 프로필 바벨 제거·무릎 추가 반영, 기록 정정·중복·미래 거부·주간 현황 |
| `tests/ui/workout.ui.spec.js` | BB-WO-14 화면에서 15분 조정 → 완료 기록 → 새로고침 유지, BB-WO-15 위험 신호 입력 → 시작 차단·건너뜀 기록, BB-PO-10 자세 판별 꺼짐 시 "준비 중" |
| `tests/api/pose.spec.js` | BB-PO-01 미로그인 401, BB-PO-02 플래그 꺼짐 503 + 운동 API 정상, BB-PO-03~09 아래 "플래그 켬" 실행, BB-PO-11 실제 ai-service |

- 세션은 요일 고정(주 6일 = 월~토)이라 오늘 세션이 필요한 케이스는 **일요일에 건너뛴다**.
- 기본 실행(위 1번 백엔드, `AI_POSE_ENABLED` 없음)에서는 BB-PO-01·02·10만 돈다.
- 플래그 켬(BB-PO-03~09): 1번 백엔드에 `AI_POSE_ENABLED=true`를 더하고 `AI_SERVICE_URL=http://127.0.0.1:59999`는 그대로 둔다. 테스트가 그 포트에 테스트용 AI 응답 서버를 열어 Spring의 입력 검증, 좌표 외 값 미전달(QA-35), 오류 변환을 확인한다. 첫 케이스는 서버를 열기 전 연결 실패를 보므로 **백엔드를 새로 띄운 직후** 실행한다(지원 목록을 10분 동안 기억함). 다른 포트는 `E2E_AI_STUB_PORT`로 맞춘다.

  ```bash
  E2E_POSE=1 E2E_H2_JAR=<h2 jar> E2E_H2_URL="<H2 URL>" npx playwright test pose workout --trace off
  ```

- 실제 모델(BB-PO-11): ai-service를 자세 판별 모델과 함께 띄우고(`requirements-pose.txt`) 백엔드 `AI_SERVICE_URL`을 그 주소로 둔 뒤 `E2E_POSE=1 E2E_POSE_REAL=1`로 `pose`만 실행한다.

### LLM 켠 실행 (BB-RA-03)

BB-RA-03(다른 회원 개인 레시피 404)은 LLM이 만든 개인 레시피가 있어야 해서 기본 실행에서는 건너뛴다.
`test` 프로필은 백엔드의 AI 호출(`FlaskMealPlanAiClient`, `@Profile("!test")`)이 꺼져 있으므로 다른 프로필 이름으로 띄우고 DB·키는 인자로 넘긴다.

1. 로컬 Ollama에 `gemma4:e2b`가 있어야 한다 (`ollama list`).
2. AI 서비스: `cd ai-service && HOST=127.0.0.1 PORT=18000 LLM_BASE_URL=http://127.0.0.1:11434 LLM_TIMEOUT_SECONDS=280 python app.py`
3. 백엔드 (H2 파일 DB · 테스트 JWT 키, 운영 DB 미연결):

   ```bash
   cd backend
   H2="jdbc:h2:file:<경로>/e2edb;MODE=PostgreSQL;DATABASE_TO_LOWER=TRUE;DEFAULT_NULL_ORDERING=HIGH;AUTO_SERVER=TRUE"
   DB_URL="$H2" DB_USERNAME=sa DB_PASSWORD= AI_SERVICE_URL=http://127.0.0.1:18000 AI_READ_TIMEOUT=300s MAIL_PROVIDER=log    GOOGLE_CLIENT_ID=disabled NAVER_CLIENT_ID=disabled KAKAO_CLIENT_ID=disabled    ./gradlew bootTestRun --args="--spring.profiles.active=e2e --server.port=18080 --spring.datasource.url=$H2 --spring.datasource.username=sa      --spring.datasource.password= --spring.datasource.driver-class-name=org.h2.Driver      --spring.flyway.locations=classpath:db/migration/postgresql,classpath:db/vendor/{vendor},classpath:db/testdata      --jwt.secret=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA= --mealfit.auth.mail-provider=log"
   ```

4. 테스트: `E2E_LLM=1 E2E_H2_JAR=<h2 jar> E2E_H2_URL="$H2" npx playwright test allergen-check --project=api` (CPU 기준 약 2분)
