package com.mealfit.domain.recipe.embedding;

import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * 레시피 검색(LLM-02) 설정. 기본 꺼짐 — 임베딩 모델은 팀 GPU PC에서 돌고, 켜는 시점은 PL이 정한다 (AI_RECIPE_SEARCH_ENABLED=true).
 *
 * @param modelVersion 저장·검색에 쓰는 임베딩 모델 버전(ai-service EMBEDDING_MODEL_VERSION과 같아야 한다). 바꾸면 전체를 다시 임베딩한다
 * @param batchSize    ai-service에 한 번에 보내는 문장 수 (ai-service 한도 32)
 * @param vectorTopK   질의 벡터와 가까운 레시피를 몇 건까지 후보로 가져올지 (그 뒤 알레르기·재고 규칙으로 다시 거른다)
 * @param queryTimeout 질의 임베딩을 기다리는 최대 시간. 사용자 요청 중에 부르므로 짧게 둔다 (넘기면 1단계로 대체)
 * @param circuitOpen  질의 임베딩이 실패하면 이 시간 동안 벡터 검색을 건너뛴다 (GPU PC가 꺼져 있을 때 매 요청이 기다리지 않게)
 */
@ConfigurationProperties(prefix = "ai.recipe-search")
public record RecipeSearchProperties(
        @DefaultValue("false") boolean enabled,
        @DefaultValue("bge-m3") String modelVersion,
        @DefaultValue("16") int batchSize,
        @DefaultValue("1m") Duration indexInitialDelay,
        @DefaultValue("30m") Duration indexInterval,
        @DefaultValue("60") int vectorTopK,
        @DefaultValue("2s") Duration queryTimeout,
        @DefaultValue("60s") Duration circuitOpen
) {
    public RecipeSearchProperties {
        batchSize = Math.max(1, Math.min(batchSize, 32));
        vectorTopK = Math.max(1, Math.min(vectorTopK, 200));
    }
}
