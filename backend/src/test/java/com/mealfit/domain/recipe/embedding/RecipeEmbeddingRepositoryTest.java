package com.mealfit.domain.recipe.embedding;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;

class RecipeEmbeddingRepositoryTest {

    @Test
    void 벡터를_pgvector_입력_형식으로_바꾼다() {
        assertThat(RecipeEmbeddingRepository.toLiteral(new float[] {0.5f, -1f, 0f})).isEqualTo("[0.5,-1.0,0.0]");
    }
}
