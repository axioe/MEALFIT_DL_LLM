package com.mealfit.domain.workout;

import static com.mealfit.support.TestJwt.user;
import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.patch;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.mealfit.support.TestUserFixture;
import jakarta.persistence.EntityManager;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.transaction.annotation.Transactional;

/**
 * PRD 검수 시나리오 QA-27·31·33을 문서의 절차 그대로 한 흐름으로 확인한다 (MEALFIT-129).
 * QA-28은 WorkoutRoutineApiTest, QA-32는 DashboardApiTest가 같은 기준을 이미 확인한다.
 */
@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("test")
@Transactional
class WorkoutQaScenarioTest {

    private static final long USER = 86001L;
    private static final String ROUTINE_PATH = "/api/v1/workout-routines";
    private static final String LOG_PATH = "/api/v1/workout-logs";
    private static final String PROFILE_PATH = "/api/v1/me/profile/details";
    private static final LocalDate TODAY = LocalDate.now(ZoneId.of("Asia/Seoul"));

    @Autowired MockMvc mvc;
    @Autowired ObjectMapper mapper;
    @Autowired JdbcTemplate jdbc;
    @Autowired EntityManager em;

    @BeforeEach
    void prepareUser() {
        TestUserFixture.create(jdbc, USER);
    }

    @Test
    void QA27_주3일_30분_덤벨로_루틴을_받고_그날만_15분으로_조정한_뒤_완료를_기록한다() throws Exception {
        // 1) 주 3일·30분·덤벨만 보유로 루틴 생성
        JsonNode routine = recommend(Map.of(
            "goal", "hypertrophy", "daysPerWeek", 3, "sessionMinutes", 30,
            "equipment", List.of("dumbbell"), "injuries", List.of(), "startDate", TODAY.toString()));
        long routineId = routine.get("routineId").asLong();
        // 생성 응답은 시작일이 속한 주만 담는다(시작일 이전 요일은 비어 있음). 꽉 찬 다음 주는 정확히 3회다.
        List<JsonNode> sessions = sessions(routine);
        assertThat(sessions).isNotEmpty().hasSizeLessThanOrEqualTo(3);
        List<JsonNode> nextWeek = new ArrayList<>();
        currentWeekDays(TODAY.plusWeeks(1)).forEach(day -> {
            if (day.hasNonNull("sessionId")) {
                nextWeek.add(day);
            }
        });
        assertThat(nextWeek).hasSize(3);
        List<JsonNode> all = new ArrayList<>(sessions);
        all.addAll(nextWeek);
        for (JsonNode day : all) {
            assertThat(LocalDate.parse(day.get("date").asText())).isAfterOrEqualTo(TODAY);
            assertThat(day.get("durationMinutes").asInt()).isBetween(1, 30);
            for (String code : codes(day)) {
                assertThat(equipmentOf(code)).isIn("BODYWEIGHT", "DUMBBELL");
            }
        }

        // 2) 첫 세션 날짜에 "오늘은 15분만 가능해" → 그 세션만 15분 이내로 바뀐다
        JsonNode target = sessions.get(0);
        LocalDate targetDate = LocalDate.parse(target.get("date").asText());
        Map<LocalDate, String> othersBefore = new HashMap<>();
        for (JsonNode day : currentWeekDays(targetDate)) {
            if (!day.get("date").asText().equals(targetDate.toString())) {
                othersBefore.put(LocalDate.parse(day.get("date").asText()), day.toString());
            }
        }

        JsonNode adjusted = json(adjust(routineId, targetDate, "오늘은 15분만 가능해")
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.adjusted").value(true)));
        assertThat(adjusted.get("day").get("durationMinutes").asInt()).isLessThanOrEqualTo(15);

        for (JsonNode day : currentWeekDays(targetDate)) {
            LocalDate date = LocalDate.parse(day.get("date").asText());
            if (othersBefore.containsKey(date)) {
                assertThat(day.toString()).as("다른 날짜(%s) 세션은 바뀌지 않는다", date).isEqualTo(othersBefore.get(date));
            }
        }

        // 3) 키워드가 없는 문장 → 원래(조정된) 세션을 유지하고 예시와 함께 다시 입력을 안내한다
        String beforeNoKeyword = adjusted.get("day").toString();
        JsonNode noKeyword = json(adjust(routineId, targetDate, "그냥 잘 부탁해요")
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.adjusted").value(false)));
        assertThat(noKeyword.get("day").toString()).isEqualTo(beforeNoKeyword);
        assertThat(noKeyword.get("notices").toString()).contains("15분");

        // 4) 완료 기록 저장 (세션 날짜가 미래면 미래 완료는 거부되므로 그 세션을 오늘로 당겨 기록한다)
        long sessionId = target.get("sessionId").asLong();
        moveSessionToToday(sessionId);
        record(Map.of("sessionId", sessionId, "status", "COMPLETED", "actualMinutes", 15))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("COMPLETED"));
        assertThat(logCount(sessionId)).isEqualTo(1);
    }

    @Test
    void QA31_프로필에서_바벨을_빼고_무릎부상을_추가하면_저장값이_유지되고_새루틴에_반영된다() throws Exception {
        saveFitness(List.of("barbell", "dumbbell"), List.of());
        recommend(Map.of("startDate", TODAY.toString()));

        // 장비에서 바벨을 빼고 무릎 부상을 추가
        saveFitness(List.of("dumbbell"), List.of("무릎"));
        em.flush();
        em.clear();

        // 저장값 유지: 재조회해도 바뀐 값 그대로
        mvc.perform(get(PROFILE_PATH).with(user(USER)))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.fitness.equipment.length()").value(1))
            .andExpect(jsonPath("$.fitness.equipment[0]").value("dumbbell"))
            .andExpect(jsonPath("$.fitness.injuries[0]").value("무릎"));

        // 요청 값 없이 다시 받기 → 프로필 조건이 쓰여 바벨·무릎 부담 운동이 없다
        JsonNode routine = recommend(Map.of("startDate", TODAY.toString()));
        assertThat(sessions(routine)).isNotEmpty();
        for (JsonNode day : sessions(routine)) {
            for (String code : codes(day)) {
                assertThat(equipmentOf(code)).isNotEqualTo("BARBELL");
                assertThat(loadAreasOf(code)).doesNotContain("KNEE");
            }
        }
    }

    @Test
    void QA33_완료에서_일부로_정정하고_미래완료는_거부되며_중복기록은_1건이고_주간현황과_일치한다() throws Exception {
        JsonNode routine = recommend(Map.of(
            "goal", "hypertrophy", "daysPerWeek", 3, "sessionMinutes", 30,
            "equipment", List.of("dumbbell"), "injuries", List.of(), "startDate", TODAY.toString()));
        List<JsonNode> sessions = sessions(routine);
        long todaySessionId = sessions.get(0).get("sessionId").asLong();
        moveSessionToToday(todaySessionId);
        // 미래 세션은 다음 주에서 고른다 (이번 주에는 요일에 따라 남은 세션이 없을 수 있다)
        JsonNode future = currentWeekDays(TODAY.plusWeeks(1)).stream()
            .filter(day -> day.hasNonNull("sessionId"))
            .findFirst().orElseThrow();

        // 완료 → 일부 정정
        record(Map.of("sessionId", todaySessionId, "status", "COMPLETED", "actualMinutes", 30))
            .andExpect(status().isOk());
        record(Map.of("sessionId", todaySessionId, "status", "PARTIAL", "actualMinutes", 12))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("PARTIAL"));

        // 같은 세션 같은 요청 중복 전송 → 기록은 1건, 최종 상태 유지
        record(Map.of("sessionId", todaySessionId, "status", "PARTIAL", "actualMinutes", 12))
            .andExpect(status().isOk());
        em.flush();
        assertThat(logCount(todaySessionId)).isEqualTo(1);
        Map<String, Object> row = jdbc.queryForMap(
            "select status, actual_minutes, updated_at from workout_logs where session_id = ?", todaySessionId);
        assertThat(row.get("status")).isEqualTo("PARTIAL");
        assertThat(((Number) row.get("actual_minutes")).intValue()).isEqualTo(12);
        assertThat(row.get("updated_at")).isNotNull();

        // 미래 세션 완료 요청 → 거부, 기록 없음
        long futureSessionId = future.get("sessionId").asLong();
        record(Map.of("sessionId", futureSessionId, "status", "COMPLETED", "actualMinutes", 30))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.code").value("WORKOUT_006"));
        assertThat(logCount(futureSessionId)).isZero();

        // 주간 현황이 기록과 일치
        JsonNode summary = json(mvc.perform(get(LOG_PATH + "/summary").param("week", TODAY.toString())
                .with(user(USER)))
            .andExpect(status().isOk()));
        assertThat(summary.get("completedCount").asInt()).isZero();
        assertThat(summary.get("partialCount").asInt()).isEqualTo(1);
        assertThat(summary.get("skippedCount").asInt()).isZero();
        assertThat(summary.get("totalActualMinutes").asInt()).isEqualTo(12);
        assertThat(summary.get("pendingCount").asInt())
            .isEqualTo(summary.get("plannedSessions").asInt() - 1);
        JsonNode item = null;
        for (JsonNode candidate : summary.get("items")) {
            if (candidate.get("sessionId").asLong() == todaySessionId) {
                item = candidate;
            }
        }
        assertThat(item).isNotNull();
        assertThat(item.get("status").asText()).isEqualTo("PARTIAL");
        assertThat(item.get("actualMinutes").asInt()).isEqualTo(12);
    }

