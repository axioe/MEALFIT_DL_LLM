package com.mealfit.domain.intake.service;

import com.mealfit.domain.intake.dto.DashboardResponse;
import com.mealfit.domain.intake.dto.DashboardResponse.MealSummary;
import com.mealfit.domain.intake.dto.DashboardResponse.WorkoutDayState;
import com.mealfit.domain.intake.dto.DashboardResponse.WorkoutSummary;
import com.mealfit.domain.intake.dto.IntakeLogResponse;
import com.mealfit.domain.intake.entity.IntakeStatus;
import com.mealfit.domain.inventory.dto.LotResponse;
import com.mealfit.domain.inventory.entity.ExpirationStatus;
import com.mealfit.domain.inventory.entity.LotStatus;
import com.mealfit.domain.inventory.repository.InventoryLotRepository;
import com.mealfit.domain.mealplan.dto.MealPlanRecommendResponse;
import com.mealfit.domain.mealplan.service.MealPlanService;
import com.mealfit.domain.shopping.dto.ShoppingItemResponse;
import com.mealfit.domain.shopping.entity.ShoppingItemStatus;
import com.mealfit.domain.shopping.repository.ShoppingItemRepository;
import com.mealfit.domain.workout.dto.RoutineResponse;
import com.mealfit.domain.workout.dto.RoutineResponse.DayResponse;
import com.mealfit.domain.workout.dto.RoutineResponse.ItemResponse;
import com.mealfit.domain.workout.dto.WorkoutWeeklySummaryResponse;
import com.mealfit.domain.workout.dto.WorkoutWeeklySummaryResponse.SessionSummaryItem;
import com.mealfit.domain.workout.service.WorkoutLogService;
import com.mealfit.domain.workout.service.WorkoutRoutineService;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.Comparator;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * [대시보드] 조회일(Asia/Seoul) 기준 식단·섭취·임박 재료·장보기 부족분·오늘의 운동 요약 집계 서비스 (DOM-06).
 * - 모든 조회는 @CurrentUserId 본인 데이터만 읽는다.
 * - 오늘의 운동은 SESSION / REST_DAY / NO_ROUTINE 3가지 상태를 명확히 구분한다 (FR-DASH-04, QA-32).
 */
@Service
@RequiredArgsConstructor
@Transactional(readOnly = true)
public class DashboardService {

    static final ZoneId ZONE = ZoneId.of("Asia/Seoul");

    private static final Map<ExpirationStatus, Integer> EXPIRATION_PRIORITY = Map.of(
        ExpirationStatus.EXPIRED, 0,
        ExpirationStatus.TODAY, 1,
        ExpirationStatus.IMMINENT, 2
    );

    private final MealPlanService mealPlanService;
    private final IntakeLogService intakeLogService;
    private final InventoryLotRepository inventoryLotRepository;
    private final ShoppingItemRepository shoppingItemRepository;
    private final WorkoutRoutineService workoutRoutineService;
    private final WorkoutLogService workoutLogService;

    public DashboardResponse getDashboard(Long userId, LocalDate date) {
        LocalDate targetDate = date != null ? date : LocalDate.now(ZONE);

        List<MealSummary> meals = aggregateMeals(userId, targetDate);
        List<LotResponse> expiringLots = aggregateExpiringLots(userId, targetDate);
        List<ShoppingItemResponse> shortages = aggregateShortages(userId);
        WorkoutSummary workout = aggregateWorkout(userId, targetDate);

        return new DashboardResponse(targetDate, meals, expiringLots, shortages, workout);
    }

    private List<MealSummary> aggregateMeals(Long userId, LocalDate targetDate) {
        MealPlanRecommendResponse dayPlans = mealPlanService.getByDate(userId, targetDate);
        Map<Long, IntakeStatus> intakeByPlanId = intakeLogService.getByDate(userId, targetDate).stream()
            .collect(Collectors.toMap(
                IntakeLogResponse::mealPlanId,
                IntakeLogResponse::intakeStatus,
                (first, second) -> second
            ));

        return dayPlans.mealPlans().stream()
            .map(plan -> MealSummary.from(plan, intakeByPlanId.get(plan.id())))
            .toList();
    }

    private List<LotResponse> aggregateExpiringLots(Long userId, LocalDate targetDate) {
        return inventoryLotRepository.findByUserIdAndStatusOrderByExpiryDateAsc(userId, LotStatus.ACTIVE).stream()
            .map(lot -> LotResponse.from(lot, targetDate))
            .filter(lot -> EXPIRATION_PRIORITY.containsKey(lot.expirationStatus()))
            .sorted(Comparator
                .comparingInt((LotResponse lot) -> EXPIRATION_PRIORITY.get(lot.expirationStatus()))
                .thenComparing(LotResponse::expiryDate, Comparator.nullsLast(Comparator.naturalOrder()))
                .thenComparing(LotResponse::id))
            .toList();
    }

    private List<ShoppingItemResponse> aggregateShortages(Long userId) {
        return shoppingItemRepository.findByUserIdOrderByIdAsc(userId).stream()
            .filter(item -> item.getStatus() != ShoppingItemStatus.PURCHASED)
            .map(ShoppingItemResponse::from)
            .toList();
    }

    private WorkoutSummary aggregateWorkout(Long userId, LocalDate targetDate) {
        RoutineResponse routine = workoutRoutineService.current(userId, targetDate);
        WorkoutWeeklySummaryResponse weekly = workoutLogService.getWeeklySummary(userId, targetDate);

        DayResponse day = routine.days().stream()
            .filter(item -> targetDate.equals(item.date()))
            .findFirst()
            .orElse(null);

        int weeklyPlanned = weekly.plannedSessions();
        int weeklyCompleted = weekly.completedCount();
        int weeklyMinutes = weekly.totalActualMinutes();

        if (day != null && day.sessionId() != null) {
            SessionSummaryItem logged = weekly.items().stream()
                .filter(item -> day.sessionId().equals(item.sessionId()))
                .findFirst()
                .orElse(null);

            List<ItemResponse> warmUp = day.warmUp() != null ? day.warmUp() : List.of();
            List<ItemResponse> exercises = day.exercises() != null ? day.exercises() : List.of();
            List<ItemResponse> coolDown = day.coolDown() != null ? day.coolDown() : List.of();
            int totalCount = warmUp.size() + exercises.size() + coolDown.size();
            List<String> mainNames = exercises.stream().map(ItemResponse::name).toList();

            return new WorkoutSummary(
                WorkoutDayState.SESSION,
                routine.routineId(),
                day.sessionId(),
                day.focusArea(),
                day.title(),
                day.durationMinutes(),
                totalCount,
                mainNames,
                Boolean.TRUE.equals(day.adjusted()),
                day.adjustNote(),
                Boolean.TRUE.equals(day.startBlocked()),
                logged != null ? logged.status() : null,
                logged != null && logged.status() != null ? logged.actualMinutes() : null,
                weeklyPlanned,
                weeklyCompleted,
                weeklyMinutes
            );
        }

        WorkoutDayState state = (day != null && day.restDay())
            ? WorkoutDayState.REST_DAY
            : WorkoutDayState.NO_ROUTINE;

        return new WorkoutSummary(
            state,
            routine.routineId(),
            null,
            null,
            null,
            null,
            0,
            List.of(),
            false,
            null,
            false,
            null,
            null,
            weeklyPlanned,
            weeklyCompleted,
            weeklyMinutes
        );
    }
}
