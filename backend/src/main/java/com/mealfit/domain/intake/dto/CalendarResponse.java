package com.mealfit.domain.intake.dto;

import java.time.LocalDate;
import java.util.List;
import com.mealfit.domain.workout.dto.WorkoutLogResponse;

public record CalendarResponse(List<Meal> meals, List<WorkoutLogResponse> workouts) {
    public record Meal(long id, LocalDate date, String mealType, String status, String intakeStatus,
                       long recipeId, String recipeName) {}
}