    private JsonNode recommend(Map<String, Object> body) throws Exception {
        return json(mvc.perform(post(ROUTINE_PATH + "/recommend").with(user(USER))
                .contentType(MediaType.APPLICATION_JSON).content(mapper.writeValueAsString(body)))
            .andExpect(status().isCreated()));
    }

    private ResultActions adjust(long routineId, LocalDate date, String prompt) throws Exception {
        return mvc.perform(patch(ROUTINE_PATH + "/" + routineId + "/sessions/" + date).with(user(USER))
            .contentType(MediaType.APPLICATION_JSON)
            .content(mapper.writeValueAsString(Map.of("prompt", prompt))));
    }

    private ResultActions record(Map<String, Object> body) throws Exception {
        return mvc.perform(post(LOG_PATH).with(user(USER))
            .contentType(MediaType.APPLICATION_JSON).content(mapper.writeValueAsString(body)));
    }

    private void saveFitness(List<String> equipment, List<String> injuries) throws Exception {
        Map<String, Object> fitness = new HashMap<>(Map.of(
            "workoutGoal", "hypertrophy", "workoutLevel", "intermediate", "workoutMinutes", 45,
            "daysPerWeek", 4, "equipment", equipment, "injuries", injuries));
        mvc.perform(put(PROFILE_PATH + "/fitness").with(user(USER))
                .contentType(MediaType.APPLICATION_JSON).content(mapper.writeValueAsString(fitness)))
            .andExpect(status().isOk());
    }

