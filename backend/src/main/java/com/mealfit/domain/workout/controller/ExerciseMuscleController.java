package com.mealfit.domain.workout.controller;

import com.mealfit.domain.workout.dto.ExerciseMusclesResponse;
import com.mealfit.domain.workout.service.ExerciseMuscleService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.util.List;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@Tag(name = "ExerciseMuscle", description = "운동별 자극 근육 (운동 화면 근육 그림 표시용, 참고)")
@RestController
@RequestMapping("/api/v1/workout-exercises")
@RequiredArgsConstructor
// [운동근육]
public class ExerciseMuscleController {

    private final ExerciseMuscleService exerciseMuscleService;

    @Operation(summary = "활성 운동 전체의 주요·보조 자극 근육")
    @GetMapping("/muscles")
    public List<ExerciseMusclesResponse> muscles() {
        return exerciseMuscleService.allMuscles();
    }
}
