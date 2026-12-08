# 레시피 검색(RAG 2단계) 운영 켜기 절차

RAG 2단계(bge-m3 임베딩 + pgvector 검색)는 기본 꺼짐이다(`AI_RECIPE_SEARCH_ENABLED=false`).
2026-12-03 현재 운영은 꺼져 있고 `recipe_embeddings`는 비어 있다. 설계는 SDD 6.6, TRD 05장 AI-01을 본다.

## 구조 (켠 뒤)

```
Spring(EC2) ── /ai/embeddings ──> ai-service(EC2) ──(RECOGNITION_BASE_URL, 역방향 SSH 터널)──> 팀 GPU PC의 ai-service(bge-m3)
     │
     └─ pgvector(RDS) 코사인 상위 60건 → Java 규칙으로 거름 → 참고 레시피 최대 3건
```

- 운영 EC2 이미지에는 모델·torch가 없다. 임베딩은 팀 GPU PC에서만 만들고, EC2 ai-service는 인식 서비스와 같은 터널(`RECOGNITION_BASE_URL`)로 위임한다.
- GPU PC가 꺼져 있거나 위임이 실패하면 ai-service가 503(EMB_001)을 주고, Spring은 1단계(재료 겹침)로 되돌아간다.

## 켜기 전 확인

1. **GPU PC ai-service가 최신인가** — `POST /ai/embeddings`가 있는 버전(develop 2026-12-03 이후)이어야 한다.
2. **GPU PC 환경** — `requirements-embedding.txt`(torch, sentence-transformers)를 설치하고 `EMBEDDING_MODEL`(bge-m3 모델 이름 또는 경로), `EMBEDDING_DEVICE`(예: cuda)를 설정한다.
3. **GPU PC에서 직접 호출** — 아래가 `dimension: 1024`와 (N, 1024) 모양의 벡터를 돌려줘야 한다.
   ```
   curl -s -X POST http://127.0.0.1:18000/ai/embeddings -H "Content-Type: application/json" -d '{"texts":["두부 김치"]}'
   ```
4. **터널** — EC2에서 `RECOGNITION_BASE_URL`(예: `http://172.17.0.1:18000`)이 이미 인식·자세 판정에 쓰이고 있어야 한다. 새 터널은 필요 없다.
5. **배포된 compose에 플래그가 있는가** — `docker-compose.prod.yml`의 backend에 `AI_RECIPE_SEARCH_ENABLED`, `AI_EMBEDDING_MODEL_VERSION`이 있어야 서버 `.env` 값이 컨테이너에 전달된다.

## 켜기

1. 서버 `.env`에 `AI_RECIPE_SEARCH_ENABLED=true`를 넣는다(비밀 값이 아니지만 운영 값은 서버 `.env`에만 둔다).
   `AI_EMBEDDING_MODEL_VERSION`은 ai-service의 `EMBEDDING_MODEL_VERSION`(기본 `bge-m3`)과 같아야 한다. 바꾸면 전체를 다시 임베딩한다.
2. backend 컨테이너를 다시 만든다(`docker compose -f docker-compose.prod.yml up -d backend`).
3. 색인은 서버 시작 1분 뒤부터 30분 간격으로, 내용(content_hash)이 바뀐 레시피만 16건씩 임베딩한다.

## 켠 뒤 확인

- **색인 로그**: backend 로그에 `레시피 임베딩 색인 완료: total=… embedded=… model=bge-m3`가 나오는지 본다. `색인 중단(다음 실행에서 이어 감)`이 나오면 GPU PC 응답을 확인하고 다음 실행(30분 뒤)을 기다린다.
- **저장 개수**: `select count(*) from recipe_embeddings where model_version = 'bge-m3';` 가 공용 검수 레시피 수(`recipes.user_id is null`, 출처 SEED·LOCAL_FALLBACK)와 같아지는지 본다.
- **검색 폴백**: `레시피 벡터 검색을 건너뜁니다` 경고가 반복되면 질의 임베딩이 2초 안에 오지 않는 것이다(아래 주의 참고).
- **동작**: 알레르기·제외 재료가 있는 계정으로 하루 식단을 만들고, 제한 재료가 든 메뉴가 없는지 확인한다.
- **품질 지표**(recall@5, 검색 p95 300ms 이하, 제한 재료 결과 0건)는 아직 측정하지 않았다. 측정 전에는 "검증됨"이라고 쓰지 않는다.

## 주의

- GPU PC에서 bge-m3를 처음 읽을 때 약 60초가 걸린다(박희진 측정 60.68초, 이후 6.25초). 질의 임베딩은 Spring이 2초만 기다리므로 모델이 읽히기 전의 첫 요청은 1단계로 대체되고, 이후 60초 동안 벡터 검색을 건너뛴다. 켜기 전에 3번 호출로 모델을 미리 읽어 두면 이 구간을 피할 수 있다.
- GPU PC가 꺼지면 색인과 질의 임베딩이 모두 멈추고 1단계로 동작한다. 장애는 아니다.
- 적용 대상은 알레르기·제외 재료가 있는 사용자뿐이다. 제한이 없는 계정은 켜도 참고 자료 없이 생성한다.

## 끄기(되돌리기)

`AI_RECIPE_SEARCH_ENABLED=false`로 바꾸고 backend를 다시 만들면 1단계로 돌아간다. `recipe_embeddings` 데이터는 남아 있으며 다시 켜면 이어서 쓴다.
