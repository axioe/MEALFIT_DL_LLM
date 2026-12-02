package com.mealfit.domain.user.dto;

import jakarta.validation.constraints.DecimalMax;
import jakarta.validation.constraints.DecimalMin;
import jakarta.validation.constraints.Digits;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import java.math.BigDecimal;
import java.time.LocalDate;

public record WeightRecord(LocalDate date, BigDecimal weight, String memo) {
    public record Input(@NotNull @DecimalMin("30") @DecimalMax("250") @Digits(integer = 3, fraction = 1)
                        BigDecimal weight, @Size(max = 200) String memo) {}
}
