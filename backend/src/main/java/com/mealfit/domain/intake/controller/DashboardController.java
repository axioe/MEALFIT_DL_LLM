package com.mealfit.domain.intake.controller;

import com.mealfit.domain.intake.dto.DashboardResponse;
import com.mealfit.domain.intake.service.DashboardService;
import com.mealfit.global.web.CurrentUserId;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.time.LocalDate;
import lombok.RequiredArgsConstructor;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@Tag(name = "Dashboard", description = "대시보드 실데이터 집계 (오늘 식단·섭취·임박 재료·부족분·오늘의 운동)")
@RestController
@RequestMapping("/api/v1/dashboard")
@RequiredArgsConstructor
// [대시보드]
public class DashboardController {

    private final DashboardService dashboardService;

    @Operation(summary = "조회일(미지정 시 한국 시간 오늘) 기준 본인 대시보드 실데이터 집계 조회")
    @GetMapping
    public DashboardResponse getDashboard(
        @CurrentUserId Long userId,
        @RequestParam(required = false)
        @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate date
    ) {
        return dashboardService.getDashboard(userId, date);
    }
}
