<div align="center">

<img src="docs/images/readme-banner.svg" alt="MealFit - 냉장고를 열면, 오늘의 식단이 보입니다" width="100%">

냉장고 재고를 기반으로 <b>자체 LLM</b>이 3끼 식단을 추천하고,<br>
<b>사진·영수증 인식</b>으로 재고를 채우며, <b>자세 판별</b>로 운동을 돕는 식단 관리 웹 서비스

[![서비스 바로가기](https://img.shields.io/badge/서비스_바로가기-mealfitdl.duckdns.org-2f8f5b?style=for-the-badge)](https://mealfitdl.duckdns.org)
[![로컬 실행](https://img.shields.io/badge/로컬_실행-docs-555555?style=for-the-badge)](docs/local-setup.md)

[🏆 핵심 성과](#results) · [🧩 핵심 기능](#features) · [🛠 기술 스택](#stack) · [👥 팀 구성](#team) · [📅 일정](#schedule) · [🔁 작업 파이프라인](#pipeline) · [🚀 CI/CD](#cicd)

</div>

<br>

<a name="results"></a>
<h2 align="center">🏆 핵심 성과</h2>

<table align="center">
  <tr>
    <td align="center" width="25%"><h2>194건</h2><b>자동화 테스트</b><br><sub>실패 0건</sub></td>
    <td align="center" width="25%"><h2>563ms</h2><b>3끼 추천 p95</b><br><sub>기준 15초</sub></td>
    <td align="center" width="25%"><h2>23종</h2><b>알레르기 차단</b><br><sub>식약처 19 + 예고 4</sub></td>
    <td align="center" width="25%"><h2>2,481개</h2><b>검수 레시피</b><br><sub>AI 실패 시 대체</sub></td>
  </tr>
</table>

<details>
<summary><b>측정 조건과 설명 보기</b></summary>

<br>

> 김영현(PL) 담당 범위 기준. 수치는 테스트 결과서(2026-11-27)와 CI 실행 결과에서 가져왔다.

- **194건 자동화 테스트, 실패 0건.** 단위 102 · 컴포넌트 53 · PostgreSQL 통합 6 · 비기능 33건을 JUnit5·Mockito·MockMvc·pytest로 작성했고, 테스트 중 찾은 결함 1건(허용 길이를 넘긴 입력이 400이 아닌 500으로 응답)은 수정 후 전체 회귀로 다시 확인했다.
- **LLM이 꺼져도 추천이 멈추지 않는다.** AI 호출이 실패·지연되면 검수 레시피 2,481개로 대체하고, 하루 3끼 추천 응답 시간은 p95 563ms(기준 15초)로 측정했다. LLM 무응답은 제한 시간(약 1초)에 504로 끝나도록 검증했다.
- **알레르기 차단을 테스트로 고정.** 식약처 19종 + 예고 4종(총 23종)과 같은 계열 확장(우유 → 치즈·버터 등), '확인 필요' 재료까지 추천에서 제외하는 규칙을 컴포넌트 테스트로 검증했다.
- **테스트를 통과해야만 배포된다.** backend · frontend · ai-service 검사와 통합 검사(docker compose)를 모두 통과해야 `main` 머지가 EC2 자동 배포로 이어진다.
- **운영 DB는 Amazon RDS PostgreSQL 16(+pgvector)** 이고, 서비스는 HTTPS(Let's Encrypt)로 운영한다.

</details>

<br>

<a name="features"></a>
<h2 align="center">🧩 핵심 기능</h2>

```mermaid
flowchart LR
    A["📷 사진·영수증 인식"] --> B["🧊 냉장고 재고"] --> C["🛡️ 알레르기 필터"] --> D["🤖 자체 LLM + RAG"] --> E["✅ 서버 검증"]
```

<table>
  <tr>
    <td width="50%" valign="top">
      <h3>🤖 자체 LLM 레시피</h3>
      <b>외부 AI API 없이</b> 3끼·15분 요리 생성<br>
      FastAPI · Spring 2중 검증<br>
      RAG + LangGraph 재시도<br>
      실패하면 검수 레시피로 대체
    </td>
    <td width="50%" valign="top">
      <h3>📷 냉장고 인식</h3>
      <b>사진 인식</b> Top-1 82.9% · Top-3 93.7%<br>
      <b>영수증 OCR</b> 품목 F1 0.818 <sub>(목표 0.85 미달)</sub><br>
      <b>소비기한</b> 공공 기준표 권장 날짜<br>
      확인 후 입고
    </td>
  </tr>
  <tr>
    <td valign="top">
      <h3>🛡️ 알레르기 필터</h3>
      고시 23종 선택 + 직접 입력<br>
      연결 재료까지 추천에서 제외<br>
      <b>AI 추천 통과 7% → 100%</b><br>
      <sub>밀·알류 계정, 합성 요청 기준</sub>
    </td>
    <td valign="top">
      <h3>🏋️ 운동 루틴·자세 판별</h3>
      <b>규칙 엔진</b>이 요일별 루틴 생성<br>
      영상 대신 관절 좌표만 전송<br>
      41종 자세 판정 · 평균 정확도 0.778<br>
      완료 기록 · 주간 현황
    </td>
  </tr>
  <tr>
    <td valign="top">
      <h3>🔍 통합 검색</h3>
      회원 데이터 6개 대상을 한 번에<br>
      비로그인은 레시피·운동<br>
      재료 별칭까지 넓혀 검색
    </td>
    <td valign="top">
      <h3>📊 대시보드·계정</h3>
      오늘의 식단·섭취·운동 요약<br>
      임박 재료 · 부족분 안내<br>
      이메일 인증 · 소셜 로그인
    </td>
  </tr>
</table>

<details>
<summary><b>기능별 상세 설명 보기</b></summary>

<br>

> 수치는 중간보고(v36)의 검증 결과이며, 측정하지 않은 항목은 측정하지 않았다고 적었다.

#### 1. 자체 LLM 레시피 추천
- 자체 LLM(Ollama, gemma4:e2b)으로 외부 AI API 없이 하루 3끼와 15분 요리를 만든다. Colab T4 10건 비교 평가에서 평균 2.4초, 제외 재료 위반 0건으로 1위여서 채택했다.
- AI 서비스(FastAPI)가 1차, Spring이 2차로 검증하고, 실패한 끼니는 검수 레시피 2,481개로 대체한다.
- 알레르기 계정에는 검수 레시피 최대 3건을 참고 자료로 주는 RAG와, 검증에서 떨어진 응답을 이유와 함께 한 번 더 만드는 LangGraph 재시도를 적용했다.
- 운영의 AI는 팀 GPU PC 연결에 의존한다. 끊기면 하루 식단은 검수 레시피로, 15분 요리는 오류 안내로 처리한다.

#### 2. 냉장고 인식
- **식재료 사진 인식**: 사진 한 장에서 재료 후보 Top-3(61종)를 제시하고, 사용자가 확인한 뒤 입고한다. 기존 검증셋에서 Top-1 82.9%, Top-3 93.7%.
- **영수증 인식(OCR)**: 품목·포장 규격·구매 수량을 읽어 입고량을 제안한다. 근거가 없는 수량은 빈칸으로 두고, 합성 영수증 55장 평가에서 품목 추출 F1은 0.818로 목표(0.85)에 못 미쳤다.
- **소비기한 안내**: 공공 기준표로 59종 중 50종은 조건부 권장 날짜를, 9종은 제품 표시 확인 같은 안내를 제시한다. 저장할 때 서버가 다시 확인한다.

#### 3. 알레르기 필터
- 식약처 고시 알레르기 23종(현행 19 + 개정 예고 4)을 검색·선택하고, 고시 밖 항목과 제외 재료는 직접 입력한다.
- 연결 재료까지 추천에서 뺀다(예: 간장 → 밀 '확인 필요'). 레시피 상세에는 포함/확인 필요 경고와 이유를 보여 준다.
- 알레르기 판정은 ML·LLM이 아니라 고시 기준 사전과 서버 검사로 한다. LLM 응답도 Spring이 한 번 더 검사한다.
- 밀·알류 알레르기 계정에서 AI 추천이 서버 검사를 통과해 나가는 끼니가 7% → 100%로 늘었고, 달걀 사용 50% → 0%, 간장 사용 53% → 0%가 됐다(합성 요청 기준).

#### 4. 운동 루틴·자세 판별
- 목표·장비·부상·시간에 맞는 요일별 루틴을 **규칙 엔진**이 만들고 서버가 검증한다(LLM은 쓰지 않는다). 문장으로 그날 세션을 조정하고, 완료 기록과 주간 현황을 남긴다.
- 자세 피드백은 영상을 서버로 보내지 않고 기기에서 관절 좌표만 보내 41종 운동의 반복 수와 조건별 자세를 판정한다. 외부 평가 평균 정확도는 0.778이다.
- 자세 분석은 `AI_POSE_ENABLED`(기본 꺼짐)와 추론 PC 연결이 있어야 동작한다.

#### 5. 통합 검색
- 회원 데이터 6개 대상(비로그인은 레시피·운동)을 한 번에 검색한다. 검색어는 정리하고 와일드카드는 이스케이프하며, 같은 재료의 이름과 별칭까지 넓혀 찾는다.

</details>

<br>

<a name="stack"></a>
<h2 align="center">🛠 기술 스택</h2>

<div align="center">

**Frontend**<br>
![React](https://img.shields.io/badge/React_19-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?style=for-the-badge&logo=javascript&logoColor=black)
![Vite](https://img.shields.io/badge/Vite-646CFF?style=for-the-badge&logo=vite&logoColor=white)
![TanStack Query](https://img.shields.io/badge/TanStack_Query-FF4154?style=for-the-badge&logo=reactquery&logoColor=white)
![Zustand](https://img.shields.io/badge/Zustand-4B3832?style=for-the-badge)

**Backend**<br>
![Java](https://img.shields.io/badge/Java_21-E76F00?style=for-the-badge&logo=openjdk&logoColor=white)
![Spring Boot](https://img.shields.io/badge/Spring_Boot_3.5-6DB33F?style=for-the-badge&logo=springboot&logoColor=white)
![Spring Security](https://img.shields.io/badge/Spring_Security_JWT-6DB33F?style=for-the-badge&logo=springsecurity&logoColor=white)
![JPA](https://img.shields.io/badge/JPA-59666C?style=for-the-badge&logo=hibernate&logoColor=white)
![Flyway](https://img.shields.io/badge/Flyway-CC0200?style=for-the-badge&logo=flyway&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL_16_+_pgvector-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)

**AI**<br>
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Ollama](https://img.shields.io/badge/Ollama_gemma4:e2b-000000?style=for-the-badge&logo=ollama&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C?style=for-the-badge&logo=langchain&logoColor=white)
![RAG](https://img.shields.io/badge/RAG-검수_레시피_참고-2f8f5b?style=for-the-badge)
![bge-m3](https://img.shields.io/badge/bge--m3_검색-구현,_운영_미적용-9e9e9e?style=for-the-badge)

**Infra · CI/CD · 협업**<br>
![AWS EC2](https://img.shields.io/badge/AWS_EC2-FF9900?style=for-the-badge)
![Amazon RDS](https://img.shields.io/badge/Amazon_RDS-527FFF?style=for-the-badge)
![Docker](https://img.shields.io/badge/Docker_Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![Nginx](https://img.shields.io/badge/Nginx-009639?style=for-the-badge&logo=nginx&logoColor=white)
![Let's Encrypt](https://img.shields.io/badge/Let's_Encrypt-003A70?style=for-the-badge&logo=letsencrypt&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-2088FF?style=for-the-badge&logo=githubactions&logoColor=white)
![Jira](https://img.shields.io/badge/Jira-0052CC?style=for-the-badge&logo=jira&logoColor=white)

</div>

```mermaid
flowchart LR
    U["브라우저"] -->|HTTPS 80·443| N["Nginx<br>정적 파일 · /api 전달"]
    N --> S["Spring Boot"]
    S --> DB[("PostgreSQL<br>Amazon RDS")]
    S -->|추천 요청 · 응답 재검증| AI["FastAPI AI 서비스"]
    AI --> GPU["팀 GPU PC<br>Ollama · 인식"]
```

<br>

<a name="team"></a>
<h2 align="center">👥 팀 구성</h2>

<p align="center"><sub>6인 팀 프로젝트 · 2026-11-16 ~ 12-11 · WBS(2026-12-08) 담당 기준</sub></p>

| 팀원 | 역할 | 이번 프로젝트에서 맡은 일 |
|---|---|---|
| **김영현** | PL | 시스템 설계, PostgreSQL·RDS, EC2·HTTPS·CI/CD, 원격 GPU 연결, 알레르기 필터, 통합 검색 API |
| 백가연 | PM | 요구사항·UI 설계, 인수 시나리오·검수, 화면 연결·대시보드 화면, 식단·LLM 레시피 |
| 김수현 | 냉장고 · DL | 재고 관리, 식재료 사진 인식, 영수증 인식, 소비기한 예측, 학습 데이터 |
| 박희진 | LLM · AI 연동 | 자체 LLM 서빙·레시피 생성, 검색 참고 자료(RAG)·임베딩, 식단·장보기·조리 연동 |
| 유지훈 | 운동 · 자세 판별 | 운동 규칙 엔진, 자세 판별 모델·API·화면, AI 서비스 FastAPI 전환 |
| 최원석 | 계정 · 대시보드 | 인증·소셜 로그인·프로필, 운동 문장 해석·기록, 대시보드 API |

<details>
<summary><b>김영현(PL)이 한 일 보기</b></summary>

<br>

- PRD·TRD·SDD 설계 문서를 개정하고, 결정 항목과 Jira 이슈를 연결해 추적했다.
- PostgreSQL 16(+pgvector)·Amazon RDS 환경과 Flyway 마이그레이션을 구성했다.
- EC2·Docker·Nginx·HTTPS 운영 구성과, 원격 GPU PC를 잇는 역방향 SSH 터널 연결을 맡았다.
- 알레르기 필터링과 통합 검색 API를 구현하고, 검수 레시피를 정비했다.
- 운영 반영을 맡아 머지 전에 운영 DB 스냅샷을 만들었다.

</details>

<br>

<a name="schedule"></a>
<h2 align="center">📅 일정</h2>

<p align="center"><sub>2026-11-16 ~ 12-11 · WBS(2026-12-08) 계획 기준 · 완료일 포함</sub></p>

```mermaid
%%{init: {"gantt": {"leftPadding": 120, "barHeight": 22, "barGap": 6, "topPadding": 44, "fontSize": 12, "sectionFontSize": 13, "gridLineStartPadding": 30}}}%%
gantt
    dateFormat YYYY-MM-DD
    axisFormat %m/%d
    tickInterval 1week
    weekday monday
    todayMarker off

    section 1단계 기획·설계
    착수 산출물            :a1, 2026-11-16, 2026-11-21
    분석                   :a2, 2026-11-16, 2026-11-19
    설계                   :a3, 2026-11-16, 2026-11-21
    결정 항목 D14–D20      :a4, 2026-11-18, 2026-11-28
    개발 환경              :a5, 2026-11-17, 2026-11-21

    section 2단계 핵심 기능
    데이터 구축            :b1, 2026-11-16, 2026-12-02
    인증·프로필            :b2, 2026-11-17, 2026-11-28
    냉장고·재고            :b3, 2026-11-17, 2026-11-28
    자체 LLM·RAG           :b4, 2026-11-17, 2026-12-02
    냉장고 DL              :b5, 2026-11-23, 2026-11-28
    식단·장보기·조리       :b6, 2026-11-23, 2026-12-02
    운동·자세 판별         :b7, 2026-11-23, 2026-11-28
    알레르기 필터          :b8, 2026-11-26, 2026-12-03
    통합 검색              :b9, 2026-11-27, 2026-12-03

    section 3단계 통합·연동
    화면·API 연결          :c1, 2026-11-30, 2026-12-03
    대시보드               :c2, 2026-11-30, 2026-12-03
    AI·DL 연동             :c3, 2026-11-30, 2026-12-03
    운영 환경 연동         :c4, 2026-11-30, 2026-12-03

    section 4단계 테스트·배포
    단위·통합 테스트       :d1, 2026-12-02, 2026-12-04
    성능·장애 검증         :d2, 2026-12-07, 2026-12-09
    FastAPI 전환           :d3, 2026-12-07, 2026-12-09
    사용자 검수            :d4, 2026-12-07, 2026-12-10
    배포·스모크            :d5, 2026-12-10, 2026-12-11
    최종 시연              :milestone, d6, 2026-12-11, 0d
```

<br>

<a name="pipeline"></a>
<h2 align="center">🔁 작업 파이프라인</h2>

<p align="center">
  <img src="docs/images/work-pipeline.png" alt="MealFit 작업 파이프라인: 기획, 설계, 개발, CI 검사, CD 배포, 테스트·운영" width="100%">
</p>

<p align="center">테스트에서 찾은 문제는 Jira 이슈로 등록해 <b>설계 단계로 되돌립니다.</b></p>

<br>

<a name="cicd"></a>
<h2 align="center">🚀 CI/CD 파이프라인</h2>

<p align="center"><code>main</code>에 머지되면 테스트와 통합 검사를 거쳐 EC2에 자동 배포됩니다. 전체 약 6분.</p>

```mermaid
flowchart LR
    M["main 머지"] --> T["① 병렬 검사<br>backend · frontend · ai-service"]
    T --> I["② 통합 검사<br>docker compose"]
    I --> D["③ EC2 배포"]
    D --> H["④ 배포 확인"]
    T -.실패.-> X["배포 중단"]
    I -.실패.-> X
```

<div align="center">

| 이벤트 | 테스트 | 배포 |
|---|:---:|:---:|
| PR (`main` 대상) | ✅ | ❌ |
| `main` push (PR 머지) | ✅ | ✅ 테스트 통과 시 |
| 수동 실행 (Run workflow) | ✅ | ✅ 다시 배포할 때 |

</div>

<details>
<summary><b>배포 규칙 · 한계 보기</b></summary>

<br>

| 단계 | 내용 |
|---|---|
| 1. 병렬 검사 | backend 테스트 · frontend lint·build · ai-service 테스트 |
| 2. 통합 검사 | 운영과 같은 구성으로 전체 컨테이너를 띄워 화면·API 응답 확인(`main` 대상 PR·push). PostgreSQL 마이그레이션·엔티티 검증은 backend 테스트에서 수행 |
| 3. 배포 | EC2에서 최신 코드를 받아 Docker Compose로 다시 띄움 |
| 4. 배포 확인 | 서버 화면·API 응답을 직접 확인한 뒤 완료로 판단 |

- **테스트를 통과해야만 배포된다.** 검사가 하나라도 실패하면 배포 단계로 넘어가지 않는다.
- **`main`에는 `develop` 또는 hotfix 브랜치의 PR만 받는다.** 다른 브랜치에서 온 PR은 검사에서 막는다.
- **운영 반영은 PL이 맡는다.** 머지 전에 운영 DB(RDS) 스냅샷을 만들고 최근 3개만 남긴다.
- **DB 변경은 Flyway로 관리한다.** `main`에 머지되는 순간 새 마이그레이션이 운영 DB에 적용되므로, 이미 머지된 마이그레이션 파일은 수정하지 않는다.
- **한계:** 헬스체크가 실패해도 이미 새 컨테이너로 교체된 뒤라 직전 버전으로 자동 복구되지는 않는다. 실패하면 서버 로그를 확인해 바로 수정한다.

</details>
