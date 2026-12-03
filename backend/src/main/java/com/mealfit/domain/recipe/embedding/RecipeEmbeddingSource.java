package com.mealfit.domain.recipe.embedding;

import com.mealfit.domain.recipe.entity.Recipe;
import com.mealfit.domain.recipe.repository.RecipeRepository;
import java.util.List;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

/** 임베딩할 공용 레시피를 문장·해시 값으로 읽는다. 짧은 읽기 트랜잭션에서 끝내, ai-service를 기다리는 동안 DB 연결을 잡지 않는다. */
@Component
@RequiredArgsConstructor
public class RecipeEmbeddingSource {

    public record Document(long recipeId, String text, String contentHash) {
    }

    private final RecipeRepository recipeRepository;

    @Transactional(readOnly = true)
    public List<Document> load() {
        return recipeRepository.findAllPublic().stream().map(RecipeEmbeddingSource::toDocument).toList();
    }

    static Document toDocument(Recipe recipe) {
        String text = RecipeEmbeddingText.of(recipe);
        return new Document(recipe.getId(), text, RecipeEmbeddingText.hash(text));
    }
}
