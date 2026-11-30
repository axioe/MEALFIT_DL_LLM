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

- `global-setup.js`가 테스트 계정 10개를 회원가입으로 만들고, 메일 발송은 범위 밖이라 로컬 H2에서 이메일 인증만 완료 처리한 뒤 로그인한다.
  계정 정보는 `.auth/users.json`(git 제외)에만 남는다.
- 결과: `results/html`(실행 보고서) · `results/results.json` · `results/screens`(케이스별 캡처).
- PostgreSQL로 돌릴 때는 1번의 `spring.datasource.url`을 로컬 PostgreSQL로 바꾸고, `global-setup.js`의 인증 처리 부분을 psql로 바꾼다.
