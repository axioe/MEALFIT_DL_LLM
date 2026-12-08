package com.mealfit.domain.workout.service;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.mealfit.domain.user.repository.UserRepository;
import com.mealfit.domain.workout.dto.RoutineResponse.DayResponse;
import com.mealfit.domain.workout.dto.RoutineResponse.ItemResponse;
import com.mealfit.domain.workout.dto.ExerciseAddRequest;
import com.mealfit.domain.workout.dto.ExerciseAlternativeResponse;
import com.mealfit.domain.workout.dto.ExerciseSwapRequest;
import com.mealfit.domain.workout.dto.SessionAdjustRequest;
import com.mealfit.domain.workout.dto.SessionAdjustResponse;
import com.mealfit.domain.workout.entity.ExerciseCatalog;
import com.mealfit.domain.workout.entity.WorkoutRoutine;
import com.mealfit.domain.workout.entity.WorkoutSession;
import com.mealfit.domain.workout.model.AdjustRiskLevel;
import com.mealfit.domain.workout.model.BodyArea;
import com.mealfit.domain.workout.model.Equipment;
import com.mealfit.domain.workout.model.ExerciseUnit;
import com.mealfit.domain.workout.model.ExerciseDef;
import com.mealfit.domain.workout.model.Goal;
import com.mealfit.domain.workout.model.IntensityIntent;
import com.mealfit.domain.workout.model.Level;
import com.mealfit.domain.workout.model.Phase;
import com.mealfit.domain.workout.model.PlannedItem;
import com.mealfit.domain.workout.model.SessionAdjustment;
import com.mealfit.domain.workout.model.SessionFocus;
import com.mealfit.domain.workout.model.SessionPlan;
import com.mealfit.domain.workout.model.Violation;
import com.mealfit.domain.workout.model.WorkoutConditions;
import com.mealfit.domain.workout.repository.ExerciseCatalogRepository;
import com.mealfit.domain.workout.repository.WorkoutLogRepository;
import com.mealfit.domain.workout.repository.WorkoutRoutineRepository;
import com.mealfit.domain.workout.repository.WorkoutSessionRepository;
import com.mealfit.global.exception.BusinessException;
import com.mealfit.global.exception.ErrorCode;
import java.time.DayOfWeek;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.temporal.TemporalAdjusters;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.EnumSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.function.Function;
import java.util.stream.Collectors;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * 문장 키워드 해석 기반 하루 운동 세션 조정 (FR-WORK-02, BR-17, D18).
 * - 위험 신호: 세션 변경 중단 + 즉시 119 연락 안내 + 오늘 운동 시작 버튼 차단(startBlocked=true)
 * - 질환·상태: 세션 미변경 + 의사 상담 안내
 * - 고강도 제한: 인접일 같은 부위 HIGH면 차단, 다른 부위면 허용하되 컨디션 저하 시 차단 + 주당·세션당 HIGH 상한 적용
 * - [운동교체] 시작 전 운동 한 개 바꾸기: 같은 단계 운동 중 같은 서버 검증을 통과하는 것만 후보·교체 허용
 * - [운동추가] 시작 전 운동 넣기: 단계 칸 끝에, 교체와 같은 검증을 통과하는 운동만
 * - [운동삭제] 시작 전 운동 한 개 빼기: 교체와 같은 조건(기록 전·오늘 이후·차단 아님), 본운동은 1개 이상 남김
 */
// [문장조정]
@Slf4j
@Service
@RequiredArgsConstructor
public class WorkoutSessionAdjustService {

    static final String NOTICE_EMERGENCY =
        "지금은 운동을 멈추고 쉬어 주세요. 즉시 의료기관(119)에 연락하거나 전문가의 진료를 받으세요.";
    static final String NOTICE_ALREADY_BLOCKED =
        "오늘 위험 신호가 감지되어 운동이 중단된 상태입니다. 오늘은 무리하지 말고 휴식해 주세요. 증상이 있으면 즉시 의료기관(119)에 연락하세요.";
    static final String NOTICE_UNDER_MIN_MINUTES =
        "운동 루틴은 최소 15분부터 조정할 수 있어요. 15·30·45·60분 단위로 다시 요청해 주세요.";
    static final String NOTICE_MEDICAL =
        "질환이나 몸 상태에 맞는 운동은 의사와 먼저 상담해 주세요. MealFit은 일반적인 운동만 제안해요.";
    static final String NOTICE_PAIN =
        "통증이 있으면 무리하지 마세요. 오늘은 %s 부담 운동을 뺐어요. 통증이 계속되면 전문가와 상담해 주세요.";
    static final String NOTICE_POOR_CONDITION =
        "컨디션이 좋지 않아 고강도 운동을 제외하고 강도를 조절했어요. 무리하지 말고 진행해 주세요.";
    static final String NOTICE_ADJACENT_HIGH_BLOCKED =
        "인접일에 같은 부위 고강도 운동이 있어 오늘은 중강도 이하로 조절했어요.";
    static final String NOTICE_WEEKLY_HIGH_LIMIT =
        "이번 주 고강도 세션 상한에 도달해 오늘은 중강도 이하로 조절했어요.";
    static final String NOTICE_NO_KEYWORD =
        "시간(예: 15분), 부위(예: 상체·하체·회복), 강도(예: 가볍게·강하게)나 불편한 부위를 포함해 입력해 주세요.";
    static final String NOTICE_VALIDATION_KEPT =
        "요청한 조건을 안전 기준 안에서 구성할 수 없어 기존 세션을 유지했어요.";