    private List<JsonNode> currentWeekDays(LocalDate anyDay) throws Exception {
        JsonNode week = json(mvc.perform(get(ROUTINE_PATH + "/current").param("week", anyDay.toString())
                .with(user(USER)))
            .andExpect(status().isOk()));
        List<JsonNode> days = new ArrayList<>();
        week.get("days").forEach(days::add);
        return days;
    }

    /** 미래 완료 거부(BR-18) 때문에, 기록할 세션의 날짜를 오늘로 당긴다. 오늘 날짜의 다른 활성 세션은 없다(첫 세션이므로). */
    private void moveSessionToToday(long sessionId) {
        em.flush();
        jdbc.update("update workout_sessions set session_date = ? where id = ?", TODAY, sessionId);
        em.clear();
    }

    private int logCount(long sessionId) {
        em.flush();
        Integer count = jdbc.queryForObject(
            "select count(*) from workout_logs where user_id = ? and session_id = ?", Integer.class, USER, sessionId);
        return count == null ? 0 : count;
    }

    private JsonNode json(ResultActions result) throws Exception {
        return mapper.readTree(result.andReturn().getResponse().getContentAsString());
    }

    private static List<JsonNode> sessions(JsonNode routine) {
        List<JsonNode> sessions = new ArrayList<>();
        routine.get("days").forEach(day -> {
            if (day.hasNonNull("sessionId")) {
                sessions.add(day);
            }
        });
        return sessions;
    }

    private static List<String> codes(JsonNode day) {
        List<String> codes = new ArrayList<>();
        for (String phase : List.of("warmUp", "exercises", "coolDown")) {
            day.get(phase).forEach(item -> codes.add(item.get("code").asText()));
        }
        return codes;
    }

    private String equipmentOf(String code) {
        return jdbc.queryForObject("select equipment from exercise_catalog where code = ?", String.class, code);
    }

    private List<String> loadAreasOf(String code) {
        return jdbc.queryForList("""
            select a.body_area from exercise_catalog_load_areas a
            join exercise_catalog e on e.id = a.exercise_id where e.code = ?
            """, String.class, code);
    }
}
