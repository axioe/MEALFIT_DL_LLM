package com.mealfit.domain.recipe.embedding;

import lombok.RequiredArgsConstructor;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Configuration;
import org.springframework.scheduling.annotation.EnableScheduling;
import org.springframework.scheduling.annotation.Scheduled;

/** ai.recipe-search.enabled=true일 때만 주기적으로 색인한다. 꺼져 있으면 이 클래스는 등록되지 않는다. */
@Configuration
@EnableScheduling
@RequiredArgsConstructor
@ConditionalOnProperty(prefix = "ai.recipe-search", name = "enabled", havingValue = "true")
public class RecipeEmbeddingScheduling {

    private final RecipeEmbeddingIndexer indexer;

    @Scheduled(initialDelayString = "${ai.recipe-search.index-initial-delay:1m}",
            fixedDelayString = "${ai.recipe-search.index-interval:30m}")
    public void indexRecipes() {
        indexer.index();
    }
}
