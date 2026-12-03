package com.mealfit.domain.recipe.embedding;

import java.util.HashMap;
import java.util.Map;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

/**
 * recipe_embeddings(V8, PostgreSQL 전용) 읽기·쓰기. JPA 엔티티 대신 JDBC로 다뤄 H2 테스트·ddl-auto=validate에 영향이 없다.
 * 이 저장소는 ai.recipe-search.enabled=true(PostgreSQL)일 때만 호출한다.
 */
@Repository
@RequiredArgsConstructor
public class RecipeEmbeddingRepository {

    public record Stored(String modelVersion, String contentHash) {
    }

    private final JdbcTemplate jdbc;

    public Map<Long, Stored> findAllStored() {
        Map<Long, Stored> stored = new HashMap<>();
        jdbc.query("select recipe_id, model_version, content_hash from recipe_embeddings",
                rs -> {
                    stored.put(rs.getLong("recipe_id"), new Stored(rs.getString("model_version"), rs.getString("content_hash")));
                });
        return stored;
    }

    public void upsert(long recipeId, String modelVersion, String contentHash, float[] vector) {
        jdbc.update("""
                insert into recipe_embeddings(recipe_id, model_version, content_hash, embedding, created_at, updated_at)
                values (?, ?, ?, cast(? as vector), current_timestamp, current_timestamp)
                on conflict (recipe_id) do update
                   set model_version = excluded.model_version, content_hash = excluded.content_hash,
                       embedding = excluded.embedding, updated_at = current_timestamp
                """, recipeId, modelVersion, contentHash, toLiteral(vector));
    }

    /** pgvector 입력 형식: [0.1,0.2,...] */
    static String toLiteral(float[] vector) {
        StringBuilder literal = new StringBuilder("[");
        for (int i = 0; i < vector.length; i++) {
            if (i > 0) {
                literal.append(',');
            }
            literal.append(vector[i]);
        }
        return literal.append(']').toString();
    }
}
