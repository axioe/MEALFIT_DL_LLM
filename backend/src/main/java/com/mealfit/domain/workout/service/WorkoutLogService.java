package com.mealfit.domain.workout.service;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.mealfit.domain.user.repository.UserRepository;
import com.mealfit.domain.workout.dto.WorkoutLogItemResponse;
import com.mealfit.domain.workout.dto.WorkoutLogRequest;
import com.mealfit.domain.workout.dto.WorkoutLogResponse;
import com.mealfit.domain.workout.dto.WorkoutWeeklySummaryResponse;
import com.mealfit.domain.workout.dto.WorkoutWeeklySummaryResponse.SessionSummaryItem;
import com.mealfit.domain.workout.entity.WorkoutLog;
import com.mealfit.domain.workout.entity.WorkoutLogItem;
import com.mealfit.domain.workout.entity.WorkoutLogStatus;
import com.mealfit.domain.workout.entity.WorkoutSession;
import com.mealfit.domain.workout.model.PlannedItem;
import com.mealfit.domain.workout.repository.WorkoutLogRepository;
import com.mealfit.domain.workout.repository.WorkoutSessionRepository;
import com.mealfit.global.exception.BusinessException;
import com.mealfit.global.exception.ErrorCode;
import java.math.BigDecimal;
import java.time.DayOfWeek;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.time.temporal.TemporalAdjusters;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * 운동 완료 기록 및 주간 현황 집계 서비스 (FR-WORK-03·04, BR-18, DOM-05).
 * - 세션당 1건 유일, 같은 세션의 상태·시간·중량(kg) 정정 허용
 * - 미래 날짜 세션 기록 거절 (400 WORKOUT_006)
 * - 위험 신호 차단(startBlocked) 세션은 COMPLETED·PARTIAL 거절 (409 WORKOUT_007), SKIPPED만 허용
 * - 운동별 실제 세트 수(exerciseResults)를 받으면 상태를 그 결과로 정한다 (안 한 운동·뺀 세트를 남김)
 */
// [운동기록]
@Service
@RequiredArgsConstructor
public class WorkoutLogService {

    static final ZoneId ZONE = ZoneId.of("Asia/Seoul");
    private static final int MAX_ACTUAL_MINUTES = 300;
    private static final TypeReference<List<PlannedItem>> ITEMS_TYPE = new TypeReference<>() {
    };

    private final UserRepository userRepository;
    private final WorkoutSessionRepository sessionRepository;
    private final WorkoutLogRepository logRepository;
    private final ObjectMapper objectMapper;

    @Transactional
    public WorkoutLogResponse record(Long userId, WorkoutLogRequest request) {
        userRepository.findByIdForUpdate(userId)
            .orElseThrow(() -> new BusinessException(ErrorCode.UNAUTHORIZED));

        WorkoutSession session = sessionRepository.findByIdAndUserId(request.sessionId(), userId)
            .orElseThrow(() -> new BusinessException(ErrorCode.WORKOUT_SESSION_NOT_FOUND));

        LocalDate today = LocalDate.now(ZONE);
        if (session.getSessionDate().isAfter(today)) {
            throw new BusinessException(ErrorCode.WORKOUT_LOG_FUTURE_DATE_NOT_ALLOWED);
        }

        // 운동별 결과가 오면 상태는 그 결과로 정한다 (요청 status는 무시). 안 오면 예전처럼 status 필수
        List<WorkoutLogItem> results = request.exerciseResults() == null
            ? List.of()
            : toLogItems(request.exerciseResults(), readItems(session.getItems()));
        WorkoutLogStatus status = request.exerciseResults() != null
            ? WorkoutLogItem.deriveStatus(results)
            : request.status();
        if (status == null) {
            throw new BusinessException(ErrorCode.WORKOUT_LOG_INVALID_INPUT, "운동 수행 상태는 필수입니다.");
        }

        if (session.isStartBlocked() && status != WorkoutLogStatus.SKIPPED) {
            throw new BusinessException(ErrorCode.WORKOUT_LOG_BLOCKED_BY_EMERGENCY);
        }

        int actualMinutes = resolveActualMinutes(status, request.actualMinutes(), session.getPlannedMinutes());
        BigDecimal weightKg = status == WorkoutLogStatus.SKIPPED ? null : request.weightKg();
        LocalDateTime now = LocalDateTime.now(ZONE);

        Optional<WorkoutLog> existingOpt = logRepository.findByUserIdAndSessionId(userId, session.getId());
        if (existingOpt.isPresent()) {
            WorkoutLog existing = existingOpt.get();
            existing.update(status, actualMinutes, weightKg, now);
            existing.replaceItems(results);
            return WorkoutLogResponse.from(existing);
        }

        WorkoutLog created = WorkoutLog.create(userId, session, status, actualMinutes, weightKg, now);
        created.replaceItems(results);
        logRepository.save(created);
        return WorkoutLogResponse.from(created);
    }

