package com.mealfit.domain.recipe.embedding;

import com.mealfit.domain.recipe.embedding.RecipeEmbeddingClient.EmbeddingBatch;
import com.mealfit.domain.recipe.embedding.RecipeEmbeddingRepository.Stored;
import com.mealfit.domain.recipe.embedding.RecipeEmbeddingSource.Document;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Service;

/**
 * 새로 생겼거나 바뀐(문장 해시·모델 버전이 다른) 레시피만 임베딩해 recipe_embeddings에 저장한다 (RAG 2단계 색인).
 * ai-service(팀 GPU PC)가 꺼져 있거나 실패하면 그 자리에서 멈추고 다음 실행에서 이어 간다. 레시피·식단 요청에는 영향을 주지 않는다.
 */
@Slf4j
@Service
@ConditionalOnProperty(prefix = "ai.recipe-search", name = "enabled", havingValue = "true")
@RequiredArgsConstructor
public class RecipeEmbeddingIndexer {

    public record Result(int total, int pending, int embedded, boolean aborted) {
    }

    private final RecipeEmbeddingSource source;
    private final RecipeEmbeddingRepository repository;
    private final RecipeEmbeddingClient client;
    private final RecipeSearchProperties properties;
    private final AtomicBoolean running = new AtomicBoolean();

    public Result index() {
        if (!running.compareAndSet(false, true)) {
            return new Result(0, 0, 0, true); // 이미 실행 중
        }
        try {
            List<Document> documents = source.load();
            Map<Long, Stored> stored = repository.findAllStored();
            List<Document> pending = documents.stream().filter(document -> needsEmbedding(document, stored.get(document.recipeId()))).toList();
            int embedded = 0;
            for (int from = 0; from < pending.size(); from += properties.batchSize()) {
                List<Document> batch = pending.subList(from, Math.min(from + properties.batchSize(), pending.size()));
                EmbeddingBatch result;
                try {
                    result = client.embed(batch.stream().map(Document::text).toList());
                } catch (RuntimeException failure) {
                    log.warn("레시피 임베딩 색인 중단(다음 실행에서 이어 감): embedded={} pending={} reason={}", embedded, pending.size(), failure.getMessage());
                    return new Result(documents.size(), pending.size(), embedded, true);
                }
                if (!properties.modelVersion().equals(result.model()) || result.vectors().size() != batch.size()) {
                    log.warn("레시피 임베딩 색인 중단: 모델 버전 또는 개수가 다릅니다 expected={} actual={}", properties.modelVersion(), result.model());
                    return new Result(documents.size(), pending.size(), embedded, true);
                }
                for (int i = 0; i < batch.size(); i++) {
                    Document document = batch.get(i);
                    repository.upsert(document.recipeId(), properties.modelVersion(), document.contentHash(), result.vectors().get(i));
                }
                embedded += batch.size();
            }
            if (!pending.isEmpty()) {
                log.info("레시피 임베딩 색인 완료: total={} embedded={} model={}", documents.size(), embedded, properties.modelVersion());
            }
            return new Result(documents.size(), pending.size(), embedded, false);
        } finally {
            running.set(false);
        }
    }

    private boolean needsEmbedding(Document document, Stored stored) {
        return stored == null || !stored.contentHash().equals(document.contentHash())
                || !stored.modelVersion().equals(properties.modelVersion());
    }
}
