package com.mealfit.domain.intake.dto;

import com.mealfit.domain.intake.entity.IntakeStatus;
import com.mealfit.domain.inventory.dto.LotResponse;
import com.mealfit.domain.mealplan.dto.MealPlanResponse;
import com.mealfit.domain.mealplan.entity.MealPlanStatus;
import com.mealfit.domain.mealplan.entity.MealType;
import com.mealfit.domain.shopping.dto.ShoppingItemResponse;
import com.mealfit.domain.workout.entity.WorkoutLogStatus;
import java.time.LocalDate;
import java.util.List;

/**
 * [대시보드] 조회일 기준 식단·섭취·임박 재료·장보기 부족분·오늘의 운동 요약 응답 (FR-DASH-01~04, DOM-06).
 */
public record DashboardResponse(
    LocalDate date,
    List<MealSummary> meals,
    List<LotResponse> expiringLots,
    List<ShoppingItemResponse> shortages,
    WorkoutSummary workout
) {

    public record MealSummary(
        Long id,
        LocalDate planDate,
        MealType mealType,
        MealPlanStatus status,
        int servings,
        String recommendationReason,
        MealPlanResponse.RecipeSummary recipe,
        boolean cooked,
        IntakeStatus intakeStatus
    ) {

        public static MealSummary from(MealPlanResponse plan, IntakeStatus intakeStatus) {
            return new MealSummary(
                plan.id(),
                plan.planDate(),
                plan.mealType(),
                plan.status(),
                plan.servings(),
                plan.recommendationReason(),
                plan.recipe(),
                plan.cooked(),
                intakeStatus
            );
        }
    }

    /** 오늘의 운동 상태: 예정 세션 있음 / 휴식일 / 루틴 없음 (QA-32) */
    public enum WorkoutDayState {
        SESSION,
        REST_DAY,
        NO_ROUTINE
    }

    public record WorkoutSummary(
        WorkoutDayState state,
        Long routineId,
        Long sessionId,
        String focusArea,
        String title,
        Integer plannedMinutes,
        int totalExerciseCount,
        List<String> mainExerciseNames,
        boolean adjusted,
        String adjustNote,
        boolean startBlocked,
        WorkoutLogStatus logStatus,
        Integer actualMinutes,
        int weeklyPlannedSessions,
        int weeklyCompletedCount,
        int weeklyTotalActualMinutes
    ) {
    }
}
