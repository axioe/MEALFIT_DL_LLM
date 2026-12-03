package com.mealfit.domain.recipe.embedding;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.mealfit.domain.recipe.embedding.RecipeEmbeddingClient.EmbeddingBatch;
import com.mealfit.domain.recipe.embedding.RecipeEmbeddingRepository.Stored;
import com.mealfit.domain.recipe.embedding.RecipeEmbeddingSource.Document;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

class RecipeEmbeddingIndexerTest {

    private final RecipeEmbeddingSource source = mock(RecipeEmbeddingSource.class);
    private final RecipeEmbeddingRepository repository = mock(RecipeEmbeddingRepository.class);
    private final RecipeEmbeddingClient client = mock(RecipeEmbeddingClient.class);
    private RecipeEmbeddingIndexer indexer;

    @BeforeEach
    void setUp() {
        indexer = new RecipeEmbeddingIndexer(source, repository, client,
                new RecipeSearchProperties(true, "bge-m3", 2, Duration.ofMinutes(1), Duration.ofMinutes(30), 60, Duration.ofSeconds(2), Duration.ofSeconds(60)));
    }

    private static Document doc(long id, String hash) {
        return new Document(id, "문장" + id, hash);
    }

    private static EmbeddingBatch batch(String model, int count) {
        List<float[]> vectors = new ArrayList<>();
        for (int i = 0; i < count; i++) {
            vectors.add(new float[RecipeEmbeddingClient.DIMENSION]);
        }
        return new EmbeddingBatch(model, vectors);
    }

    @Test
    void 새로_생겼거나_해시_모델이_다른_레시피만_배치로_나눠_임베딩한다() {
        when(source.load()).thenReturn(List.of(doc(1, "h1"), doc(2, "h2"), doc(3, "h3"), doc(4, "h4")));
        when(repository.findAllStored()).thenReturn(Map.of(
                1L, new Stored("bge-m3", "h1"),        // 그대로 → 건너뜀
                2L, new Stored("bge-m3", "old"),       // 문장이 바뀜
                3L, new Stored("bge-m3@v0", "h3")));   // 모델 버전이 다름 (4는 없음)
        when(client.embed(anyList())).thenAnswer(call -> batch("bge-m3", ((List<?>) call.getArgument(0)).size()));

        RecipeEmbeddingIndexer.Result result = indexer.index();

        assertThat(result).isEqualTo(new RecipeEmbeddingIndexer.Result(4, 3, 3, false));
        ArgumentCaptor<List<String>> texts = ArgumentCaptor.forClass(List.class);
        verify(client, times(2)).embed(texts.capture());
        assertThat(texts.getAllValues()).containsExactly(List.of("문장2", "문장3"), List.of("문장4"));
        verify(repository).upsert(eq(2L), eq("bge-m3"), eq("h2"), any(float[].class));
        verify(repository, never()).upsert(eq(1L), anyString(), anyString(), any(float[].class));
    }

    @Test
    void 임베딩_서비스가_실패하면_그_자리에서_멈추고_이미_저장한_것은_유지한다() {
        when(source.load()).thenReturn(List.of(doc(1, "h1"), doc(2, "h2"), doc(3, "h3")));
        when(repository.findAllStored()).thenReturn(Map.of());
        when(client.embed(anyList())).thenReturn(batch("bge-m3", 2)).thenThrow(new IllegalStateException("연결 실패"));

        RecipeEmbeddingIndexer.Result result = indexer.index();

        assertThat(result).isEqualTo(new RecipeEmbeddingIndexer.Result(3, 3, 2, true));
        verify(repository, times(2)).upsert(anyLong(), anyString(), anyString(), any(float[].class));
    }

    @Test
    void 응답_모델_버전이_설정과_다르면_저장하지_않고_멈춘다() {
        when(source.load()).thenReturn(List.of(doc(1, "h1")));
        when(repository.findAllStored()).thenReturn(Map.of());
        when(client.embed(anyList())).thenReturn(batch("other-model", 1));

        assertThat(indexer.index().aborted()).isTrue();
        verify(repository, never()).upsert(anyLong(), anyString(), anyString(), any(float[].class));
    }

    @Test
    void 바뀐_것이_없으면_임베딩_서비스를_부르지_않는다() {
        when(source.load()).thenReturn(List.of(doc(1, "h1")));
        when(repository.findAllStored()).thenReturn(Map.of(1L, new Stored("bge-m3", "h1")));

        assertThat(indexer.index()).isEqualTo(new RecipeEmbeddingIndexer.Result(1, 0, 0, false));
        verify(client, never()).embed(anyList());
    }
}
