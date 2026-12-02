package com.mealfit.domain.intake.controller;

import com.mealfit.domain.intake.dto.CalendarResponse;
import com.mealfit.domain.intake.service.CalendarService;
import com.mealfit.global.web.CurrentUserId;
import io.swagger.v3.oas.annotations.Operation;
import java.time.LocalDate;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

@RestController
@RequiredArgsConstructor
public class CalendarController {
    private final CalendarService calendar;

    @GetMapping("/api/v1/calendar")
    @Operation(summary = "계정별 달력 식단·섭취·운동 기록 조회 (최대 6주)")
    public CalendarResponse get(@CurrentUserId Long userId, @RequestParam LocalDate from, @RequestParam LocalDate to) {
        return calendar.get(userId, from, to);
    }
}
