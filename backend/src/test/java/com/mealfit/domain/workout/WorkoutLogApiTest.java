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
import com.mealfit.domain.workout.entity.WorkoutLog;
import com.mealfit.domain.workout.entity.WorkoutLogStatus;
import com.mealfit.domain.workout.entity.WorkoutRoutine;
import com.mealfit.domain.workout.entity.WorkoutSession;
import com.mealfit.domain.workout.repository.WorkoutLogRepository;
import com.mealfit.domain.workout.repository.WorkoutRoutineRepository;
import com.mealfit.domain.workout.repository.WorkoutSessionRepository;
import com.mealfit.domain.workout.service.RecentWorkoutSummaryProvider;
import com.mealfit.support.TestUserFixture;
import jakarta.persistence.EntityManager;
import java.math.BigDecimal;
import java.time.DayOfWeek;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.time.temporal.TemporalAdjusters;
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
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.transaction.annotation.Transactional;

/** 운동 완료 기록·주간 현황·D4 강도 연동·재추천 기록 보호 통합 테스트 (FR-WORK-03·04, BR-18). */
// [운동기록]
@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("test")
@Transactional
class WorkoutLogApiTest {

    private static final long USER = 85001L;
    private static final long OTHER = 85002L;
    private static final String LOG_PATH = "/api/v1/workout-logs";
    private static final String ROUTINE_PATH = "/api/v1/workout-routines";
    private static final ZoneId ZONE = ZoneId.of("Asia/Seoul");
    private static final LocalDate TODAY = LocalDate.now(ZONE);

    @Autowired MockMvc mvc;
    @Autowired ObjectMapper mapper;
    @Autowired JdbcTemplate jdbc;
    @Autowired EntityManager em;
    @Autowired WorkoutRoutineRepository routineRepository;
    @Autowired WorkoutSessionRepository sessionRepository;
    @Autowired WorkoutLogRepository logRepository;
    @Autowired RecentWorkoutSummaryProvider recentSummaryProvider;

    @BeforeEach
    void prepareUsers() {
        TestUserFixture.create(jdbc, USER);
        TestUserFixture.create(jdbc, OTHER);
    }

    private WorkoutRoutine createManualRoutine(long userId, LocalDate startDate) {
        return routineRepository.save(WorkoutRoutine.builder()
            .userId(userId)
            .goal("hypertrophy")
            .level("intermediate")
            .daysPerWeek(3)
            .sessionMinutes(30)
            .equipmentSnapshot("BODYWEIGHT,DUMBBELL")
            .injuriesSnapshot("")
            .unknownInjury(false)
            .intensityCap(3)
            .source("RULE")
            .ruleVersion("wr-1.0")
            .startDate(startDate)
            .plannedUntil(startDate.plusDays(13))
            .build());
    }

    private WorkoutSession createSession(long userId, long routineId, LocalDate date, String focus, int plannedMinutes) {
        return sessionRepository.save(WorkoutSession.builder()
            .routineId(routineId)
            .userId(userId)
            .sessionDate(date)
            .focusArea(focus)
            .title(focus + " " + plannedMinutes + "분")
            .plannedMinutes(plannedMinutes)
            .items("[{\"phase\":\"MAIN\",\"code\":\"BW_SQUAT\",\"name\":\"맨몸 스쿼트\",\"sets\":3,\"reps\":12,\"seconds\":null,\"restSeconds\":60}]")
            .source("RULE")
            .build());
    }

    private ResultActions record(long userId, Map<String, Object> body) throws Exception {
        return mvc.perform(post(LOG_PATH).with(user(userId))
            .contentType(MediaType.APPLICATION_JSON)
            .content(mapper.writeValueAsString(body)));
    }