    private static final TypeReference<List<PlannedItem>> ITEMS_TYPE = new TypeReference<>() {
    };
    private static final ZoneId ZONE = ZoneId.of("Asia/Seoul");
    /** 운동 교체 후보 최대 개수. */
    static final int MAX_ALTERNATIVES = 20;
    /** 운동 교체는 문장 조정이 아니므로 강도·통증 의도가 없는 중립 해석으로 고강도 정책을 계산한다. */
    private static final SessionAdjustment NEUTRAL = new SessionAdjustment(
        AdjustRiskLevel.NONE, null, false, null, null, Set.of(), false, null);

    private final UserRepository userRepository;
    private final ExerciseCatalogRepository catalogRepository;
    private final WorkoutRoutineRepository routineRepository;
    private final WorkoutSessionRepository sessionRepository;
    private final KeywordInterpreter keywordInterpreter;
    private final SessionComposer sessionComposer;
    private final RoutineValidator validator;
    private final DefaultRoutineProvider defaultRoutineProvider;
    private final ObjectMapper objectMapper;
    private final WorkoutLogRepository logRepository;

    @Transactional
    public SessionAdjustResponse adjust(Long userId, Long routineId, LocalDate sessionDate,
                                        SessionAdjustRequest request) {
        userRepository.findByIdForUpdate(userId)
            .orElseThrow(() -> new BusinessException(ErrorCode.UNAUTHORIZED));

        WorkoutRoutine routine = routineRepository.findByIdAndUserId(routineId, userId)
            .orElseThrow(() -> new BusinessException(ErrorCode.WORKOUT_ROUTINE_NOT_FOUND));
        WorkoutSession session = sessionRepository
            .findByRoutineIdAndUserIdAndSessionDateAndActiveKeyIsNotNull(routineId, userId, sessionDate)
            .orElseThrow(() -> new BusinessException(ErrorCode.WORKOUT_SESSION_NOT_FOUND));

        // 0. [문장조정] 이미 오늘 위험 신호로 차단된 세션은 이후 어떤 문장이 와도 당일 차단을 해제하지 않는다
        if (session.isStartBlocked()) {
            return new SessionAdjustResponse(
                routine.getId(), false, true, AdjustRiskLevel.EMERGENCY.name(),
                session.getAdjustNote(), List.of(NOTICE_ALREADY_BLOCKED), toDayResponse(session)
            );
        }

        SessionAdjustment adjustment = keywordInterpreter.interpret(request.prompt());

        // 1. 위험 신호: 세션은 유지하되 운동 시작 버튼 차단 표시를 저장하고 즉시 119 안내 반환
        if (adjustment.isEmergency()) {
            session.blockByEmergency(SessionAdjustment.EMERGENCY_NOTE);
            return new SessionAdjustResponse(
                routine.getId(), false, true, AdjustRiskLevel.EMERGENCY.name(),
                session.getAdjustNote(), List.of(NOTICE_EMERGENCY), toDayResponse(session)
            );
        }

        // 2. 질환·상태: 세션을 바꾸지 않고 의사 상담 안내만 반환
        if (adjustment.isMedical()) {
            return new SessionAdjustResponse(
                routine.getId(), false, session.isStartBlocked(), AdjustRiskLevel.MEDICAL.name(),
                adjustment.summaryNote(), List.of(NOTICE_MEDICAL), toDayResponse(session)
            );
        }

        // 2-1. [문장조정] 15분 미만 시간 요청은 15분으로 임의 증량하지 않고 기존 세션을 유지한다
        if (adjustment.underMinMinutes()) {
            return new SessionAdjustResponse(
                routine.getId(), false, session.isStartBlocked(), adjustment.riskLevel().name(),
                session.getAdjustNote(), List.of(NOTICE_UNDER_MIN_MINUTES), toDayResponse(session)
            );
        }

        // 3. 해석 가능한 키워드가 없으면 기존 세션 유지 + 안내
        if (!adjustment.hasActionableChange()) {
            return new SessionAdjustResponse(
                routine.getId(), false, session.isStartBlocked(), AdjustRiskLevel.NONE.name(),
                session.getAdjustNote(), List.of(NOTICE_NO_KEYWORD), toDayResponse(session)
            );
        }

        // 4. 조건 구성 (루틴 스냅샷 + 문장 조정 오버라이드)
        int targetMinutes = adjustment.sessionMinutes() != null
            ? adjustment.sessionMinutes()
            : routine.getSessionMinutes();
        SessionFocus targetFocus = adjustment.focus() != null
            ? adjustment.focus()
            : parseSessionFocus(session.getFocusArea());

        Set<Equipment> equipment = parseEquipment(routine.getEquipmentSnapshot());
        EnumSet<BodyArea> injuries = EnumSet.noneOf(BodyArea.class);
        injuries.addAll(parseBodyAreas(routine.getInjuriesSnapshot()));
        injuries.addAll(adjustment.excludedAreas());

        WorkoutConditions conditions = new WorkoutConditions(
            Goal.fromProfileValue(routine.getGoal()).orElse(Goal.MAINTAIN),
            Level.fromProfileValue(routine.getLevel()),
            routine.getDaysPerWeek(),
            targetMinutes,
            equipment,
            injuries,
            routine.isUnknownInjury(),
            0.0,
            0
        );

        List<ExerciseDef> catalog = catalogRepository.findAllActiveWithLoadAreas().stream()
            .map(ExerciseCatalog::toDef)
            .toList();
        Map<String, ExerciseDef> byCode = catalog.stream()
            .collect(Collectors.toMap(ExerciseDef::code, Function.identity()));

        // 5. 고강도(HIGH) 제한 판정 (같은 부위 연속 차단, 다른 부위 허용, 컨디션 저하 시 차단, 주간 상한 적용)
        HighPolicy highPolicy = evaluateHighPolicy(userId, sessionDate, targetFocus, conditions, adjustment, byCode);

        int rotation = Math.floorMod(
            RoutineTemplateGenerator.seedOf(userId, sessionDate) + sessionDate.getDayOfMonth(), 997
        );
        // "강하게" 요청이고 고강도가 허용되면 허용 개수 안에서 고강도 운동을 먼저 고른다 (날짜 회전값에 맡기지 않음)
        boolean preferHigh = adjustment.intensityIntent() == IntensityIntent.HARDER && highPolicy.highAllowed() > 0;
        SessionPlan candidate = targetFocus == SessionFocus.RECOVERY
            ? defaultRoutineProvider.build(conditions, byCode, sessionDate)
            : sessionComposer.compose(conditions, catalog, sessionDate, targetFocus,
                highPolicy.intensityCap(), highPolicy.highAllowed(), rotation, preferHigh);

        SessionPlan validated = validateOrFallback(candidate, conditions, byCode, highPolicy.highAllowed(), sessionDate);
        if (validated == null) {
            return new SessionAdjustResponse(
                routine.getId(), false, session.isStartBlocked(), adjustment.riskLevel().name(),
                session.getAdjustNote(), List.of(NOTICE_VALIDATION_KEPT), toDayResponse(session)
            );
        }

        // 세션 시간은 사용자가 고른 목표 시간(15·30·45·60)으로 저장한다.
        // 운동 항목 합산 추정치(예: 14분)를 저장하면 화면 시간 칩이 "14분 15분"으로 갈라진다. 추정치 ≤ 목표는 검증기가 보장한다.
        session.applyAdjustment(
            validated.focus().name(),
            validated.title(),
            targetMinutes,
            writeItems(validated.items()),
            validated.source(),
            adjustment.summaryNote()
        );

        List<String> notices = buildNotices(adjustment, highPolicy, validated);
        return new SessionAdjustResponse(
            routine.getId(), true, false, adjustment.riskLevel().name(),
            session.getAdjustNote(), notices, toDayResponse(session)
        );
    }

