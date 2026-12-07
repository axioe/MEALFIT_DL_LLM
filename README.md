# MealFit (밀핏)

냉장고 재고를 기반으로 AI가 3끼 식단을 추천하고, 장보기 → 조리 → 섭취 기록까지 한 흐름으로 연결하는 식단 관리 웹 서비스.

> **심화 단계 저장소 (MEALFIT_DL_LLM).** 1차 프로젝트 [axioe/MealFit](https://github.com/axioe/MealFit)의 main(2026-11-13, MVC 정리 완료)을 이력째 옮겨 와서 DL·LLM 심화 작업을 이어 간다. 운영 배포 중이며 `main` 머지가 곧 EC2 자동 배포다. AI 도구 작업 규칙은 [AGENTS.md](AGENTS.md)를 따른다.

> 발표: 2026-10-23 (금) · 시연 범위: 회원가입·프로필 → 냉장고 재고 등록 → AI 3끼 추천과 서버 검증 → 확정과 장보기 목록 → 조리 차감·취소 복원 → 섭취 기록 → 대시보드

## 목차

1. [핵심 성과](#핵심-성과)
2. [팀 구성](#팀-구성)
3. [작업 파이프라인](#작업-파이프라인)
4. [구현 기능](#구현-기능)
5. [폴더 구조 (MVC)](#폴더-구조-mvc)
6. [배포 (AWS EC2)](#배포-aws-ec2)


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

## 구현 기능

냉장고 재고를 기준으로 **프로필·알레르기 → 재고 등록 → AI 식단 추천 → 장보기 → 조리 → 섭취 기록**이 이어지고, 운동 루틴과 자세 피드백이 더해진다. 수치는 중간보고(v36)의 검증 결과이며, 측정하지 않은 항목은 측정하지 않았다고 적었다.

### 1. 프로필·알레르기
- 마이페이지에서 식약처 고시 알레르기 23종(현행 19 + 개정 예고 4)을 검색·선택하고, 고시 밖 항목과 제외 재료는 직접 입력한다.
- 연결 재료까지 추천에서 뺀다(예: 간장 → 밀 '확인 필요'). 레시피 상세에는 포함/확인 필요 경고와 이유를 보여 준다.
- 알레르기 판정은 ML·LLM이 아니라 고시 기준 사전과 서버 검사로 한다. LLM 응답도 Spring이 한 번 더 검사한다.
- 밀·알류 알레르기 계정에서 AI 추천이 서버 검사를 통과해 나가는 끼니가 7% → 100%로 늘었고, 달걀 사용 50% → 0%, 간장 사용 53% → 0%가 됐다(합성 요청 기준).

### 2. 스마트 냉장고·재고 등록
- 기한·보관 위치(냉장·냉동·실온)별로 재고 묶음을 나눠 입고·조정·폐기·이력을 관리한다.
- **식재료 사진 인식**: 사진 한 장에서 재료 후보 Top-3(61종)를 제시하고, 사용자가 확인한 뒤 입고한다. 기존 검증셋에서 Top-1 82.9%, Top-3 93.7%.
- **영수증 인식(OCR)**: 품목·포장 규격·구매 수량을 읽어 입고량을 제안한다. 근거가 없는 수량은 빈칸으로 두고, 합성 영수증 55장 평가에서 품목 추출 F1은 0.818로 목표(0.85)에 못 미쳤다.
- **소비기한 안내**: 공공 기준표로 59종 중 50종은 조건부 권장 날짜를, 9종은 제품 표시 확인 같은 안내를 제시한다. 저장할 때 서버가 다시 확인한다.

### 3. 하루 3끼·15분 요리 AI 추천
- 자체 LLM(Ollama, gemma4:e2b)으로 외부 AI API 없이 추천한다. Colab T4 10건 비교 평가에서 평균 2.4초, 제외 재료 위반 0건으로 1위여서 채택했다.
- Flask가 1차, Spring이 2차로 검증하고, 실패한 끼니는 검수 레시피 2,481개로 대체한다.
- 알레르기 계정에는 검수 레시피 최대 3건을 참고 자료로 주는 RAG와, 검증에서 떨어진 응답을 이유와 함께 한 번 더 만드는 LangGraph 재시도를 적용했다.
- 15분 요리는 고른 재료·시간에 맞는 새 요리를 만든다. 운영의 AI는 팀 GPU PC 연결에 의존하고, 끊기면 하루 식단은 검수 레시피로, 15분 요리는 오류 안내로 처리한다.

### 4. 장보기·구매
- 확정한 식단의 부족분을 재료·단위 계열별로 자동 계산하고, 기한이 빠른 재고부터 배정한다.
- 산 만큼만 기록하는 부분 구매(NEEDED → PARTIAL → PURCHASED)와 구매분 입고를 지원한다. 같은 입고를 다시 요청해도 재고가 중복 반영되지 않는다.
- API 테스트 14건으로 확인했다.

### 5. 조리·섭취 기록·대시보드
- 조리 전에 차감될 양을 미리 보여 주고, 완료하면 재고에서 빼며, 취소하면 그때 뺀 양만 원래 재고 묶음으로 되돌린다.
- 조리 완료를 빠르게 두 번 눌러도 재고가 한 번만 차감되도록 비관적 락으로 막았다(동시 2건: 201 성공, 409 거부).
- 먹음·건너뜀을 기록해 날짜별 대시보드에 모으고, 캘린더와 체중 기록을 제공한다.
- 백엔드 API 테스트 40건, 화면 모델 테스트 53건으로 확인했다.

### 6. 운동 루틴·자세 피드백
- 목표·장비·부상·시간에 맞는 요일별 루틴을 **규칙 엔진**이 만들고 서버가 검증한다(LLM은 쓰지 않는다). 문장으로 그날 세션을 조정하고, 완료 기록과 주간 현황을 남긴다.
- 자세 피드백은 영상을 서버로 보내지 않고 기기에서 관절 좌표만 보내 41종 운동의 반복 수와 조건별 자세를 판정한다. 외부 평가 평균 정확도는 0.778이다.
- 자세 분석은 `AI_POSE_ENABLED`(기본 꺼짐)와 추론 PC 연결이 있어야 동작한다.

### 7. 통합 검색
- 회원 데이터 6개 대상(비로그인은 레시피·운동)을 한 번에 검색한다. 검색어는 정리하고 와일드카드는 이스케이프하며, 같은 재료의 이름과 별칭까지 넓혀 찾는다.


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
├─ docker-compose.yml             PostgreSQL (pgvector/pgvector:pg16)
├─ docker-compose.prod.yml        운영(EC2) 구성 (DB는 RDS)
├─ docker-compose.ci.yml          CI 통합 검사용 (운영 구성 + PostgreSQL 컨테이너)
└─ .env.example, .env.prod.example
```

## 배포 (AWS EC2)

**서비스 주소: https://mealfitdl.duckdns.org** (HTTPS, Let's Encrypt — [docs/https-setup.md](docs/https-setup.md))

EC2 한 대에서 Docker Compose로 frontend(nginx) · backend(Spring) · ai-service를 띄우고, DB는 Amazon RDS for PostgreSQL 16(+pgvector)을 쓴다. 외부에 열리는 포트는 80·443뿐이고(80은 HTTPS로 넘김·인증서 갱신용), nginx가 `/api`를 Spring으로 넘긴다. RDS 준비 절차는 [docs/rds-setup.md](docs/rds-setup.md).

### 자동 배포 (GitHub Actions)

> **운영 중 (2026-11-20 재개).** 저장소 변수 `DEPLOY_ENABLED=true`라서 **`main` 머지 = EC2 자동 배포**다. 변수를 끄면 테스트·빌드만 돈다.

`main`에 push(PR 머지 포함)되고 통합 검사까지 통과하면 EC2에 자동 배포된다. 전체 약 10분.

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
