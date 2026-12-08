package com.mealfit.domain.workout;

import static com.mealfit.support.TestJwt.user;
import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.mealfit.support.TestUserFixture;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.transaction.annotation.Transactional;

/** [운동근육] V23 운동별 자극 근육 데이터와 조회 API. */
@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("test")
@Transactional
class ExerciseMuscleApiTest {

    private static final long USER = 87001L;
    private static final Set<String> MUSCLES = Set.of("NECK", "TRAPS", "SHOULDERS", "CHEST", "BICEPS", "TRICEPS",
        "FOREARMS", "ABS", "OBLIQUES", "LATS", "LOWER_BACK", "GLUTES", "QUADS", "HAMSTRINGS", "CALVES");

    @Autowired MockMvc mvc;
    @Autowired ObjectMapper mapper;
    @Autowired JdbcTemplate jdbc;

    @Test
    void 모든_활성_운동은_주요근육이_하나_이상이고_근육값은_정해진_15개_중_하나다() throws Exception {
        TestUserFixture.create(jdbc, USER);
        JsonNode body = mapper.readTree(mvc.perform(get("/api/v1/workout-exercises/muscles").with(user(USER)))
            .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());

        List<String> activeCodes = jdbc.queryForList("select code from exercise_catalog where active = true", String.class);
        Map<String, JsonNode> byCode = new HashMap<>();
        body.forEach(node -> byCode.put(node.get("code").asText(), node));
        assertThat(byCode.keySet()).containsExactlyInAnyOrderElementsOf(activeCodes);

        for (JsonNode node : body) {
            assertThat(node.get("primary").size()).as(node.get("code").asText()).isPositive();
            Set<String> seen = new HashSet<>();
            node.get("primary").forEach(m -> { assertThat(MUSCLES).contains(m.asText()); assertThat(seen.add(m.asText())).isTrue(); });
            node.get("secondary").forEach(m -> { assertThat(MUSCLES).contains(m.asText()); assertThat(seen.add(m.asText())).isTrue(); });
        }
    }

    @Test
    void 대표_운동의_근육이_맞게_들어_있다() throws Exception {
        TestUserFixture.create(jdbc, USER);
        JsonNode body = mapper.readTree(mvc.perform(get("/api/v1/workout-exercises/muscles").with(user(USER)))
            .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        Map<String, JsonNode> byCode = new HashMap<>();
        body.forEach(node -> byCode.put(node.get("code").asText(), node));

        assertThat(byCode.get("BB_CURL").get("primary").toString()).isEqualTo("[\"BICEPS\"]");
        assertThat(byCode.get("BB_CURL").get("secondary").toString()).isEqualTo("[\"FOREARMS\"]");
        assertThat(byCode.get("PUSHUP").get("primary").toString()).contains("CHEST").contains("TRICEPS");
        assertThat(byCode.get("PULLUP").get("primary").toString()).isEqualTo("[\"LATS\"]");
        assertThat(byCode.get("BW_SQUAT").get("primary").toString()).contains("QUADS").contains("GLUTES");
    }
}
