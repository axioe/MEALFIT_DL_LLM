package com.mealfit.domain.recipe.embedding;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.List;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class PgvectorRecipeSearcherTest {

    private final JdbcTemplate jdbc = mock(JdbcTemplate.class);
    private final RecipeEmbeddingClient client = mock(RecipeEmbeddingClient.class);
    private final AtomicReference<Instant> now = new AtomicReference<>(Instant.parse("2026-12-03T00:00:00Z"));
    private PgvectorRecipeSearcher searcher;

    @BeforeEach
    void setUp() {
        Clock clock = new Clock() {
            @Override public java.time.ZoneId getZone() { return ZoneOffset.UTC; }
            @Override public Clock withZone(java.time.ZoneId zone) { return this; }
            @Override public Instant instant() { return now.get(); }
        };
        searcher = new PgvectorRecipeSearcher(jdbc, client,
                new RecipeSearchProperties(true, "bge-m3", 16, Duration.ofMinutes(1), Duration.ofMinutes(30), 60,
                        Duration.ofSeconds(2), Duration.ofSeconds(60)), clock);
    }

    @Test
    void 질의를_임베딩해_가까운_레시피_ID를_돌려준다() {
        when(client.embedQuery("재료: 두부")).thenReturn(new float[] {0.5f, 0.25f});
        when(jdbc.queryForList(anyString(), eq(Long.class), eq("bge-m3"), eq("[0.5,0.25]"), eq(60))).thenReturn(List.of(7L, 3L));
        assertThat(searcher.similarRecipeIds("재료: 두부")).containsExactly(7L, 3L);
    }

    @Test
    void 임베딩이_실패하면_빈_목록을_주고_회로가_열려_있는_동안은_다시_부르지_않는다() {
        when(client.embedQuery(anyString())).thenThrow(new IllegalStateException("연결 실패"));
        assertThat(searcher.similarRecipeIds("재료: 두부")).isEmpty();
        assertThat(searcher.similarRecipeIds("재료: 두부")).isEmpty();
        verify(client, times(1)).embedQuery(anyString());

        now.set(now.get().plusSeconds(61)); // 회로가 닫히면 다시 시도
        assertThat(searcher.similarRecipeIds("재료: 두부")).isEmpty();
        verify(client, times(2)).embedQuery(anyString());
    }

    @Test
    void 빈_질의는_임베딩을_부르지_않는다() {
        assertThat(searcher.similarRecipeIds(" ")).isEmpty();
        verify(client, never()).embedQuery(any());
    }
}