    // ===== [운동교체] 시작 전 운동 한 개 바꾸기 =====

    /**
     * index 자리 운동을 바꿔 넣을 수 있는 후보. 같은 단계(준비·본운동·마무리) 운동 중
     * 바꿔 넣어도 세션이 서버 검증(장비·부상·강도 상한·고강도 횟수·시간)을 통과하는 것만 준다.
     * query가 있으면 이름으로 찾고, 같은 부위 후보가 먼저 온다.
     */
    @Transactional(readOnly = true)
    public List<ExerciseAlternativeResponse> alternatives(Long userId, Long routineId, LocalDate sessionDate,
                                                          int index, String query) {
        SwapContext ctx = swapContext(userId, routineId, sessionDate, index, null);
        PlannedItem current = ctx.items().get(index);
        ExerciseDef currentDef = ctx.byCode().get(current.code());
        Set<String> inSession = ctx.items().stream().map(PlannedItem::code).collect(Collectors.toSet());
        String keyword = normalizeName(query);

        List<ExerciseAlternativeResponse> candidates = new ArrayList<>();
        for (ExerciseDef def : ctx.catalog()) {
            if (def.phase() != current.phase() || inSession.contains(def.code())) {
                continue;
            }
            if (!keyword.isEmpty() && !normalizeName(def.name()).contains(keyword)) {
                continue;
            }
            PlannedItem item = replacementOf(current, def, ctx.conditions());
            if (swapViolation(ctx, index, item, def) != null) {
                continue;
            }
            boolean sameArea = currentDef != null && currentDef.focusArea() == def.focusArea();
            candidates.add(new ExerciseAlternativeResponse(def.code(), def.name(), def.focusArea().name(),
                def.equipment().name(), def.intensity(), item.sets(), item.reps(), item.seconds(), sameArea));
        }
        return candidates.stream()
            .sorted(Comparator.comparing((ExerciseAlternativeResponse alt) -> !alt.sameArea())
                .thenComparingInt(alt -> currentDef == null ? 0 : Math.abs(alt.intensity() - currentDef.intensity()))
                .thenComparing(ExerciseAlternativeResponse::name))
            .limit(MAX_ALTERNATIVES)
            .toList();
    }

