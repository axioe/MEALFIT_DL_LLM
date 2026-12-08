package com.mealfit.domain.workout;

import static com.mealfit.support.TestJwt.user;
import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.mealfit.domain.workout.entity.WorkoutSession;
import com.mealfit.domain.workout.model.SessionAdjustment;
import com.mealfit.domain.workout.repository.WorkoutSessionRepository;
import com.mealfit.support.TestUserFixture;
import jakarta.persistence.EntityManager;
import java.time.DayOfWeek;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.temporal.TemporalAdjusters;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.transaction.annotation.Transactional;

/** [운동교체·운동삭제·운동추가] 시작 전 운동 바꾸기·빼기·넣기 (후보 조회·저장·거절 조건). */
@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("test")
@Transactional
class WorkoutExerciseSwapApiTest {

    private static final long USER = 86001L;
    private static final long OTHER = 86002L;
    private static final String PATH = "/api/v1/workout-routines";
    private static final LocalDate NEXT_MONDAY = LocalDate.now(ZoneId.of("Asia/Seoul"))
        .with(TemporalAdjusters.next(DayOfWeek.MONDAY));

    @Autowired MockMvc mvc;
    @Autowired ObjectMapper mapper;
    @Autowired JdbcTemplate jdbc;
    @Autowired EntityManager em;
    @Autowired WorkoutSessionRepository sessionRepository;

    private long routineId;
    private JsonNode day;

    @BeforeEach
    void prepare() throws Exception {
        TestUserFixture.create(jdbc, USER);
        TestUserFixture.create(jdbc, OTHER);
        Map<String, Object> fitness = Map.of(
            "workoutGoal", "hypertrophy", "workoutLevel", "intermediate", "workoutMinutes", 30,
            "daysPerWeek", 3, "equipment", List.of("dumbbell"), "injuries", List.of());
        mvc.perform(put("/api/v1/me/profile/details/fitness").with(user(USER))
                .contentType(MediaType.APPLICATION_JSON).content(mapper.writeValueAsString(fitness)))
            .andExpect(status().isOk());
        Map<String, Object> body = Map.of("goal", "hypertrophy", "daysPerWeek", 3, "sessionMinutes", 30,
            "equipment", List.of("dumbbell"), "injuries", List.of(), "startDate", NEXT_MONDAY.toString());
        JsonNode routine = mapper.readTree(mvc.perform(post(PATH + "/recommend").with(user(USER))
                .contentType(MediaType.APPLICATION_JSON).content(mapper.writeValueAsString(body)))
            .andExpect(status().isCreated())
            .andReturn().getResponse().getContentAsString());
        routineId = routine.get("routineId").asLong();
        for (JsonNode node : routine.get("days")) {
            if (node.get("date").asText().equals(NEXT_MONDAY.toString())) {
                day = node;
            }
        }
        assertThat(day.get("sessionId").isNull()).isFalse();
    }

    /** 세션 운동 목록 (준비 → 본운동 → 마무리, 서버 저장 순서와 같다). */
    private List<String> allCodes(JsonNode d) {
        List<String> codes = new ArrayList<>();
        for (String field : List.of("warmUp", "exercises", "coolDown")) {
            d.get(field).forEach(item -> codes.add(item.get("code").asText()));
        }
        return codes;
    }

    private int firstMainIndex() {
        return day.get("warmUp").size();
    }

    private JsonNode alternatives(int index, String q) throws Exception {
        var request = get(PATH + "/" + routineId + "/sessions/" + NEXT_MONDAY + "/exercises/" + index + "/alternatives")
            .with(user(USER));
        if (q != null) {
            request = request.param("q", q);
        }
        return mapper.readTree(mvc.perform(request).andExpect(status().isOk())
            .andReturn().getResponse().getContentAsString());
    }

    private ResultActions swap(long userId, int index, String currentCode, String newCode) throws Exception {
        return mvc.perform(post(PATH + "/" + routineId + "/sessions/" + NEXT_MONDAY + "/exercise-swaps").with(user(userId))
            .contentType(MediaType.APPLICATION_JSON)
            .content(mapper.writeValueAsString(Map.of("index", index, "currentCode", currentCode, "newCode", newCode))));
    }