    @Test
    void 완료기록_저장_정정_중량kg저장_및_주간현황집계가_정확히_동작한다() throws Exception {
        LocalDate monday = TODAY.with(TemporalAdjusters.previousOrSame(DayOfWeek.MONDAY));
        WorkoutRoutine routine = createManualRoutine(USER, monday);
        WorkoutSession todaySession = createSession(USER, routine.getId(), TODAY, "UPPER", 30);
        WorkoutSession pastSession = createSession(USER, routine.getId(), TODAY.minusDays(1), "LOWER", 25);

        // 1) COMPLETED(시간 미입력 시 예정 시간 30분 자동 채움) + 중량 42.50kg 저장
        Map<String, Object> body1 = new HashMap<>();
        body1.put("sessionId", todaySession.getId());
        body1.put("status", "COMPLETED");
        body1.put("weightKg", new BigDecimal("42.50"));

        record(USER, body1)
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.sessionId").value(todaySession.getId()))
            .andExpect(jsonPath("$.status").value("COMPLETED"))
            .andExpect(jsonPath("$.actualMinutes").value(30))
            .andExpect(jsonPath("$.weightKg").value(42.5));

        // 2) 같은 세션 PARTIAL로 정정 (중복 행 생성 없이 1건 유지)
        record(USER, Map.of("sessionId", todaySession.getId(), "status", "PARTIAL", "actualMinutes", 18, "weightKg", 40.0))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("PARTIAL"))
            .andExpect(jsonPath("$.actualMinutes").value(18));

