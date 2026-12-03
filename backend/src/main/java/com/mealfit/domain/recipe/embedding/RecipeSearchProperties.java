package com.mealfit.domain.recipe.embedding;

import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * 레시피 검색(LLM-02) 설정. 기본 꺼짐 — 임베딩 모델은 팀 GPU PC에서 돌고, 켜는 시점은 PL이 정한다 (AI_RECIPE_SEARCH_ENABLED=true).
 *
 * @param modelVersion 저장·검색에 쓰는 임베딩 모델 버전(ai-service EMBEDDING_MODEL_VERSION과 같아야 한다). 바꾸면 전체를 다시 임베딩한다
 * @param batchSize    ai-service에 한 번에 보내는 문장 수 (ai-service 한도 32)
 */
@ConfigurationProperties(prefix = "ai.recipe-search")
public record RecipeSearchProperties(
        @DefaultValue("false") boolean enabled,
        @DefaultValue("bge-m3") String modelVersion,
        @DefaultValue("16") int batchSize,
        @DefaultValue("1m") Duration indexInitialDelay,
        @DefaultValue("30m") Duration indexInterval
) {
    public RecipeSearchProperties {
        batchSize = Math.max(1, Math.min(batchSize, 32));
    }
}
