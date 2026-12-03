package com.mealfit.domain.ai.client;

import com.mealfit.domain.recipe.embedding.RecipeEmbeddingClient;
import com.mealfit.domain.recipe.embedding.RecipeSearchProperties;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.http.client.ClientHttpRequestFactoryBuilder;
import org.springframework.boot.http.client.ClientHttpRequestFactorySettings;
import org.springframework.context.annotation.Profile;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

/** ai-service POST /ai/embeddings 호출. 운영 ai-service는 팀 GPU PC(SSH 터널)로 넘기고, 실패하면 503이라 여기서 예외가 된다. */
@Component
@Profile("!test")
public class FlaskRecipeEmbeddingClient implements RecipeEmbeddingClient {

    record EmbeddingResponse(String model, Integer dimension, List<List<Double>> embeddings) {
    }

    private final RestClient ai;
    /** 사용자 요청 중 질의 임베딩용: 연결 1초·읽기 queryTimeout */
    private final RestClient queryAi;

    @Autowired
    public FlaskRecipeEmbeddingClient(@Qualifier("aiRestClient") RestClient ai, RecipeSearchProperties properties) {
        this(ai, ai.mutate().requestFactory(ClientHttpRequestFactoryBuilder.detect().build(
                ClientHttpRequestFactorySettings.defaults().withConnectTimeout(Duration.ofSeconds(1))
                        .withReadTimeout(properties.queryTimeout()))).build());
    }

    public FlaskRecipeEmbeddingClient(RestClient ai, RestClient queryAi) {
        this.ai = ai;
        this.queryAi = queryAi;
    }

    @Override
    public EmbeddingBatch embed(List<String> texts) {
        return embed(ai, texts);
    }

    @Override
    public float[] embedQuery(String text) {
        return embed(queryAi, List.of(text)).vectors().get(0);
    }

    private static EmbeddingBatch embed(RestClient ai, List<String> texts) {
        EmbeddingResponse response;
        try {
            response = ai.post().uri("/ai/embeddings").body(Map.of("texts", texts)).retrieve().body(EmbeddingResponse.class);
        } catch (RestClientException failure) {
            // 응답 원문은 로그에 남기지 않는다
            throw new IllegalStateException("임베딩 서비스에 연결하지 못했습니다.");
        }
        if (response == null || response.model() == null || response.embeddings() == null
                || response.embeddings().size() != texts.size()) {
            throw new IllegalStateException("임베딩 응답이 올바르지 않습니다.");
        }
        List<float[]> vectors = response.embeddings().stream().map(FlaskRecipeEmbeddingClient::toVector).toList();
        return new EmbeddingBatch(response.model(), vectors);
    }

    private static float[] toVector(List<Double> values) {
        if (values == null || values.size() != DIMENSION) {
            throw new IllegalStateException("임베딩 차원이 올바르지 않습니다.");
        }
        float[] vector = new float[DIMENSION];
        for (int i = 0; i < DIMENSION; i++) {
            Double value = values.get(i);
            if (value == null || value.isNaN() || value.isInfinite()) {
                throw new IllegalStateException("임베딩 값이 올바르지 않습니다.");
            }
            vector[i] = value.floatValue();
        }
        return vector;
    }
}