    /** index 자리 운동을 newCode로 바꾼다. 후보와 같은 검증을 다시 하고, 통과하면 세션에 저장한다. */
    @Transactional
    public SessionAdjustResponse swap(Long userId, Long routineId, LocalDate sessionDate, ExerciseSwapRequest request) {
        userRepository.findByIdForUpdate(userId)
            .orElseThrow(() -> new BusinessException(ErrorCode.UNAUTHORIZED));
        SwapContext ctx = swapContext(userId, routineId, sessionDate, request.index(), request.currentCode());
        int index = request.index();
        PlannedItem current = ctx.items().get(index);

        ExerciseDef def = ctx.byCode().get(request.newCode());
        if (def == null) {
            throw new BusinessException(ErrorCode.WORKOUT_SWAP_INVALID, "운동 사전에 없는 운동이에요.");
        }
        if (def.code().equals(current.code())) {
            throw new BusinessException(ErrorCode.WORKOUT_SWAP_INVALID, "지금과 같은 운동이에요.");
        }
        if (def.phase() != current.phase()) {
            throw new BusinessException(ErrorCode.WORKOUT_SWAP_INVALID,
                "같은 단계(준비 운동·본운동·마무리)의 운동으로만 바꿀 수 있어요.");
        }
        if (ctx.items().stream().anyMatch(item -> item.code().equals(def.code()))) {
            throw new BusinessException(ErrorCode.WORKOUT_SWAP_INVALID, "이미 오늘 세션에 있는 운동이에요.");
        }
        PlannedItem replacement = replacementOf(current, def, ctx.conditions());
        String violation = swapViolation(ctx, index, replacement, def);
        if (violation != null) {
            throw new BusinessException(ErrorCode.WORKOUT_SWAP_INVALID, violation);
        }

        List<PlannedItem> next = new ArrayList<>(ctx.items());
        next.set(index, replacement);
        WorkoutSession session = ctx.session();
        String note = "운동 교체:" + current.name() + "→" + def.name();
        session.applyAdjustment(session.getFocusArea(), session.getTitle(), session.getPlannedMinutes(),
            writeItems(next), session.getSource(), note);
        return new SessionAdjustResponse(
            ctx.routine().getId(), true, false, AdjustRiskLevel.NONE.name(), note,
            List.of(current.name() + " 대신 " + def.name() + "(으)로 바꿨어요."), toDayResponse(session)
        );
    }

    /**
     * [운동삭제] index 자리 운동을 세션에서 뺀다. 교체와 같은 조건을 보고, 본운동은 하나 이상 남아야 한다.
     * 운동을 빼면 시간·강도는 줄기만 하므로 다른 검증은 필요 없다. 세션 시간(목표 분)은 그대로 둔다.
     */
    @Transactional
    public SessionAdjustResponse removeExercise(Long userId, Long routineId, LocalDate sessionDate,
                                                int index, String currentCode) {
        userRepository.findByIdForUpdate(userId)
            .orElseThrow(() -> new BusinessException(ErrorCode.UNAUTHORIZED));
        if (currentCode == null || currentCode.isBlank()) {
            throw new BusinessException(ErrorCode.WORKOUT_SWAP_INVALID, "뺄 운동 코드는 필수입니다.");
        }
        SwapContext ctx = swapContext(userId, routineId, sessionDate, index, currentCode);
        PlannedItem removed = ctx.items().get(index);
        long mainCount = ctx.items().stream().filter(item -> item.phase() == Phase.MAIN).count();
        if (removed.phase() == Phase.MAIN && mainCount <= 1) {
            throw new BusinessException(ErrorCode.WORKOUT_SWAP_INVALID,
                "본운동은 하나 이상 남아 있어야 해요. 다른 운동으로 바꾸기를 이용해 주세요.");
        }

        List<PlannedItem> next = new ArrayList<>(ctx.items());
        next.remove(index);
        WorkoutSession session = ctx.session();
        String note = "운동 삭제:" + removed.name();
        session.applyAdjustment(session.getFocusArea(), session.getTitle(), session.getPlannedMinutes(),
            writeItems(next), session.getSource(), note);
        return new SessionAdjustResponse(
            ctx.routine().getId(), true, false, AdjustRiskLevel.NONE.name(), note,
            List.of(removed.name() + "을(를) 오늘 운동에서 뺐어요."), toDayResponse(session)
        );
    }

    /**
     * [운동추가] phase 칸 끝에 넣을 수 있는 운동 후보. 세션에 없는 같은 단계 운동 중
     * 넣어도 서버 검증(장비·부상·강도 상한·고강도 횟수·시간)을 통과하는 것만 준다.
     * 오늘 세션 부위에 맞는 운동이 먼저 온다(sameArea).
     */
    @Transactional(readOnly = true)
    public List<ExerciseAlternativeResponse> additions(Long userId, Long routineId, LocalDate sessionDate,
                                                       Phase phase, String query) {
        SwapContext ctx = swapContext(userId, routineId, sessionDate, null, null);
        Set<String> inSession = ctx.items().stream().map(PlannedItem::code).collect(Collectors.toSet());
        String keyword = normalizeName(query);
        List<ExerciseAlternativeResponse> candidates = new ArrayList<>();
        for (ExerciseDef def : ctx.catalog()) {
            if (def.phase() != phase || inSession.contains(def.code())) {
                continue;
            }
            if (!keyword.isEmpty() && !normalizeName(def.name()).contains(keyword)) {
                continue;
            }
            PlannedItem item = additionOf(phase, def, ctx.conditions());
            if (planViolation(ctx, insertAtPhaseEnd(ctx.items(), item), item, def, null) != null) {
                continue;
            }
            candidates.add(new ExerciseAlternativeResponse(def.code(), def.name(), def.focusArea().name(),
                def.equipment().name(), def.intensity(), item.sets(), item.reps(), item.seconds(),
                matchesFocus(ctx.focus(), def)));
        }
        return candidates.stream()
            .sorted(Comparator.comparing((ExerciseAlternativeResponse alt) -> !alt.sameArea())
                .thenComparingInt(ExerciseAlternativeResponse::intensity)
                .thenComparing(ExerciseAlternativeResponse::name))
            .limit(MAX_ALTERNATIVES)
            .toList();
    }