    private String catalogValue(String column, String code) {
        return jdbc.queryForObject("select " + column + " from exercise_catalog where code = ?", String.class, code);
    }

    @Test
    void 후보는_같은단계의_가진장비_운동만이고_세션에_없는_운동이며_같은부위가_먼저_온다() throws Exception {
        int index = firstMainIndex();
        JsonNode alts = alternatives(index, null);
        assertThat(alts.size()).isBetween(1, 20);

        Set<String> inSession = new HashSet<>(allCodes(day));
        boolean seenOtherArea = false;
        for (JsonNode alt : alts) {
            String code = alt.get("code").asText();
            assertThat(inSession).doesNotContain(code);
            assertThat(catalogValue("phase", code)).isEqualTo("MAIN");
            assertThat(alt.get("equipment").asText()).isIn("BODYWEIGHT", "DUMBBELL");
            assertThat(alt.get("sets").asInt()).isPositive();
            if (!alt.get("sameArea").asBoolean()) {
                seenOtherArea = true;
            } else {
                assertThat(seenOtherArea).as("같은 부위 후보가 먼저 와야 한다").isFalse();
            }
        }
    }

    @Test
    void 이름으로_검색하면_이름에_검색어가_든_후보만_온다() throws Exception {
        JsonNode all = alternatives(firstMainIndex(), null);
        String name = all.get(0).get("name").asText();
        String keyword = name.substring(0, Math.min(2, name.length()));
        JsonNode found = alternatives(firstMainIndex(), keyword);
        assertThat(found.size()).isPositive();
        found.forEach(alt -> assertThat(alt.get("name").asText().replace(" ", "")).contains(keyword.replace(" ", "")));
    }

