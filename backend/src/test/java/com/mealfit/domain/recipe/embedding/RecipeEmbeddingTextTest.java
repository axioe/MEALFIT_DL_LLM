package com.mealfit.domain.recipe.embedding;

import static org.assertj.core.api.Assertions.assertThat;

import com.mealfit.domain.mealplan.entity.MealType;
import com.mealfit.domain.recipe.entity.Recipe;
import com.mealfit.domain.recipe.entity.RecipeSource;
import java.math.BigDecimal;
import java.util.List;
import org.junit.jupiter.api.Test;

class RecipeEmbeddingTextTest {

    private static Recipe recipe(String name, String description) {
        Recipe recipe = Recipe.builder().name(name).description(description).servingSize(1).cookTimeMin(15)
                .nutritionEstimated(true).source(RecipeSource.LOCAL_FALLBACK).mealType(MealType.DINNER)
                .steps(List.of("끓인다", "먹는다")).build();
        recipe.addIngredient(" 두부 ", new BigDecimal("1"), "모");
        recipe.addIngredient("된장", new BigDecimal("10"), "g");
        recipe.addIngredient("두부", new BigDecimal("1"), "모"); // 중복 재료명은 한 번만
        return recipe;
    }

    @Test
    void 요리명_재료_조리시간_분류_설명만_담고_조리단계는_넣지_않는다() {
        String text = RecipeEmbeddingText.of(recipe("두부 된장찌개", "담백한 찌개"));
        assertThat(text).isEqualTo("요리명: 두부 된장찌개\n재료: 두부, 된장\n조리 시간: 15분\n분류: 저녁\n설명: 담백한 찌개");
        assertThat(text).doesNotContain("끓인다");
    }

    @Test
    void 설명이_길면_잘라_쓰고_없으면_줄을_넣지_않는다() {
        assertThat(RecipeEmbeddingText.of(recipe("a", null))).doesNotContain("설명:");
        String longText = RecipeEmbeddingText.of(recipe("a", "가".repeat(500)));
        assertThat(longText.substring(longText.indexOf("설명: ") + 4)).hasSize(RecipeEmbeddingText.MAX_DESCRIPTION);
    }

    @Test
    void 같은_문장은_같은_해시이고_문장이_바뀌면_해시가_바뀐다() {
        String first = RecipeEmbeddingText.of(recipe("두부 된장찌개", "담백한 찌개"));
        assertThat(RecipeEmbeddingText.hash(first)).hasSize(64).isEqualTo(RecipeEmbeddingText.hash(first));
        assertThat(RecipeEmbeddingText.hash(first))
                .isNotEqualTo(RecipeEmbeddingText.hash(RecipeEmbeddingText.of(recipe("두부 김치찌개", "담백한 찌개"))));
    }
}