    /** [운동추가] phase 칸 끝에 운동을 넣는다. 후보와 같은 검증을 다시 하고, 통과하면 세션에 저장한다. */
    @Transactional
    public SessionAdjustResponse addExercise(Long userId, Long routineId, LocalDate sessionDate,
                                             ExerciseAddRequest request) {
        userRepository.findByIdForUpdate(userId)
            .orElseThrow(() -> new BusinessException(ErrorCode.UNAUTHORIZED));
        SwapContext ctx = swapContext(userId, routineId, sessionDate, null, null);
        ExerciseDef def = ctx.byCode().get(request.code());
        if (def == null) {
            throw new BusinessException(ErrorCode.WORKOUT_SWAP_INVALID, "운동 사전에 없는 운동이에요.");
        }
        if (def.phase() != request.phase()) {
            throw new BusinessException(ErrorCode.WORKOUT_SWAP_INVALID,
                "이 칸(준비 운동·본운동·마무리)에 넣을 수 없는 운동이에요.");
        }
        if (ctx.items().stream().anyMatch(item -> item.code().equals(def.code()))) {
            throw new BusinessException(ErrorCode.WORKOUT_SWAP_INVALID, "이미 오늘 세션에 있는 운동이에요.");
        }
        PlannedItem item = additionOf(request.phase(), def, ctx.conditions());
        List<PlannedItem> next = insertAtPhaseEnd(ctx.items(), item);
        String violation = planViolation(ctx, next, item, def, null);
        if (violation != null) {
            throw new BusinessException(ErrorCode.WORKOUT_SWAP_INVALID, violation);
        }

        WorkoutSession session = ctx.session();
        String note = "운동 추가:" + def.name();
        session.applyAdjustment(session.getFocusArea(), session.getTitle(), session.getPlannedMinutes(),
            writeItems(next), session.getSource(), note);
        return new SessionAdjustResponse(
            ctx.routine().getId(), true, false, AdjustRiskLevel.NONE.name(), note,
            List.of(def.name() + "을(를) 오늘 운동에 넣었어요."), toDayResponse(session)
        );
    }

    /** 추가할 운동의 분량. 본운동은 사전 기본 분량(수준별 최대 세트 이하), 준비·마무리는 생성기처럼 1세트 기본값이다. */
    static PlannedItem additionOf(Phase phase, ExerciseDef def, WorkoutConditions conditions) {
        if (phase != Phase.MAIN) {
            return new PlannedItem(phase, def.code(), def.name(), 1, def.defaultReps(), def.defaultSeconds(), 0);
        }
        int sets = Math.max(1, Math.min(def.defaultSets(), conditions.level().maxSets()));
        Integer reps = def.unit() == ExerciseUnit.REPS ? def.defaultReps() : null;
        Integer seconds = def.unit() == ExerciseUnit.SECONDS ? def.defaultSeconds() : null;
        return new PlannedItem(Phase.MAIN, def.code(), def.name(), sets, reps, seconds, def.restSeconds());
    }

    /** 운동을 같은 단계 칸의 끝(준비 → 본운동 → 마무리 순서 유지)에 넣은 새 목록. */
    static List<PlannedItem> insertAtPhaseEnd(List<PlannedItem> items, PlannedItem added) {
        int at = (int) items.stream().filter(item -> item.phase().ordinal() <= added.phase().ordinal()).count();
        List<PlannedItem> next = new ArrayList<>(items);
        next.add(at, added);
        return next;
    }

    /** 운동 부위가 오늘 세션 부위(본운동 칸 순서)에 들어가는지. */
    private static boolean matchesFocus(SessionFocus focus, ExerciseDef def) {
        for (int slot = 0; slot < 5; slot++) {
            if (focus.slot(slot) == def.focusArea()) {
                return true;
            }
        }
        return false;
    }

