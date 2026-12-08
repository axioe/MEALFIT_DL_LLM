# 로컬 실행

**준비물:** JDK 17 이상(21이 없으면 Gradle이 자동으로 받음), Node.js 24, Docker Desktop(또는 로컬 PostgreSQL 16). 15분 요리 AI까지 확인하려면 Python 3과 Ollama(`ollama pull gemma4:e2b`).

```bash
cp .env.example .env                        # 아래 JWT_SECRET 설정 필수
docker compose up -d                        # PostgreSQL + pgvector (5432)
cd backend && ./gradlew bootRun             # http://localhost:8080  (Windows: gradlew.bat bootRun)
cd frontend && npm install && npm run dev   # http://localhost:5173
```

- **`JWT_SECRET`은 필수다.** `application.yml`에 기본값이 없어서 없으면 Spring이 뜨지 않는다. `.env`의 `# JWT_SECRET=` 주석을 풀고 `openssl rand -base64 48`로 만든 값을 넣는다. Spring은 루트 `.env`를 읽는다.
- 5432 포트를 이미 쓰고 있으면(로컬 PostgreSQL 등) `.env`에서 `DB_PORT=5433`으로 바꾼다.
- **MariaDB 시절 `.env`를 그대로 쓰면 접속이 안 된다.** `DB_PORT=3306` 등이 남아 있으면 `.env.example`을 다시 복사하고 `JWT_SECRET`만 옮긴다 (2026-11 PostgreSQL 전환).
- Docker Desktop은 BIOS 가상화(Intel VT-x/AMD-V)가 켜져 있어야 한다. 끌 수 없는 PC는 아래 **Docker 없이 실행**을 따른다.

**Docker 없이 실행 (Windows에 PostgreSQL 16 직접 설치)**

1. [PostgreSQL 16 Windows 설치 파일](https://www.enterprisedb.com/downloads/postgres-postgresql-downloads)로 설치한다 (포트 5432, Stack Builder는 건너뛰어도 된다).
2. pgAdmin 또는 DBeaver에서 관리 계정(`postgres`)으로 접속해 앱 계정과 DB를 만든다. 값은 `.env`와 같게 맞춘다.
   ```sql
   CREATE ROLE mealfit LOGIN PASSWORD 'mealfit';
   CREATE DATABASE mealfit OWNER mealfit;
   ```
3. Windows용 PostgreSQL에는 pgvector가 없어서 V8(`recipe_embeddings`, 레시피 검색용)이 실패한다. 로컬에서는 `.env`에 아래 한 줄을 넣어 V8만 건너뛴다. 화면 흐름(회원·냉장고·식단·장보기·조리)은 모두 동작한다.
   ```
   spring.flyway.locations=classpath:db/migration/postgresql
   ```
   벡터 검색까지 확인하려면 Docker의 `pgvector/pgvector:pg16`을 쓴다. **V8을 건너뛴 DB에서 이 줄만 지우면 안 된다.** 이미 V9 이후가 적용돼 있어 Flyway 검증 오류로 백엔드가 뜨지 않는다. pgvector가 있는 DB를 새로 만들어 연결하고 이 줄을 지운다.
4. 이후는 위와 같이 `backend`·`frontend`를 실행한다.

로그인 후 대시보드의 식단·섭취·임박 재고·장보기·운동은 집계 API, 체중은 체중 기록과 프로필 API에서 읽는다. 접힌 컨디션 코칭 영역은 예시로 표시한다.
- **회원가입 후 이메일 인증을 해야 로그인된다.** 기본(`MAIL_PROVIDER=log`)은 메일을 보내지 않고 인증 링크를 백엔드 콘솔에 출력한다. 실제 발송이 필요할 때만 `.env`에 SMTP 값을 넣는다.
- **로컬 백엔드를 운영 DB(RDS)에 연결하지 않는다.** 실행만 해도 작업 중인 마이그레이션이 운영에 적용될 수 있다.
- 테이블은 Spring 실행 시 Flyway가 자동으로 만든다. 예전 스키마로 실행한 적이 있어 Flyway 오류가 나면 `docker compose down -v` 후 다시 띄운다.
- **Swagger:** http://localhost:8080/swagger-ui.html (로그인 응답의 `accessToken`을 Authorize에 넣는다)
- 모든 API는 로그인이 필요하다(회원가입·로그인·재발급·로그아웃 제외). 사용자는 JWT의 회원 ID로만 식별한다.
- 프론트는 `/api` 요청을 Vite 프록시로 8080에 넘기므로 CORS 설정이 필요 없다.

**15분 요리 AI (선택)**: 자세한 내용은 [`ai-service/README.md`](../ai-service/README.md), [`docs/quick-ai.md`](quick-ai.md)

```bash
cd ai-service
python -m venv .venv && .venv/Scripts/python -m pip install -r requirements.txt   # macOS/Linux: .venv/bin/python
cp .env.example .env                        # LLM_BASE_URL·LLM_MODEL 확인 (기본: 로컬 Ollama, gemma4:e2b)
.venv/Scripts/python app.py                 # http://127.0.0.1:8000
```

- Spring은 `AI_SERVICE_URL`(기본 `http://localhost:8000`)로 AI 서비스(FastAPI)를 부른다. AI 서비스 포트를 바꾸면 이 값도 같이 바꾼다.
- AI 서비스가 꺼져 있으면 15분 요리 추천은 `QUICK_AI_002`(503) 오류를 낸다. 하루 3끼 추천은 AI 서비스와 관계없이 로컬 대체 레시피로 동작한다.

**테스트**
- 백엔드: `cd backend && ./gradlew test` (H2 메모리 DB). CI는 `PG_TEST_URL`로 실제 PostgreSQL 검증도 하고, 그 테스트가 건너뛰어지면 실패한다
- 프론트: `cd frontend && npm run lint && npm test && npm run build`
- AI 서비스: `cd ai-service && .venv/Scripts/python -m pip install -r requirements-test.txt` 후 `.venv/Scripts/python -m unittest -v` (LLM 호출을 mock해서 LLM 서버 없이 실행)