        // 3) 다시 COMPLETED로 정정
        record(USER, Map.of("sessionId", todaySession.getId(), "status", "COMPLETED", "actualMinutes", 32))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("COMPLETED"))
            .andExpect(jsonPath("$.actualMinutes").value(32));

        // 과거 세션은 SKIPPED(0분) 기록
        record(USER, Map.of("sessionId", pastSession.getId(), "status", "SKIPPED"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("SKIPPED"))
            .andExpect(jsonPath("$.actualMinutes").value(0));

        // 기간 조회: 본인 기록 2건만 존재
        mvc.perform(get(LOG_PATH)
                .param("from", TODAY.minusDays(7).toString())
                .param("to", TODAY.toString())
                .with(user(USER)))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.length()").value(2));

        // 주간 현황 집계 확인 (TODAY가 월요일이면 pastSession은 전주이므로 todaySession 1건만 이번 주)
        String summaryJson = mvc.perform(get(LOG_PATH + "/summary")
                .param("week", TODAY.toString())
                .with(user(USER)))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.completedCount").value(1))
            .andExpect(jsonPath("$.totalActualMinutes").value(32))
            .andReturn().getResponse().getContentAsString();
        JsonNode summary = mapper.readTree(summaryJson);
        assertThat(summary.get("plannedSessions").asInt()).isGreaterThanOrEqualTo(1);
    }

    @Test
    void 미래세션_위험차단세션_잘못된시간_타인세션은_거절한다() throws Exception {
        WorkoutRoutine routine = createManualRoutine(USER, TODAY);
        WorkoutSession futureSession = createSession(USER, routine.getId(), TODAY.plusDays(2), "LOWER", 30);
        WorkoutSession blockedSession = createSession(USER, routine.getId(), TODAY, "UPPER", 30);

        // 위험 신호로 오늘 세션 차단
        mvc.perform(patch(ROUTINE_PATH + "/" + routine.getId() + "/sessions/" + TODAY).with(user(USER))
                .contentType(MediaType.APPLICATION_JSON)
                .content(mapper.writeValueAsString(Map.of("prompt", "가슴 통증이 있고 숨이 안 쉬어져"))))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.startBlocked").value(true));

        // 미래 날짜 세션 완료 시도 -> 400 WORKOUT_006
        record(USER, Map.of("sessionId", futureSession.getId(), "status", "COMPLETED", "actualMinutes", 30))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.code").value("WORKOUT_006"));

        // 위험 차단 세션 COMPLETED 시도 -> 409 WORKOUT_007
        record(USER, Map.of("sessionId", blockedSession.getId(), "status", "COMPLETED", "actualMinutes", 20))
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.code").value("WORKOUT_007"));

        // 위험 차단 세션 SKIPPED는 허용 -> 200
        record(USER, Map.of("sessionId", blockedSession.getId(), "status", "SKIPPED"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("SKIPPED"));

        // SKIPPED에 actualMinutes > 0 -> 400 WORKOUT_008
        record(USER, Map.of("sessionId", blockedSession.getId(), "status", "SKIPPED", "actualMinutes", 10))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.code").value("WORKOUT_008"));

        // 타인 세션 기록 시도 -> 404 WORKOUT_004
        record(OTHER, blockedSession.getId(), "SKIPPED");
    }

    private void record(long userId, Long sessionId, String status) throws Exception {
        record(userId, Map.of("sessionId", sessionId, "status", status))
            .andExpect(status().isNotFound())
            .andExpect(jsonPath("$.code").value("WORKOUT_004"));
    }

    @Test
    void 루틴을_다시받아도_이미_기록한_세션은_유지되고_최근건너뜀이_많으면_D4가_강도를_낮춘다() throws Exception {
        // 프로필 설정: intermediate (기본 강도 상한 3)
        Map<String, Object> fitness = Map.of(
            "workoutGoal", "hypertrophy",
            "workoutLevel", "intermediate",
            "workoutMinutes", 30,
            "daysPerWeek", 6,
            "equipment", List.of("dumbbell"),
            "injuries", List.of()
        );
        mvc.perform(put("/api/v1/me/profile/details/fitness").with(user(USER))
                .contentType(MediaType.APPLICATION_JSON)
                .content(mapper.writeValueAsString(fitness)))
            .andExpect(status().isOk());

        // 최근 14일 내 SKIPPED 2건 저장 (logCount=2, skipRatio=1.0 -> D4로 강도 상한 3 -> 2)
        WorkoutRoutine oldRoutine = createManualRoutine(USER, TODAY.minusDays(5));
        WorkoutSession s1 = createSession(USER, oldRoutine.getId(), TODAY.minusDays(3), "UPPER", 30);
        WorkoutSession s2 = createSession(USER, oldRoutine.getId(), TODAY.minusDays(1), "LOWER", 30);
        WorkoutSession todayLogged = createSession(USER, oldRoutine.getId(), TODAY, "FULL_BODY", 30);

        LocalDateTime now = LocalDateTime.now(ZONE);
        logRepository.save(WorkoutLog.create(USER, s1, WorkoutLogStatus.SKIPPED, 0, null, now));
        logRepository.save(WorkoutLog.create(USER, s2, WorkoutLogStatus.SKIPPED, 0, null, now));
        logRepository.save(WorkoutLog.create(USER, todayLogged, WorkoutLogStatus.COMPLETED, 30, null, now));
        em.flush();

        // D4 요약 검증: 최근 14일 3건 중 2건 SKIPPED (66.7% >= 50%)
        RecentWorkoutSummaryProvider.Summary summary = recentSummaryProvider.summarize(USER, TODAY);
        assertThat(summary.logCount()).isEqualTo(3);
        assertThat(summary.skippedCount()).isEqualTo(2);
        assertThat(summary.skipRatio()).isGreaterThanOrEqualTo(0.5);

        // 오늘 시작일로 새 루틴 재추천 -> 오늘 기록된 세션(todayLogged)이 보호되어야 한다
        String routineJson = mvc.perform(post(ROUTINE_PATH + "/recommend").with(user(USER))
                .contentType(MediaType.APPLICATION_JSON)
                .content(mapper.writeValueAsString(Map.of("startDate", TODAY.toString()))))
            .andExpect(status().isCreated())
            .andReturn().getResponse().getContentAsString();
        JsonNode newRoutine = mapper.readTree(routineJson);

        // 오늘 날짜의 세션 ID가 기존에 완료 기록한 todayLogged 그대로 유지됨
        Long todaySessionIdInResponse = null;
        for (JsonNode day : newRoutine.get("days")) {
            if (TODAY.toString().equals(day.get("date").asText()) && day.hasNonNull("sessionId")) {
                todaySessionIdInResponse = day.get("sessionId").asLong();
            }
        }
        assertThat(todaySessionIdInResponse).isEqualTo(todayLogged.getId());

        // 새 루틴의 intensityCap이 D4로 인해 3 -> 2로 낮아졌는지 DB 확인
        WorkoutRoutine savedNewRoutine = routineRepository.findById(newRoutine.get("routineId").asLong()).orElseThrow();
        assertThat(savedNewRoutine.getIntensityCap()).isEqualTo(2);
    }

    // [운동기록] 운동별 수행 결과 (V22 workout_log_items)

    private static final String TWO_ITEMS = "["
        + "{\"phase\":\"WARM_UP\",\"code\":\"JUMPING_JACK\",\"name\":\"점핑잭\",\"sets\":1,\"reps\":null,\"seconds\":60,\"restSeconds\":0},"
        + "{\"phase\":\"MAIN\",\"code\":\"BW_SQUAT\",\"name\":\"맨몸 스쿼트\",\"sets\":3,\"reps\":12,\"seconds\":null,\"restSeconds\":60}"
        + "]";

    private WorkoutSession createTwoItemSession(long userId, long routineId, LocalDate date) {
        return sessionRepository.save(WorkoutSession.builder()
            .routineId(routineId)
            .userId(userId)
            .sessionDate(date)
            .focusArea("LOWER")
            .title("하체 15분")
            .plannedMinutes(15)
            .items(TWO_ITEMS)
            .source("RULE")
            .build());
    }

    private Map<String, Object> resultsBody(Long sessionId, Integer actualMinutes, int warmUpSets, int squatSets) {
        Map<String, Object> body = new HashMap<>();
        body.put("sessionId", sessionId);
        if (actualMinutes != null) {
            body.put("actualMinutes", actualMinutes);
        }
        body.put("exerciseResults", List.of(
            Map.of("code", "JUMPING_JACK", "doneSets", warmUpSets),
            Map.of("code", "BW_SQUAT", "doneSets", squatSets)
        ));
        return body;
    }

    @Test
    void 운동별_세트를_보내면_상태를_자동으로_정하고_운동별_결과를_저장한다() throws Exception {
        WorkoutRoutine routine = createManualRoutine(USER, TODAY.minusDays(3));
        WorkoutSession session = createTwoItemSession(USER, routine.getId(), TODAY);

        // 스쿼트 3세트 중 2세트만 → 일부 수행. 요청 status(COMPLETED)는 무시된다
        Map<String, Object> partial = resultsBody(session.getId(), 12, 1, 2);
        partial.put("status", "COMPLETED");
        record(USER, partial)
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("PARTIAL"))
            .andExpect(jsonPath("$.actualMinutes").value(12))
            .andExpect(jsonPath("$.exerciseResults.length()").value(2))
            .andExpect(jsonPath("$.exerciseResults[0].phase").value("WARM_UP"))
            .andExpect(jsonPath("$.exerciseResults[1].name").value("맨몸 스쿼트"))
            .andExpect(jsonPath("$.exerciseResults[1].plannedSets").value(3))
            .andExpect(jsonPath("$.exerciseResults[1].doneSets").value(2));

        // 전부 수행 → 완료 (시간 미입력이면 예정 시간)
        record(USER, resultsBody(session.getId(), null, 1, 3))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("COMPLETED"))
            .andExpect(jsonPath("$.actualMinutes").value(15));

        // 한 세트도 안 함 → 건너뜀 (시간 0)
        record(USER, resultsBody(session.getId(), null, 0, 0))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("SKIPPED"))
            .andExpect(jsonPath("$.actualMinutes").value(0))
            .andExpect(jsonPath("$.exerciseResults[1].doneSets").value(0));

        // 정정 후에도 기록은 1건이고, 운동별 결과는 최신 값으로 바뀐다
        record(USER, resultsBody(session.getId(), 10, 0, 3)).andExpect(status().isOk());
        em.flush();
        em.clear();
        List<Map<String, Object>> rows = jdbc.queryForList("""
            select i.sort_order, i.exercise_code, i.planned_sets, i.done_sets
            from workout_log_items i join workout_logs l on l.id = i.log_id
            where l.session_id = ? order by i.sort_order
            """, session.getId());
        assertThat(rows).hasSize(2);
        assertThat(((Number) rows.get(0).get("done_sets")).intValue()).isZero();
        assertThat(((Number) rows.get(1).get("done_sets")).intValue()).isEqualTo(3);

        // 주간 현황에 운동별 결과가 함께 온다
        String json = mvc.perform(get(LOG_PATH + "/summary").with(user(USER)).param("week", TODAY.toString()))
            .andExpect(status().isOk())
            .andReturn().getResponse().getContentAsString();
        JsonNode item = null;
        for (JsonNode node : mapper.readTree(json).get("items")) {
            if (node.get("sessionId").asLong() == session.getId()) {
                item = node;
            }
        }
        assertThat(item).isNotNull();
        assertThat(item.get("status").asText()).isEqualTo("PARTIAL");
        assertThat(item.get("exerciseResults")).hasSize(2);
        assertThat(item.get("exerciseResults").get(0).get("doneSets").asInt()).isZero();
    }

    @Test
    void 운동별_결과가_세션과_다르거나_계획세트를_넘으면_거절한다() throws Exception {
        WorkoutRoutine routine = createManualRoutine(USER, TODAY.minusDays(3));
        WorkoutSession session = createTwoItemSession(USER, routine.getId(), TODAY);

        // 운동 개수가 다름
        Map<String, Object> missing = new HashMap<>();
        missing.put("sessionId", session.getId());
        missing.put("exerciseResults", List.of(Map.of("code", "BW_SQUAT", "doneSets", 3)));
        record(USER, missing)
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.code").value("WORKOUT_008"));

        // 순서·코드가 다름
        Map<String, Object> swapped = new HashMap<>();
        swapped.put("sessionId", session.getId());
        swapped.put("exerciseResults", List.of(
            Map.of("code", "BW_SQUAT", "doneSets", 1),
            Map.of("code", "JUMPING_JACK", "doneSets", 1)));
        record(USER, swapped)
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.code").value("WORKOUT_008"));

        // 계획 세트 초과
        record(USER, resultsBody(session.getId(), 10, 1, 4))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.code").value("WORKOUT_008"));

        // 음수 세트는 입력 검증에서 거절
        record(USER, resultsBody(session.getId(), 10, 1, -1))
            .andExpect(status().isBadRequest());

        // 운동별 결과도 상태도 없음
        record(USER, Map.of("sessionId", session.getId()))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.code").value("WORKOUT_008"));

        assertThat(logRepository.findByUserIdAndSessionId(USER, session.getId())).isEmpty();
    }

    @Test
    void 위험차단_세션은_운동별로_한세트라도_하면_거절하고_전부_0이면_건너뜀으로_저장한다() throws Exception {
        WorkoutRoutine routine = createManualRoutine(USER, TODAY.minusDays(3));
        WorkoutSession session = createTwoItemSession(USER, routine.getId(), TODAY);
        session.blockByEmergency(com.mealfit.domain.workout.model.SessionAdjustment.EMERGENCY_NOTE);
        sessionRepository.flush();

        record(USER, resultsBody(session.getId(), 5, 1, 0))
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.code").value("WORKOUT_007"));

        record(USER, resultsBody(session.getId(), null, 0, 0))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("SKIPPED"));
    }

    @Test
    void 운동별_결과없이_다시_기록하면_예전방식으로_저장되고_운동별_결과는_비워진다() throws Exception {
        WorkoutRoutine routine = createManualRoutine(USER, TODAY.minusDays(3));
        WorkoutSession session = createTwoItemSession(USER, routine.getId(), TODAY);

        record(USER, resultsBody(session.getId(), 10, 1, 2)).andExpect(status().isOk());
        record(USER, Map.of("sessionId", session.getId(), "status", "COMPLETED", "actualMinutes", 14))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("COMPLETED"))
            .andExpect(jsonPath("$.exerciseResults.length()").value(0));
    }
}
