package com.mealfit.domain.recipe.embedding;

import java.util.List;

/** 문장 → 정규화된 1024차원 벡터. 구현은 ai-service(POST /ai/embeddings, 팀 GPU PC의 bge-m3)를 부른다. */
public interface RecipeEmbeddingClient {

    int DIMENSION = 1024;

    /** @throws IllegalStateException 모델을 쓸 수 없거나(503) 응답이 올바르지 않을 때 */
    EmbeddingBatch embed(List<String> texts);

    record EmbeddingBatch(String model, List<float[]> vectors) {
    }
}
