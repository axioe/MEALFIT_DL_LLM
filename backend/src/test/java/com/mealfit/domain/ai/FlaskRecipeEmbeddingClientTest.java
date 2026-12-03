package com.mealfit.domain.ai;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.content;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.jsonPath;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.method;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withServerError;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withSuccess;

import com.mealfit.domain.ai.client.FlaskRecipeEmbeddingClient;
import com.mealfit.domain.recipe.embedding.RecipeEmbeddingClient;
import java.util.List;
import java.util.stream.Collectors;
import java.util.stream.IntStream;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.web.client.RestClient;

class FlaskRecipeEmbeddingClientTest {

    private MockRestServiceServer server;
    private MockRestServiceServer queryServer;
    private FlaskRecipeEmbeddingClient client;

    @BeforeEach
    void setUp() {
        RestClient.Builder builder = RestClient.builder().baseUrl("http://ai.test");
        server = MockRestServiceServer.bindTo(builder).build();
        RestClient.Builder queryBuilder = RestClient.builder().baseUrl("http://ai.test");
        queryServer = MockRestServiceServer.bindTo(queryBuilder).build();
        client = new FlaskRecipeEmbeddingClient(builder.build(), queryBuilder.build());
    }

    private static String vector(int size) {
        return IntStream.range(0, size).mapToObj(i -> "0.5").collect(Collectors.joining(",", "[", "]"));
    }

    @Test
    void 문장을_보내고_모델_버전과_1024차원_벡터를_돌려받는다() {
        server.expect(requestTo("http://ai.test/ai/embeddings")).andExpect(method(HttpMethod.POST))
                .andExpect(jsonPath("$.texts[0]").value("두부"))
                .andRespond(withSuccess("{\"model\":\"bge-m3\",\"dimension\":1024,\"embeddings\":[" + vector(1024) + "]}",
                        MediaType.APPLICATION_JSON));
        RecipeEmbeddingClient.EmbeddingBatch batch = client.embed(List.of("두부"));
        assertThat(batch.model()).isEqualTo("bge-m3");
        assertThat(batch.vectors()).hasSize(1);
        assertThat(batch.vectors().get(0)).hasSize(1024).startsWith(0.5f);
        server.verify();
    }

    @Test
    void 질의_임베딩은_짧은_제한_시간의_별도_클라이언트로_보낸다() {
        queryServer.expect(requestTo("http://ai.test/ai/embeddings"))
                .andRespond(withSuccess("{\"model\":\"bge-m3\",\"embeddings\":[" + vector(1024) + "]}", MediaType.APPLICATION_JSON));
        assertThat(client.embedQuery("재료: 두부")).hasSize(1024);
        queryServer.verify();
        server.verify(); // 일반 클라이언트로는 아무 요청도 가지 않았다
    }

    @Test
    void 서버_오류_개수_불일치_차원_오류는_모두_IllegalStateException이다() {
        server.expect(requestTo("http://ai.test/ai/embeddings")).andRespond(withServerError());
        assertThatThrownBy(() -> client.embed(List.of("a"))).isInstanceOf(IllegalStateException.class);

        server.reset();
        server.expect(requestTo("http://ai.test/ai/embeddings"))
                .andRespond(withSuccess("{\"model\":\"bge-m3\",\"embeddings\":[]}", MediaType.APPLICATION_JSON));
        assertThatThrownBy(() -> client.embed(List.of("a"))).isInstanceOf(IllegalStateException.class);

        server.reset();
        server.expect(requestTo("http://ai.test/ai/embeddings"))
                .andRespond(withSuccess("{\"model\":\"bge-m3\",\"embeddings\":[" + vector(10) + "]}", MediaType.APPLICATION_JSON));
        assertThatThrownBy(() -> client.embed(List.of("a"))).isInstanceOf(IllegalStateException.class);
    }
}
