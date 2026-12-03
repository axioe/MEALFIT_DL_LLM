package com.mealfit.integration;

import static org.assertj.core.api.Assertions.assertThat;

import com.mealfit.domain.recipe.embedding.RecipeEmbeddingClient;
import com.mealfit.domain.recipe.embedding.RecipeEmbeddingRepository;
import com.mealfit.domain.recipe.embedding.RecipeEmbeddingSource;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.transaction.annotation.Transactional;

/** 실제 PostgreSQL(pgvector)에서 레시피 임베딩 저장·갱신·유사도 조회를 확인한다. PG_TEST_URL이 있을 때만 돈다 (CI backend 작업). */
@SpringBootTest
@ActiveProfiles("test")
@EnabledIfEnvironmentVariable(named = "PG_TEST_URL", matches = ".+")
@Transactional
class RecipeEmbeddingPostgresTest {

    @DynamicPropertySource
    static void postgres(DynamicPropertyRegistry registry) {
        registry.add("spring.datasource.url", () -> System.getenv("PG_TEST_URL"));
        registry.add("spring.datasource.username", () -> System.getenv().getOrDefault("PG_TEST_USERNAME", "mealfit"));
        registry.add("spring.datasource.password", () -> System.getenv().getOrDefault("PG_TEST_PASSWORD", "mealfit"));
        registry.add("spring.datasource.driver-class-name", () -> "org.postgresql.Driver");
    }

    @Autowired
    private JdbcTemplate jdbc;
    @Autowired
    private RecipeEmbeddingRepository repository;
    @Autowired
    private RecipeEmbeddingSource source;
    @Autowired
    private com.mealfit.domain.recipe.embedding.RecipeSearchProperties properties;

    private static float[] unit(int axis) {
        float[] vector = new float[RecipeEmbeddingClient.DIMENSION];
        vector[axis] = 1f;
        return vector;
    }

    @Test
    void 공용_레시피를_문장과_해시로_읽는다() {
        var documents = source.load();
        assertThat(documents).isNotEmpty();
        assertThat(documents.get(0).text()).startsWith("요리명: ");
        assertThat(documents.get(0).contentHash()).hasSize(64);
    }

    @Test
    void 저장하고_다시_저장하면_갱신하며_코사인_거리로_가장_가까운_레시피를_찾는다() {
        var ids = jdbc.queryForList("select id from recipes where user_id is null order by id limit 2", Long.class);
        assertThat(ids).hasSize(2);
        String hash = "a".repeat(64);
        repository.upsert(ids.get(0), "bge-m3", hash, unit(0));
        repository.upsert(ids.get(1), "bge-m3", hash, unit(1));
        repository.upsert(ids.get(1), "bge-m3", "b".repeat(64), unit(1)); // 갱신

        var stored = repository.findAllStored();
        assertThat(stored.get(ids.get(1)).contentHash()).isEqualTo("b".repeat(64));
        assertThat(jdbc.queryForObject("select count(*) from recipe_embeddings", Integer.class)).isEqualTo(2);

        Long nearest = jdbc.queryForObject(
                "select recipe_id from recipe_embeddings order by embedding <=> cast(? as vector) limit 1",
                Long.class, "[" + "1," + "0,".repeat(RecipeEmbeddingClient.DIMENSION - 2) + "0]");
        assertThat(nearest).isEqualTo(ids.get(0));
    }

    @Test
    void 검색_질의는_공용_레시피_안에서_가까운_순서로_ID를_돌려준다() {
        var ids = jdbc.queryForList("select id from recipes where user_id is null order by id limit 2", Long.class);
        repository.upsert(ids.get(0), properties.modelVersion(), "a".repeat(64), unit(0));
        repository.upsert(ids.get(1), properties.modelVersion(), "a".repeat(64), unit(1));
        var searcher = new com.mealfit.domain.recipe.embedding.PgvectorRecipeSearcher(jdbc,
                new RecipeEmbeddingClient() {
                    @Override public EmbeddingBatch embed(java.util.List<String> texts) { throw new UnsupportedOperationException(); }
                    @Override public float[] embedQuery(String text) { return unit(1); }
                }, properties);
        // 다른 모델 버전으로 저장된 행은 검색에서 빠지는지도 함께 본다
        assertThat(searcher.similarRecipeIds("재료: 두부")).containsExactly(ids.get(1), ids.get(0));
    }
}