    /** 교체·삭제·추가 공통 확인. index가 null이면(추가) 위치 확인은 하지 않는다. */
    private SwapContext swapContext(Long userId, Long routineId, LocalDate sessionDate, Integer index, String currentCode) {
        WorkoutRoutine routine = routineRepository.findByIdAndUserId(routineId, userId)
            .orElseThrow(() -> new BusinessException(ErrorCode.WORKOUT_ROUTINE_NOT_FOUND));
        WorkoutSession session = sessionRepository
            .findByRoutineIdAndUserIdAndSessionDateAndActiveKeyIsNotNull(routineId, userId, sessionDate)
            .orElseThrow(() -> new BusinessException(ErrorCode.WORKOUT_SESSION_NOT_FOUND));
        if (session.isStartBlocked()) {
            throw new BusinessException(ErrorCode.WORKOUT_SWAP_NOT_ALLOWED,
                "위험 신호로 중단된 세션은 운동을 바꿀 수 없어요.");
        }
        if (sessionDate.isBefore(LocalDate.now(ZONE))) {
            throw new BusinessException(ErrorCode.WORKOUT_SWAP_NOT_ALLOWED, "지난 날짜의 운동은 바꿀 수 없어요.");
        }
        if (logRepository.findByUserIdAndSessionId(userId, session.getId()).isPresent()) {
            throw new BusinessException(ErrorCode.WORKOUT_SWAP_NOT_ALLOWED,
                "이미 기록한 세션은 운동을 바꿀 수 없어요. 기록에서 수행 결과를 고쳐 주세요.");
        }
        List<PlannedItem> items = readItems(session.getItems());
        if (index != null && (index < 0 || index >= items.size())) {
            throw new BusinessException(ErrorCode.WORKOUT_SWAP_INVALID,
                "바꿀 운동을 찾지 못했어요. 화면을 새로고침한 뒤 다시 시도해 주세요.");
        }
        if (index != null && currentCode != null && !currentCode.equals(items.get(index).code())) {
            throw new BusinessException(ErrorCode.WORKOUT_SWAP_NOT_ALLOWED,
                "운동 목록이 이미 바뀌었어요. 화면을 새로고침한 뒤 다시 시도해 주세요.");
        }

        List<ExerciseDef> catalog = catalogRepository.findAllActiveWithLoadAreas().stream()
            .map(ExerciseCatalog::toDef)
            .toList();
        Map<String, ExerciseDef> byCode = catalog.stream()
            .collect(Collectors.toMap(ExerciseDef::code, Function.identity()));

        EnumSet<BodyArea> injuries = EnumSet.noneOf(BodyArea.class);
        injuries.addAll(parseBodyAreas(routine.getInjuriesSnapshot()));
        WorkoutConditions conditions = new WorkoutConditions(
            Goal.fromProfileValue(routine.getGoal()).orElse(Goal.MAINTAIN),
            Level.fromProfileValue(routine.getLevel()),
            routine.getDaysPerWeek(),
            sessionLimitMinutes(session.getPlannedMinutes()),
            parseEquipment(routine.getEquipmentSnapshot()),
            injuries,
            routine.isUnknownInjury(),
            0.0,
            0
        );
        SessionFocus focus = parseSessionFocus(session.getFocusArea());
        HighPolicy highPolicy = evaluateHighPolicy(userId, sessionDate, focus, conditions, NEUTRAL, byCode);
        return new SwapContext(routine, session, items, catalog, byCode, conditions, focus, highPolicy);
    }

    /**
     * 바꿔 넣을 운동의 분량. 본운동은 지금 운동의 세트·휴식을 이어받고(수준별 최대 세트 이하),
     * 횟수·시간은 같은 단위면 이어받고 아니면 사전 기본값을 쓴다. 준비·마무리는 생성기처럼 1세트 기본값이다.
     */
    static PlannedItem replacementOf(PlannedItem current, ExerciseDef def, WorkoutConditions conditions) {
        if (current.phase() != Phase.MAIN) {
            return new PlannedItem(current.phase(), def.code(), def.name(), 1, def.defaultReps(), def.defaultSeconds(), 0);
        }
        int sets = Math.max(1, Math.min(current.sets(), conditions.level().maxSets()));
        Integer reps = null;
        Integer seconds = null;
        if (def.unit() == ExerciseUnit.REPS) {
            reps = current.reps() != null ? current.reps() : def.defaultReps();
        } else {
            seconds = current.seconds() != null ? current.seconds() : def.defaultSeconds();
        }
        return new PlannedItem(Phase.MAIN, def.code(), def.name(), sets, reps, seconds, current.restSeconds());
    }

    /**
     * 바꾼 세션이 검증을 통과하지 못하는 이유. 통과하면 null.
     * 바꾸지 않은 운동의 기존 판정은 보지 않고(이미 저장 때 검증됨), 새 운동과 세션 전체 조건(시간·본운동)만 본다.
     */
    private String swapViolation(SwapContext ctx, int index, PlannedItem replacement, ExerciseDef def) {
        List<PlannedItem> next = new ArrayList<>(ctx.items());
        next.set(index, replacement);
        return planViolation(ctx, next, replacement, def, ctx.byCode().get(ctx.items().get(index).code()));
    }

    /**
     * 새 운동(def)이 들어간 세션(next)이 검증을 통과하지 못하는 이유. 통과하면 null.
     * replacedDef는 교체로 빠지는 운동(추가면 null)이며, 고강도 개수가 늘어나는지 판단에 쓴다.
     */
    private String planViolation(SwapContext ctx, List<PlannedItem> next, PlannedItem added, ExerciseDef def,
                                 ExerciseDef replacedDef) {
        SessionPlan plan = new SessionPlan(ctx.session().getSessionDate(), ctx.focus(), ctx.session().getTitle(),
            next, ctx.session().getSource(), ctx.highPolicy().intensityCap());
        for (Violation violation : validator.validate(plan, ctx.conditions(), ctx.byCode())) {
            if (violation.exerciseCode() != null && !violation.exerciseCode().equals(def.code())) {
                continue;
            }
            return switch (violation.type()) {
                case EQUIPMENT_NOT_OWNED -> "가진 장비로는 할 수 없는 운동이에요.";
                case INJURY_CONFLICT -> "불편한 부위에 부담이 가는 운동이에요.";
                case INTENSITY_EXCEEDED -> "지금 수준·컨디션 기준보다 강도가 높은 운동이에요.";
                case TIME_EXCEEDED -> "이 운동을 넣으면 오늘 운동 시간(" + ctx.conditions().sessionMinutes() + "분)을 넘어요.";
                case DOSAGE_OUT_OF_RANGE -> "이 운동의 분량이 안전 기준을 벗어나요.";
                default -> "안전 기준을 통과하지 못하는 운동이에요.";
            };
        }
        if (added.phase() == Phase.MAIN && def.isHigh() && (replacedDef == null || !replacedDef.isHigh())) {
            long highCount = plan.itemsOf(Phase.MAIN).stream()
                .map(item -> ctx.byCode().get(item.code()))
                .filter(found -> found != null && found.isHigh())
                .count();
            if (highCount > ctx.highPolicy().highAllowed()) {
                return "오늘은 고강도 운동을 더 넣을 수 없어요.";
            }
        }
        return null;
    }

