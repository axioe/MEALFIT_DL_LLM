package com.mealfit.domain.recipe.embedding;

import java.util.List;

/** 문장 → 정규화된 1024차원 벡터. 구현은 ai-service(POST /ai/embeddings, 팀 GPU PC의 bge-m3)를 부른다. */
public interface RecipeEmbeddingClient {

    int DIMENSION = 1024;

    /** @throws IllegalStateException 모델을 쓸 수 없거나(503) 응답이 올바르지 않을 때 */
    EmbeddingBatch embed(List<String> texts);

    /** 질의 1건 임베딩. 사용자 요청 중에 부르므로 구현은 짧은 제한 시간을 쓴다. 기본 구현은 일반 임베딩과 같다. */
    default float[] embedQuery(String text) {
        return embed(List.of(text)).vectors().get(0);
    }

    record EmbeddingBatch(String model, List<float[]> vectors) {
    }
}
