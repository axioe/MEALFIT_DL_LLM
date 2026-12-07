# MealFit (밀핏)

냉장고 재고를 기반으로 AI가 3끼 식단을 추천하고, 장보기 → 조리 → 섭취 기록까지 한 흐름으로 연결하는 식단 관리 웹 서비스.

> **심화 단계 저장소 (MEALFIT_DL_LLM).** 1차 프로젝트 [axioe/MealFit](https://github.com/axioe/MealFit)의 main(2026-11-13, MVC 정리 완료)을 이력째 옮겨 와서 DL·LLM 심화 작업을 이어 간다. 운영 배포 중이며 `main` 머지가 곧 EC2 자동 배포다. AI 도구 작업 규칙은 [AGENTS.md](AGENTS.md)를 따른다.

> 발표: 2026-10-23 (금) · 시연 범위: 회원가입·프로필 → 냉장고 재고 등록 → AI 3끼 추천과 서버 검증 → 확정과 장보기 목록 → 조리 차감·취소 복원 → 섭취 기록 → 대시보드

## 목차

1. [핵심 성과](#핵심-성과)
2. [팀 구성](#팀-구성)
3. [작업 파이프라인](#작업-파이프라인)
4. [구현 상태](#구현-상태-2026-12-02-로컬-작업-브랜치-기준)
5. [개요서와 달라진 점](#개요서와-달라진-점)
6. [폴더 구조 (MVC)](#폴더-구조-mvc)
7. [배포 (AWS EC2)](#배포-aws-ec2)


## 핵심 성과

> 김영현(PL) 담당 범위 기준. 수치는 테스트 결과서(2026-11-27)와 CI 실행 결과에서 가져왔다.

- **194건 자동화 테스트, 실패 0건.** 단위 102 · 컴포넌트 53 · PostgreSQL 통합 6 · 비기능 33건을 JUnit5·Mockito·MockMvc·pytest로 작성했고, 테스트 중 찾은 결함 1건(허용 길이를 넘긴 입력이 400이 아닌 500으로 응답)은 수정 후 전체 회귀로 다시 확인했다.
- **LLM이 꺼져도 추천이 멈추지 않는다.** AI 호출이 실패·지연되면 검수 레시피 2,481개로 대체하고, 하루 3끼 추천 응답 시간은 p95 563ms(기준 15초)로 측정했다. LLM 무응답은 제한 시간(약 1초)에 504로 끝나도록 검증했다.
- **알레르기 차단을 테스트로 고정.** 식약처 19종 + 예고 4종(총 23종)과 같은 계열 확장(우유 → 치즈·버터 등), '확인 필요' 재료까지 추천에서 제외하는 규칙을 컴포넌트 테스트로 검증했다.
- **테스트를 통과해야만 배포된다.** backend · frontend · ai-service 검사와 PostgreSQL 통합 검사를 모두 통과해야 `main` 머지가 EC2 자동 배포로 이어진다.
- **DB를 MariaDB에서 PostgreSQL 16(+pgvector)으로 전환**하고 운영은 Amazon RDS로 구성했다. 서비스는 HTTPS(Let's Encrypt)로 운영한다.

## 팀 구성

6인 팀 프로젝트. 역할은 발표 자료(2026-10-23)와 저장소의 담당 영역을 기준으로 정리했다.

| 팀원 | 역할 | 구현한 기능 |
|---|---|---|
| **김영현** | PL · 프로젝트 리딩, 아키텍처 설계 | 백엔드 공통 구조(`global/*`: JWT 보안, 예외 처리, 설정), 프론트 공통 구조(`api/client.js`, 라우팅, 레이아웃), 배포·CI/CD, 코드 리뷰 |
| 백가연 | PM · 기획 총괄, 요구사항 명세 | API 명세(Swagger) 관리, QA 시나리오, 발표 자료 |
| 김수현 | 냉장고 재고 연동 시스템 | 스마트 냉장고(입고·조정·폐기·이력) API와 화면, 식단 추천·장보기·레시피 상세 화면, 공통 컴포넌트 |
| 박희진 | 조리·자동 장보기, AI 서비스 | Flask + 자체 LLM 기반 AI 서비스, 백엔드 AI 연동, AI 추천 진행·실패 안내 화면 |
| 유지훈 | 헬스 운동 루틴 AI | 운동 추천·루틴·기록, 장보기·조리·레시피·식단 도메인과 서버 검증(조리 이중 차감 방지) |
| 최원석 | 데이터 통합 기록 | 로그인·회원가입·마이페이지, 섭취 기록, 대시보드 API, 캘린더·체중 |

### 김영현(PL)이 한 일

- 백엔드·프론트 공통 구조를 설계해 팀원이 같은 틀 위에서 기능을 구현하도록 했다.
- 요구사항 ID와 Jira 이슈를 연결해 추적하고, `feature/*` → `develop` → `main` 브랜치 규칙·커밋 컨벤션·코드 리뷰 기준을 세웠다.
- GitHub Actions CI/CD를 구성하고 운영 반영을 맡았다. 머지 전에 운영 DB 스냅샷을 만들고 Flyway 마이그레이션을 관리했다.
- 테스트는 통과했는데 EC2 자동 배포가 SSH 단계에서 4회 연속 실패한 문제를, 보안 그룹 22번 포트 개방과 키 인증 전용 설정으로 해결했다. 이후 `main` 머지 시 자동 배포가 성공한다.


## 작업 파이프라인

![MealFit 작업 파이프라인](docs/images/work-pipeline.png)

기획(PRD·WBS) → 설계(TRD·SDD·ERD) → 개발(`feature/*` → `develop`) → CI 검사 → `main` 머지 시 EC2 자동 배포 → 테스트·운영 순서로 진행하고, 테스트에서 찾은 문제는 Jira 이슈로 등록해 설계 단계로 되돌린다. 배포는 [배포 (AWS EC2)](#배포-aws-ec2)를 참고한다.

## 구현 상태 (2026-12-02, 로컬 작업 브랜치 기준)

회원·마이페이지부터 **재고 → 식단 추천·확정 → 장보기 → 조리 → 섭취 기록**까지 화면과 API가 연결되어 동작한다. 하루 3끼·15분 요리 AI 추천은 Flask + 자체 LLM(Ollama, gemma4:e2b)으로 연결되어 있다(외부 AI API 미사용). LLM을 사용할 수 없으면 하루 식단은 검수 레시피로 대체하고, 15분 요리는 오류 사유를 화면에 표시한다.

| 기능 | 백엔드 API | 프론트 화면 | 남은 일 |
|---|---|---|---|
| 회원가입·이메일 인증·로그인·로그아웃·탈퇴 (JWT) | ✅ | ✅ | |
| 마이페이지 (신체·식단·운동 설정·체력 측정) | ✅ | ✅ | |
| 스마트 냉장고 (입고·조정·폐기·이력) | ✅ | ✅ | |
| 식단 추천·재추천·확정·취소 (하루 3끼 AI, `FlaskMealPlanAiClient`) | ✅ | ✅ | 운영은 LLM 미가동 → 검수 레시피(V15·V16) 대체 |
| 알레르기 설정·레시피 알레르기 확인 (식약처 19종 + 예고 4종, V13) | ✅ | ✅ | |
| 통합 검색 (회원 6개 대상, 비로그인은 레시피·운동) | ✅ | ✅ | |
| 영수증·사진 재료 인식, 일괄 등록 (V17) | ✅ | ✅ | 운영 이미지에 OCR·인식 패키지 없음 → 503, 수동 입력 안내 |
| 레시피 상세·인분 환산 | ✅ | ✅ | |
| 자동 장보기 (부족분·부분 구매·입고) | ✅ | ✅ | |
| 조리 차감·사용량 수정·식단 없는 조리·취소 복원 | ✅ | ✅ | |
| 15분 요리 AI 추천 (Spring → Flask → 자체 LLM) | ✅ | ✅ | AI 연결 실패·시간 초과 시 화면에서 재시도 |
| 대시보드 | ✅ 재고·식단·장보기·섭취·운동·체중 | ✅ | 컨디션 코칭은 예시 |
| 섭취 기록 (먹음/건너뜀) | ✅ `/intake-logs` | ✅ | |
| 운동 추천·루틴·기록 (규칙 엔진) | ✅ `/workout` · `/workout-routines` · `/workout-logs` | ✅ | 자세 판별은 운영 기본 꺼짐 (`AI_POSE_ENABLED`) |
| 캘린더·체중 | ✅ `/calendar` · `/me/weights` | ✅ | 로컬 검증 |

- 대시보드의 컨디션 코칭 예시는 `frontend/src/api/mocks/dashboardMock.js`에서 가져온다. 체중 카드와 날짜별 캘린더는 로그인한 회원의 기록을 조회한다.
- 하루 3끼 추천은 `FlaskMealPlanAiClient`로 AI를 부르고, 실패·미설정이면 검수 레시피(`V15`·`V16`)로 대체한다. 프로필의 알레르기·제외 재료는 `UserDietProfileProviderImpl`로 식단 추천·확정과 15분 요리 추천 검증에 반영된다.

## 개요서와 달라진 점

| 항목 | 개요서 | 실제 |
|---|---|---|
| AI 엔진 | OpenAI API | **자체 LLM** (Ollama · gemma4:e2b, D14) |
| AI 서비스 | Python FastAPI | **Python Flask** (`ai-service/`) |
| DB | MySQL 또는 PostgreSQL | **PostgreSQL 16 (+pgvector)**. 운영은 Amazon RDS for PostgreSQL (2026-11 MariaDB에서 전환) |
| 디자인 | Figma | 사용 안 함. AI Studio 프로토타입 화면을 기준으로 바로 구현 |
| 프론트 언어 | React + TypeScript | **React + JavaScript** (`.js` / `.jsx`) |
| Spring Boot | 3.x | 3.5.16 (Java 21) |

## 폴더 구조 (MVC)

세 서비스 모두 **Controller(요청 처리) → Model(비즈니스 로직·데이터) → View(응답·화면)** 로 나눈다.

```
MealFit/
├─ backend/                       Spring Boot (REST API, 도메인 로직, 서버 검증)
│  └─ src/main/java/com/mealfit/
│     ├─ global/                  security(JWT), exception, config, common(BaseTimeEntity, StatusTransition), web(@CurrentUserId)
│     └─ domain/{도메인}/          모든 도메인이 같은 하위 구조
│        ├─ controller/           REST 컨트롤러 (Controller)
│        ├─ service/              비즈니스 로직·검증, 다른 도메인과 맞물리는 인터페이스
│        ├─ repository/           Spring Data JPA
│        ├─ entity/               JPA 엔티티와 상태 enum (Model)
│        ├─ model/                DB에 저장하지 않는 값 객체 (Quantity, CookingPlan, UserDietProfile …)
│        ├─ dto/                  요청·응답 (View로 나가는 모양)
│        └─ client/ config/ exception/   외부 AI 호출, 설정, 도메인 예외 (필요한 도메인만)
│        도메인: auth, user, inventory, mealplan, recipe, shopping, cooking, intake, workout, ai
├─ backend/src/main/resources/db/migration/postgresql/   V1–V7, V9–V20 (V8은 db/vendor/postgresql/)
├─ ai-service/                    Python Flask + 자체 LLM(Ollama)
│  ├─ app.py                      실행 진입점 (python app.py)
│  ├─ mealfit_ai/
│  │  ├─ __init__.py              create_app (설정·Blueprint·오류 처리 등록)
│  │  ├─ controllers/             /health, /ai/quick-recipes, /ai/meal-plans 라우트와 오류 응답 (Controller)
│  │  ├─ services/                15분 요리·하루 식단 프롬프트와 응답 검증 (Model)
│  │  ├─ schemas/                 요청 본문 검증
│  │  ├─ clients/                 자체 LLM(Ollama)·자세 판별 모델 호출
│  │  └─ errors.py
│  └─ tests/
├─ frontend/                      React + JavaScript + Vite
│  ├─ src/
│  │  ├─ api/                     서버 요청 함수만 (client.js: axios·토큰·401 재발급, queryKeys.js, mocks/) — Model(데이터)
│  │  ├─ models/                  화면 로직·검증 규칙 순수 함수 (조리·장보기·추천·프로필 폼 …) — Model(규칙)
│  │  ├─ stores/                  authStore.js (Zustand, 로그인 세션) — Model(상태)
│  │  ├─ hooks/                   TanStack Query 훅: 불러오기·저장·캐시 갱신 흐름 — Controller
│  │  ├─ pages/                   화면 단위 (Dashboard, Recommend, Fridge, Shopping, MyPage …) — View
│  │  ├─ components/              layout/ common/ dashboard/ profile/ recommend/ shopping/ — View
│  │  │  └─ prototype/            아직 연결하지 않은 디자인 시안 (어디서도 import하지 않음)
│  │  ├─ routes/                  router.jsx (페이지별 지연 로딩), RequireAuth
│  │  └─ lib/                     enums.js, labels.js, 날짜·기한·숫자 형식, queryClient
│  └─ tests/                      Node 기본 테스트 (*.test.mjs, models/ 대상)
├─ AGENTS.md                      AI 도구 작업 규칙
├─ docs/                          보조 문서 (quick-ai.md: 15분 요리 AI 계약, rds-setup.md: RDS 준비, https-setup.md: HTTPS 적용, troubleshooting.md: 트러블슈팅 기록)
├─ docker-compose.yml             로컬 PostgreSQL (pgvector/pgvector:pg16)
├─ docker-compose.prod.yml        운영(EC2) 구성 (DB는 RDS)
├─ docker-compose.ci.yml          CI 통합 검사용 (운영 구성 + PostgreSQL 컨테이너)
└─ .env.example, .env.prod.example
```

## 배포 (AWS EC2)

**서비스 주소: https://mealfitdl.duckdns.org** (HTTPS, Let's Encrypt — [docs/https-setup.md](docs/https-setup.md))

EC2 한 대에서 Docker Compose로 frontend(nginx) · backend(Spring) · ai-service를 띄우고, DB는 Amazon RDS for PostgreSQL 16(+pgvector)을 쓴다. 외부에 열리는 포트는 80·443뿐이고(80은 HTTPS로 넘김·인증서 갱신용), nginx가 `/api`를 Spring으로 넘긴다. RDS 준비 절차는 [docs/rds-setup.md](docs/rds-setup.md).

```
브라우저 ──443──▶ frontend(nginx) ──/api──▶ backend(:8080) ──TLS──▶ Amazon RDS PostgreSQL(:5432)
                                                     └──────▶ ai-service(:8000)
```

### 자동 배포 (GitHub Actions)

> **운영 중 (2026-11-20 재개).** 저장소 변수 `DEPLOY_ENABLED=true`라서 **`main` 머지 = EC2 자동 배포**다. 변수를 끄면 테스트·빌드만 돈다.

`main`에 push(PR 머지 포함)되고 통합 검사까지 통과하면 EC2에 자동 배포된다. 전체 약 10분.

```
main push ─▶ backend (test) ─┐
          ├▶ frontend (lint, build) ─┤
          └▶ ai-service (test) ──────┴▶ integration ─▶ deploy (EC2): git pull → docker compose up --build → 화면·API 응답 확인
```

| 이벤트 | 테스트 | 배포 |
|---|---|---|
| PR (`main` 대상) | ✅ | ❌ |
| `main` push (PR 머지) | ✅ | ✅ (테스트 통과 시) |
| Actions → CI → **Run workflow** (`main`) | ✅ | ✅ 코드 변경 없이 다시 배포할 때 |

- **운영 반영은 PL만 한다.** develop → main 머지 전에 운영 RDS 수동 스냅샷(`mealfit-before-release-YYYYMMDD`)을 만들고 최근 3개만 남긴다 (최근 배포 2026-12-01, main `c5d4e08`)
- 배포 결과는 Actions 탭의 `deploy (EC2)`에서 본다. **헬스체크가 실패해도 이미 새 컨테이너로 교체된 뒤라, 서버가 직전 버전으로 자동 복구되지는 않는다.** 실패하면 서버 로그를 확인하고 바로 고친다
- **`main`에 머지되는 순간 새 Flyway 마이그레이션이 운영 DB에 적용된다.** 머지 전에 로컬에서 꼭 확인하고, 이미 머지된 `V*.sql`은 수정하지 않는다
- 설정: `.github/workflows/ci.yml`의 `deploy` 작업. 서버 IP는 `EC2_HOST`(파일 안), SSH 키는 Secret `EC2_SSH_KEY`
- 서버의 `.env`(DB 비밀번호, JWT 키 등)는 git이 무시하는 파일이라 배포해도 바뀌지 않는다. 새 환경 변수가 생기면 서버에 직접 추가한다