    @Transactional(readOnly = true)
    public List<WorkoutLogResponse> getLogs(Long userId, LocalDate from, LocalDate to) {
        LocalDate today = LocalDate.now(ZONE);
        LocalDate end = to != null ? to : today;
        LocalDate start = from != null ? from : end.minusDays(13);
        if (start.isAfter(end)) {
            throw new BusinessException(ErrorCode.WORKOUT_LOG_INVALID_INPUT,
                "조회 시작일은 종료일보다 늦을 수 없습니다.");
        }
        return logRepository.findByUserIdAndDateBetween(userId, start, end).stream()
            .map(WorkoutLogResponse::from)
            .toList();
    }

    /** 조회한 주(월~일)의 계획 세션 대비 완료·일부·건너뜀 및 실제 운동 시간을 집계한다 (FR-WORK-04). */
    @Transactional(readOnly = true)
    public WorkoutWeeklySummaryResponse getWeeklySummary(Long userId, LocalDate week) {
        LocalDate anchor = week != null ? week : LocalDate.now(ZONE);
        LocalDate monday = anchor.with(TemporalAdjusters.previousOrSame(DayOfWeek.MONDAY));
        LocalDate sunday = monday.plusDays(6);

        List<WorkoutSession> activeSessions = sessionRepository.findActiveBetween(userId, monday, sunday);
        List<WorkoutLog> logs = logRepository.findByUserIdAndDateBetween(userId, monday, sunday);

        Map<Long, WorkoutLog> logBySessionId = new LinkedHashMap<>();
        for (WorkoutLog log : logs) {
            logBySessionId.put(log.getSession().getId(), log);
        }

        // 활성 세션 + (루틴 재추천 전 기록이 남아 있는) 지난 세션 모두 포함해 기록 유실 방지
        Map<Long, WorkoutSession> sessionsById = new LinkedHashMap<>();
        for (WorkoutSession session : activeSessions) {
            sessionsById.put(session.getId(), session);
        }
        for (WorkoutLog log : logs) {
            sessionsById.putIfAbsent(log.getSession().getId(), log.getSession());
        }

        List<SessionSummaryItem> items = new ArrayList<>();
        int completed = 0;
        int partial = 0;
        int skipped = 0;
        int pending = 0;
        int totalPlannedMinutes = 0;
        int totalActualMinutes = 0;

        List<WorkoutSession> orderedSessions = sessionsById.values().stream()
            .sorted(Comparator.comparing(WorkoutSession::getSessionDate).thenComparing(WorkoutSession::getId))
            .toList();

        for (WorkoutSession session : orderedSessions) {
            WorkoutLog log = logBySessionId.get(session.getId());
            totalPlannedMinutes += session.getPlannedMinutes();
            if (log == null) {
                pending++;
                items.add(new SessionSummaryItem(
                    session.getId(), session.getSessionDate(), session.getFocusArea(), session.getTitle(),
                    session.getPlannedMinutes(), session.isAdjusted(), null, 0, null, List.of()
                ));
            } else {
                totalActualMinutes += log.getActualMinutes();
                switch (log.getStatus()) {
                    case COMPLETED -> completed++;
                    case PARTIAL -> partial++;
                    case SKIPPED -> skipped++;
                }
                items.add(new SessionSummaryItem(
                    session.getId(), session.getSessionDate(), session.getFocusArea(), session.getTitle(),
                    session.getPlannedMinutes(), session.isAdjusted(),
                    log.getStatus(), log.getActualMinutes(), log.getWeightKg(),
                    WorkoutLogItemResponse.listOf(log.getItems())
                ));
            }
        }

        int plannedSessions = orderedSessions.size();
        int completionRate = plannedSessions == 0 ? 0 : (int) Math.round(completed * 100.0 / plannedSessions);

        return new WorkoutWeeklySummaryResponse(
            monday, sunday, plannedSessions, completed, partial, skipped, pending,
            totalPlannedMinutes, totalActualMinutes, completionRate, items
        );
    }