    @Test
    void 후보로_바꾸면_세션에_저장되고_다시_조회해도_바뀐_운동이_보인다() throws Exception {
        int index = firstMainIndex();
        String currentCode = allCodes(day).get(index);
        String newCode = alternatives(index, null).get(0).get("code").asText();

        JsonNode res = mapper.readTree(swap(USER, index, currentCode, newCode)
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.adjusted").value(true))
            .andReturn().getResponse().getContentAsString());
        assertThat(allCodes(res.get("day")).get(index)).isEqualTo(newCode);
        assertThat(allCodes(res.get("day"))).hasSize(allCodes(day).size());
        assertThat(res.get("adjustNote").asText()).startsWith("운동 교체:");
        assertThat(res.get("day").get("durationMinutes").asInt()).isEqualTo(30);

        JsonNode current = mapper.readTree(mvc.perform(get(PATH + "/current").with(user(USER))
                .param("week", NEXT_MONDAY.toString()))
            .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        for (JsonNode d : current.get("days")) {
            if (d.get("date").asText().equals(NEXT_MONDAY.toString())) {
                assertThat(allCodes(d).get(index)).isEqualTo(newCode);
            }
        }
    }

    @Test
    void 안전기준을_넘거나_다른단계이거나_목록이_바뀐_뒤면_거절한다() throws Exception {
        int index = firstMainIndex();
        String currentCode = allCodes(day).get(index);

        // 가진 장비(덤벨·맨몸)가 아닌 본운동
        String barbell = jdbc.queryForObject(
            "select code from exercise_catalog where phase = 'MAIN' and equipment = 'BARBELL' and active = true order by code limit 1",
            String.class);
        swap(USER, index, currentCode, barbell)
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.code").value("WORKOUT_010"))
            .andExpect(jsonPath("$.message").value("가진 장비로는 할 수 없는 운동이에요."));

        // 다른 단계(마무리) 운동
        String coolDown = jdbc.queryForObject(
            "select code from exercise_catalog where phase = 'COOL_DOWN' and active = true order by code limit 1",
            String.class);
        swap(USER, index, currentCode, coolDown)
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.code").value("WORKOUT_010"));

        // 사전에 없는 운동
        swap(USER, index, currentCode, "NO_SUCH_EXERCISE")
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.code").value("WORKOUT_010"));

        // 화면이 본 운동과 지금 운동이 다름 (다른 곳에서 이미 바뀜)
        String newCode = alternatives(index, null).get(0).get("code").asText();
        swap(USER, index, "STALE_CODE", newCode)
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.code").value("WORKOUT_009"));

        // 다른 사람 루틴
        swap(OTHER, index, currentCode, newCode)
            .andExpect(status().isNotFound());
    }

    @Test
    void 이미_기록했거나_위험신호로_중단된_세션은_바꿀_수_없다() throws Exception {
        int index = firstMainIndex();
        String currentCode = allCodes(day).get(index);
        String newCode = alternatives(index, null).get(0).get("code").asText();

        WorkoutSession session = sessionRepository.findById(day.get("sessionId").asLong()).orElseThrow();
        session.blockByEmergency(SessionAdjustment.EMERGENCY_NOTE);
        sessionRepository.flush();
        swap(USER, index, currentCode, newCode)
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.code").value("WORKOUT_009"));

        // 차단을 풀고(테스트 전용), 기록이 있는 세션으로 만든다
        jdbc.update("update workout_sessions set adjust_note = null where id = ?", session.getId());
        jdbc.update("""
            insert into workout_logs (user_id, session_id, workout_date, status, actual_minutes, logged_at, created_at, updated_at)
            values (?, ?, ?, 'COMPLETED', 30, current_timestamp, current_timestamp, current_timestamp)
            """, USER, session.getId(), NEXT_MONDAY);
        em.clear();
        swap(USER, index, currentCode, newCode)
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.code").value("WORKOUT_009"))
            .andExpect(jsonPath("$.message").value("이미 기록한 세션은 운동을 바꿀 수 없어요. 기록에서 수행 결과를 고쳐 주세요."));
    }

    // [운동삭제]

    private ResultActions remove(long userId, int index, String currentCode) throws Exception {
        return mvc.perform(delete(PATH + "/" + routineId + "/sessions/" + NEXT_MONDAY + "/exercises/" + index)
            .with(user(userId)).param("currentCode", currentCode));
    }

    @Test
    void 운동을_빼면_세션에서_사라지고_세션시간은_그대로다() throws Exception {
        List<String> before = allCodes(day);
        int index = 0; // 준비 운동 첫 번째
        String removed = before.get(index);

        JsonNode res = mapper.readTree(remove(USER, index, removed)
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.adjusted").value(true))
            .andReturn().getResponse().getContentAsString());
        List<String> after = allCodes(res.get("day"));
        assertThat(after).hasSize(before.size() - 1);
        assertThat(after).isEqualTo(before.subList(1, before.size()));
        assertThat(res.get("adjustNote").asText()).startsWith("운동 삭제:");
        assertThat(res.get("day").get("durationMinutes").asInt()).isEqualTo(30);
    }

    @Test
    void 본운동은_하나_이상_남아야_하고_목록이_바뀐_뒤면_거절한다() throws Exception {
        // 본운동을 하나만 남을 때까지 뺀다
        int first = firstMainIndex();
        int mainCount = day.get("exercises").size();
        List<String> codes = allCodes(day);
        for (int i = 0; i < mainCount - 1; i++) {
            remove(USER, first, codes.get(first + i)).andExpect(status().isOk());
        }
        String lastMain = codes.get(first + mainCount - 1);
        remove(USER, first, lastMain)
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.code").value("WORKOUT_010"));

        // 화면이 본 운동과 지금 운동이 다르면 거절
        remove(USER, first, "STALE_CODE")
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.code").value("WORKOUT_009"));

        // 다른 사람 루틴
        remove(OTHER, first, lastMain).andExpect(status().isNotFound());
    }

    @Test
    void 이미_기록한_세션은_운동을_뺄_수_없다() throws Exception {
        WorkoutSession session = sessionRepository.findById(day.get("sessionId").asLong()).orElseThrow();
        jdbc.update("""
            insert into workout_logs (user_id, session_id, workout_date, status, actual_minutes, logged_at, created_at, updated_at)
            values (?, ?, ?, 'COMPLETED', 30, current_timestamp, current_timestamp, current_timestamp)
            """, USER, session.getId(), NEXT_MONDAY);
        em.clear();
        remove(USER, 0, allCodes(day).get(0))
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.code").value("WORKOUT_009"));
    }

    // [운동추가]

    private JsonNode additions(String phase, String q) throws Exception {
        var request = get(PATH + "/" + routineId + "/sessions/" + NEXT_MONDAY + "/exercises/additions")
            .with(user(USER)).param("phase", phase);
        if (q != null) {
            request = request.param("q", q);
        }
        return mapper.readTree(mvc.perform(request).andExpect(status().isOk())
            .andReturn().getResponse().getContentAsString());
    }

    private ResultActions add(long userId, String phase, String code) throws Exception {
        return mvc.perform(post(PATH + "/" + routineId + "/sessions/" + NEXT_MONDAY + "/exercises").with(user(userId))
            .contentType(MediaType.APPLICATION_JSON)
            .content(mapper.writeValueAsString(Map.of("phase", phase, "code", code))));
    }

    /** 본운동 하나를 빼서 시간 여유를 만든 뒤의 운동 목록. */
    private JsonNode removeOneMain() throws Exception {
        int first = firstMainIndex();
        return mapper.readTree(remove(USER, first, allCodes(day).get(first))
            .andExpect(status().isOk()).andReturn().getResponse().getContentAsString()).get("day");
    }

    @Test
    void 운동을_넣으면_그_칸_끝에_들어가고_후보는_세션에_없는_같은단계_가진장비_운동이다() throws Exception {
        JsonNode trimmed = removeOneMain();
        JsonNode alts = additions("MAIN", null);
        assertThat(alts.size()).isBetween(1, 20);
        Set<String> inSession = new HashSet<>(allCodes(trimmed));
        for (JsonNode alt : alts) {
            assertThat(inSession).doesNotContain(alt.get("code").asText());
            assertThat(catalogValue("phase", alt.get("code").asText())).isEqualTo("MAIN");
            assertThat(alt.get("equipment").asText()).isIn("BODYWEIGHT", "DUMBBELL");
        }

        String code = alts.get(0).get("code").asText();
        JsonNode res = mapper.readTree(add(USER, "MAIN", code)
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.adjusted").value(true))
            .andReturn().getResponse().getContentAsString()).get("day");
        JsonNode mains = res.get("exercises");
        assertThat(mains.size()).isEqualTo(trimmed.get("exercises").size() + 1);
        assertThat(mains.get(mains.size() - 1).get("code").asText()).isEqualTo(code);
        assertThat(res.get("warmUp")).isEqualTo(trimmed.get("warmUp"));
        assertThat(res.get("coolDown")).isEqualTo(trimmed.get("coolDown"));
        assertThat(res.get("durationMinutes").asInt()).isEqualTo(30);
        assertThat(res.get("adjustNote").asText()).startsWith("운동 추가:");
    }

    @Test
    void 이미_있는_운동이나_다른칸_운동이나_가진장비가_아닌_운동은_넣을_수_없다() throws Exception {
        removeOneMain();
        String existing = allCodes(day).get(0);
        add(USER, "WARM_UP", existing)
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.code").value("WORKOUT_010"));

        String coolDown = jdbc.queryForObject(
            "select code from exercise_catalog where phase = 'COOL_DOWN' and active = true order by code limit 1",
            String.class);
        add(USER, "MAIN", coolDown)
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.code").value("WORKOUT_010"));

        String barbell = jdbc.queryForObject(
            "select code from exercise_catalog where phase = 'MAIN' and equipment = 'BARBELL' and active = true order by code limit 1",
            String.class);
        add(USER, "MAIN", barbell)
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.message").value("가진 장비로는 할 수 없는 운동이에요."));

        add(USER, "MAIN", "NO_SUCH_EXERCISE")
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.code").value("WORKOUT_010"));

        add(OTHER, "MAIN", barbell).andExpect(status().isNotFound());
    }
}