    /** 세션 시간을 허용 값(15·30·45·60) 중 같거나 큰 값으로 올린다. 예전 추정치(14분 등) 세션도 원래 목표로 본다. */
    static int sessionLimitMinutes(int plannedMinutes) {
        return WorkoutConditions.ALLOWED_MINUTES.stream()
            .filter(allowed -> allowed >= plannedMinutes)
            .min(Integer::compare)
            .orElse(60);
    }

    private static String normalizeName(String value) {
        return value == null ? "" : value.replaceAll("\\s+", "").toLowerCase(Locale.ROOT);
    }

    private record SwapContext(
        WorkoutRoutine routine,
        WorkoutSession session,
        List<PlannedItem> items,
        List<ExerciseDef> catalog,
        Map<String, ExerciseDef> byCode,
        WorkoutConditions conditions,
        SessionFocus focus,
        HighPolicy highPolicy
    ) {
    }

    private HighPolicy evaluateHighPolicy(Long userId, LocalDate sessionDate, SessionFocus targetFocus,
                                          WorkoutConditions conditions, SessionAdjustment adjustment,
                                          Map<String, ExerciseDef> byCode) {
        int baseCap = conditions.intensityCap();

        if (targetFocus == SessionFocus.RECOVERY) {
            return new HighPolicy(1, 0, false, false, false);
        }
        if (adjustment.intensityIntent() == IntensityIntent.LIGHTER) {
            return new HighPolicy(Math.max(1, baseCap - 1), 0, false, false, false);
        }
        if (adjustment.poorCondition()) {
            // 컨디션 저하 시 다른 부위라도 고강도(3) 차단
            return new HighPolicy(Math.min(baseCap, 2), 0, true, false, false);
        }
        if (adjustment.riskLevel() == AdjustRiskLevel.PAIN) {
            return new HighPolicy(Math.min(baseCap, 2), 0, false, false, false);
        }

        // 같은 주(월~일) 활성 세션과 인접일(어제·내일) 고강도 배치 확인
        LocalDate monday = sessionDate.with(TemporalAdjusters.previousOrSame(DayOfWeek.MONDAY));
        LocalDate sunday = monday.plusDays(6);
        LocalDate queryFrom = sessionDate.minusDays(1).isBefore(monday) ? sessionDate.minusDays(1) : monday;
        LocalDate queryTo = sessionDate.plusDays(1).isAfter(sunday) ? sessionDate.plusDays(1) : sunday;

        List<WorkoutSession> nearbySessions = sessionRepository.findActiveBetween(userId, queryFrom, queryTo);
        int otherHighSessionsInWeek = 0;
        boolean adjacentSameFocusHigh = false;

        for (WorkoutSession other : nearbySessions) {
            if (other.getSessionDate().equals(sessionDate)) {
                continue;
            }
            if (!hasHighExercise(other, byCode)) {
                continue;
            }
            if (!other.getSessionDate().isBefore(monday) && !other.getSessionDate().isAfter(sunday)) {
                otherHighSessionsInWeek++;
            }
            boolean isAdjacent = other.getSessionDate().equals(sessionDate.minusDays(1))
                || other.getSessionDate().equals(sessionDate.plusDays(1));
            if (isAdjacent && isSameFocus(other.getFocusArea(), targetFocus)) {
                adjacentSameFocusHigh = true;
            }
        }

        boolean levelAllowsHigh = baseCap >= 3 && conditions.level().highPerSession() > 0;
        boolean weeklyLimitReached = otherHighSessionsInWeek >= conditions.level().highSessionsPerWeek();

        if (!levelAllowsHigh) {
            return new HighPolicy(baseCap, 0, false, false, false);
        }
        if (adjacentSameFocusHigh) {
            return new HighPolicy(2, 0, false, true, false);
        }
        if (weeklyLimitReached) {
            return new HighPolicy(2, 0, false, false, true);
        }
        return new HighPolicy(3, conditions.level().highPerSession(), false, false, false);
    }

    private SessionPlan validateOrFallback(SessionPlan candidate, WorkoutConditions conditions,
                                           Map<String, ExerciseDef> byCode, int highAllowed, LocalDate date) {
        if (passesValidation(candidate, conditions, byCode, highAllowed)) {
            return candidate;
        }
        log.info("조정 세션 검증 위반으로 기본 세션 대체: date={}", date);
        SessionPlan fallback = defaultRoutineProvider.build(conditions, byCode, date);
        if (passesValidation(fallback, conditions, byCode, highAllowed)) {
            return fallback;
        }
        return null;
    }