    /**
     * 운동별 결과를 세션 계획과 맞춰 기록 행으로 바꾼다.
     * 계획 순서·개수·운동 코드가 같아야 하고, 실제 세트는 0 이상 계획 세트 이하여야 한다.
     * 이름·계획 세트는 요청이 아니라 세션 계획에서 가져온다.
     */
    private static List<WorkoutLogItem> toLogItems(List<WorkoutLogRequest.ItemResult> requested,
                                                   List<PlannedItem> planned) {
        if (requested.size() != planned.size()) {
            throw new BusinessException(ErrorCode.WORKOUT_LOG_INVALID_INPUT,
                "운동별 기록이 오늘 세션의 운동 목록과 맞지 않습니다. 화면을 새로고침한 뒤 다시 기록해 주세요.");
        }
        List<WorkoutLogItem> items = new ArrayList<>(planned.size());
        for (int i = 0; i < planned.size(); i++) {
            PlannedItem plan = planned.get(i);
            WorkoutLogRequest.ItemResult result = requested.get(i);
            if (!plan.code().equals(result.code())) {
                throw new BusinessException(ErrorCode.WORKOUT_LOG_INVALID_INPUT,
                    "운동별 기록이 오늘 세션의 운동 목록과 맞지 않습니다. 화면을 새로고침한 뒤 다시 기록해 주세요.");
            }
            int plannedSets = plannedSetsOf(plan);
            if (result.doneSets() > plannedSets) {
                throw new BusinessException(ErrorCode.WORKOUT_LOG_INVALID_INPUT,
                    plan.name() + "의 실제 세트 수는 계획한 " + plannedSets + "세트를 넘을 수 없습니다.");
            }
            items.add(new WorkoutLogItem(plan.phase(), plan.code(), plan.name(), plannedSets, result.doneSets()));
        }
        return items;
    }

    /** 시간형 운동처럼 세트가 0으로 저장된 계획도 1세트로 센다. */
    static int plannedSetsOf(PlannedItem plan) {
        return Math.max(1, plan.sets());
    }

    private List<PlannedItem> readItems(String json) {
        try {
            return objectMapper.readValue(json, ITEMS_TYPE);
        } catch (JsonProcessingException e) {
            throw new IllegalStateException("저장된 운동 목록을 읽지 못했습니다.", e);
        }
    }

    private static int resolveActualMinutes(WorkoutLogStatus status, Integer actualMinutes, int plannedMinutes) {
        if (status == WorkoutLogStatus.SKIPPED) {
            if (actualMinutes != null && actualMinutes != 0) {
                throw new BusinessException(ErrorCode.WORKOUT_LOG_INVALID_INPUT,
                    "건너뛴 운동의 실제 운동 시간은 0분이어야 합니다.");
            }
            return 0;
        }
        if (status == WorkoutLogStatus.COMPLETED && actualMinutes == null) {
            return Math.max(1, plannedMinutes);
        }
        if (actualMinutes == null || actualMinutes < 1 || actualMinutes > MAX_ACTUAL_MINUTES) {
            throw new BusinessException(ErrorCode.WORKOUT_LOG_INVALID_INPUT,
                "실제 운동 시간은 1분 이상 300분 이하로 입력해 주세요.");
        }
        return actualMinutes;
    }
}
