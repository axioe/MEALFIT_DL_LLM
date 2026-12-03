package com.mealfit.domain.recipe.embedding;

import com.mealfit.domain.recipe.entity.Recipe;
import com.mealfit.domain.recipe.entity.RecipeIngredient;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.LinkedHashSet;
import java.util.stream.Collectors;

/**
 * 임베딩에 넣는 레시피 문장 (SDD 6.6): 요리명, 재료명 목록, 조리 시간, 분류, 짧은 설명. 조리 단계 전문은 넣지 않는다.
 * 같은 문장이면 같은 해시가 나와, 바뀐 레시피만 다시 임베딩한다.
 */
public final class RecipeEmbeddingText {

    static final int MAX_DESCRIPTION = 200;

    private RecipeEmbeddingText() {
    }

    public static String of(Recipe recipe) {
        String ingredients = recipe.getIngredients().stream().map(RecipeIngredient::getIngredientName)
                .map(String::strip).filter(name -> !name.isEmpty())
                .collect(Collectors.toCollection(LinkedHashSet::new)).stream().collect(Collectors.joining(", "));
        StringBuilder text = new StringBuilder("요리명: ").append(recipe.getName().strip())
                .append("\n재료: ").append(ingredients)
                .append("\n조리 시간: ").append(recipe.getCookTimeMin()).append("분");
        String category = category(recipe);
        if (!category.isEmpty()) {
            text.append("\n분류: ").append(category);
        }
        String description = firstNonBlank(recipe.getDescription(), recipe.getRecommendationReason());
        if (!description.isEmpty()) {
            text.append("\n설명: ").append(description.length() > MAX_DESCRIPTION
                    ? description.substring(0, MAX_DESCRIPTION) : description);
        }
        return text.toString();
    }

    public static String hash(String text) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException impossible) {
            throw new IllegalStateException(impossible);
        }
    }

    private static String category(Recipe recipe) {
        String slot = null;
        if (recipe.getMealSlot() != null) {
            slot = switch (recipe.getMealSlot()) {
                case BREAKFAST -> "아침";
                case LUNCH_DINNER -> "점심·저녁";
            };
        } else if (recipe.getMealType() != null) {
            slot = switch (recipe.getMealType()) {
                case BREAKFAST -> "아침";
                case LUNCH -> "점심";
                case DINNER -> "저녁";
            };
        }
        String dish = recipe.getDishType() == null ? "" : recipe.getDishType().strip();
        if (!dish.isEmpty() && slot != null) {
            return dish + " · " + slot;
        }
        return !dish.isEmpty() ? dish : slot == null ? "" : slot;
    }

    private static String firstNonBlank(String... values) {
        for (String value : values) {
            if (value != null && !value.isBlank()) {
                return value.strip();
            }
        }
        return "";
    }
}