    private boolean passesValidation(SessionPlan plan, WorkoutConditions conditions,
                                     Map<String, ExerciseDef> byCode, int highAllowed) {
        List<Violation> violations = validator.validate(plan, conditions, byCode);
        if (!violations.isEmpty()) {
            return false;
        }
        long highCount = plan.itemsOf(Phase.MAIN).stream()
            .map(item -> byCode.get(item.code()))
            .filter(def -> def != null && def.isHigh())
            .count();
        return highCount <= highAllowed;
    }

    private boolean hasHighExercise(WorkoutSession session, Map<String, ExerciseDef> byCode) {
        return readItems(session.getItems()).stream()
            .filter(item -> item.phase() == Phase.MAIN)
            .map(item -> byCode.get(item.code()))
            .anyMatch(def -> def != null && def.isHigh());
    }

    private static boolean isSameFocus(String otherFocusArea, SessionFocus targetFocus) {
        return parseSessionFocus(otherFocusArea) == targetFocus;
    }

    private static List<String> buildNotices(SessionAdjustment adjustment, HighPolicy highPolicy,
                                             SessionPlan validated) {
        List<String> notices = new ArrayList<>();
        if (adjustment.riskLevel() == AdjustRiskLevel.PAIN && !adjustment.excludedAreas().isEmpty()) {
            String labels = adjustment.excludedAreas().stream()
                .map(BodyArea::label)
                .sorted()
                .collect(Collectors.joining("·"));
            notices.add(NOTICE_PAIN.formatted(labels));
        }
        if (highPolicy.blockedByPoorCondition()) {
            notices.add(NOTICE_POOR_CONDITION);
        }
        if (highPolicy.blockedByAdjacentSameFocus()) {
            notices.add(NOTICE_ADJACENT_HIGH_BLOCKED);
        } else if (highPolicy.blockedByWeeklyLimit()) {
            notices.add(NOTICE_WEEKLY_HIGH_LIMIT);
        }
        if (SessionPlan.SOURCE_DEFAULT.equals(validated.source())) {
            notices.add(WorkoutRoutineService.NOTICE_DEFAULT);
        }
        return notices;
    }

    private DayResponse toDayResponse(WorkoutSession session) {
        List<PlannedItem> items = readItems(session.getItems());
        String dayOfWeek = session.getSessionDate().getDayOfWeek().name().substring(0, 3);
        return new DayResponse(
            session.getSessionDate(),
            dayOfWeek,
            false,
            session.getId(),
            session.getFocusArea(),
            session.getTitle(),
            session.getPlannedMinutes(),
            session.getSource(),
            session.isAdjusted(),
            session.getAdjustNote(),
            session.isStartBlocked(),
            itemsOf(items, Phase.WARM_UP),
            itemsOf(items, Phase.MAIN),
            itemsOf(items, Phase.COOL_DOWN)
        );
    }

    private static List<ItemResponse> itemsOf(List<PlannedItem> items, Phase phase) {
        return items.stream()
            .filter(item -> item.phase() == phase)
            .map(item -> new ItemResponse(item.code(), item.name(), item.sets(), item.reps(), item.seconds(),
                item.restSeconds()))
            .toList();
    }

    private static SessionFocus parseSessionFocus(String value) {
        if (value == null || value.isBlank()) {
            return SessionFocus.FULL_BODY;
        }
        try {
            return SessionFocus.valueOf(value.trim());
        } catch (IllegalArgumentException e) {
            return SessionFocus.FULL_BODY;
        }
    }

    private static Set<Equipment> parseEquipment(String snapshot) {
        EnumSet<Equipment> result = EnumSet.of(Equipment.BODYWEIGHT);
        if (snapshot == null || snapshot.isBlank()) {
            return result;
        }
        Arrays.stream(snapshot.split(","))
            .map(String::trim)
            .filter(s -> !s.isEmpty())
            .forEach(name -> {
                try {
                    result.add(Equipment.valueOf(name));
                } catch (IllegalArgumentException ignored) {
                    // 알 수 없는 스냅샷 값은 무시
                }
            });
        return result;
    }

    private static Set<BodyArea> parseBodyAreas(String snapshot) {
        EnumSet<BodyArea> result = EnumSet.noneOf(BodyArea.class);
        if (snapshot == null || snapshot.isBlank()) {
            return result;
        }
        Arrays.stream(snapshot.split(","))
            .map(String::trim)
            .filter(s -> !s.isEmpty())
            .forEach(name -> {
                try {
                    result.add(BodyArea.valueOf(name));
                } catch (IllegalArgumentException ignored) {
                    // 알 수 없는 스냅샷 값은 무시
                }
            });
        return result;
    }

    private String writeItems(List<PlannedItem> items) {
        try {
            return objectMapper.writeValueAsString(items);
        } catch (JsonProcessingException e) {
            throw new IllegalStateException("운동 목록을 저장 형식으로 바꾸지 못했습니다.", e);
        }
    }

    private List<PlannedItem> readItems(String json) {
        try {
            return objectMapper.readValue(json, ITEMS_TYPE);
        } catch (JsonProcessingException e) {
            throw new IllegalStateException("저장된 운동 목록을 읽지 못했습니다.", e);
        }
    }

    private record HighPolicy(
        int intensityCap,
        int highAllowed,
        boolean blockedByPoorCondition,
        boolean blockedByAdjacentSameFocus,
        boolean blockedByWeeklyLimit
    ) {
    }
}
