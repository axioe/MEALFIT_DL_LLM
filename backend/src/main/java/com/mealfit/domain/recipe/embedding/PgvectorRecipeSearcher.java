package com.mealfit.domain.recipe.embedding;

import java.time.Clock;
import java.util.List;
import java.util.concurrent.atomic.AtomicLong;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

/**
 * pgvector 코사인 거리로 가까운 공용 레시피를 찾는다. 알레르기·제외 재료는 여기서 걸러 내지 않는다 —
 * 호출한 ReferenceRecipeRetriever가 기존 규칙(IngredientRestriction)으로 다시 걸러 내므로 후보를 넉넉히(topK) 가져온다.
 * 질의 임베딩이 실패하면 circuitOpen 동안 검색을 건너뛴다. GPU PC가 꺼져 있어도 요청이 매번 기다리지 않는다.
 */
@Slf4j
@Component
@ConditionalOnProperty(prefix = "ai.recipe-search", name = "enabled", havingValue = "true")
public class PgvectorRecipeSearcher implements RecipeVectorSearcher {

    private final JdbcTemplate jdbc;
    private final RecipeEmbeddingClient client;
    private final RecipeSearchProperties properties;
    private final Clock clock;
    private final AtomicLong openUntilMillis = new AtomicLong();

    @Autowired
    public PgvectorRecipeSearcher(JdbcTemplate jdbc, RecipeEmbeddingClient client, RecipeSearchProperties properties) {
        this(jdbc, client, properties, Clock.systemUTC());
    }

    PgvectorRecipeSearcher(JdbcTemplate jdbc, RecipeEmbeddingClient client, RecipeSearchProperties properties, Clock clock) {
        this.jdbc = jdbc;
        this.client = client;
        this.properties = properties;
        this.clock = clock;
    }

    @Override
    public List<Long> similarRecipeIds(String query) {
        if (query == null || query.isBlank() || clock.millis() < openUntilMillis.get()) {
            return List.of();
        }
        try {
            float[] vector = client.embedQuery(query);
            return jdbc.queryForList("""
                    select e.recipe_id
                    from recipe_embeddings e join recipes r on r.id = e.recipe_id
                    where e.model_version = ?
                      and r.user_id is null and r.source in ('SEED', 'LOCAL_FALLBACK')
                    order by e.embedding <=> cast(? as vector)
                    limit ?
                    """, Long.class, properties.modelVersion(), RecipeEmbeddingRepository.toLiteral(vector), properties.vectorTopK());
        } catch (RuntimeException failure) {
            openUntilMillis.set(clock.millis() + properties.circuitOpen().toMillis());
            log.warn("레시피 벡터 검색을 건너뜁니다({}초 동안 1단계 규칙 사용): {}", properties.circuitOpen().toSeconds(), failure.getMessage());
            return List.of();
        }
    }
}
