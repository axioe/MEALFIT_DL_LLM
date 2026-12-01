package com.mealfit.domain.inventory.dto;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.List;
import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.databind.JsonNode;

public record ReceiptResponse(String modelVersion, String status, LocalDate purchaseDate,
        List<Item> items, List<String> warnings, long elapsedMs) {
    public record Item(String productName, String ingredientName, BigDecimal quantity, String unit,
            BigDecimal netQuantity, String netUnit, BigDecimal price, double textConfidence,
            String parsingStatus, boolean requiresConfirmation, String mappingStatus,
            BigDecimal packageCount, BigDecimal purchaseQuantity, String purchaseUnit, String quantityStatus,
            String ingredientCandidateName, String standardMatchStatus, WeightCandidate weightCandidate,
            // V5_REREAD: 깨진 규격을 보조 OCR이 다시 읽어 채운 수량 (화면에서 출처를 표시하고 사용자가 확인)
            String quantitySource) {}

    public record WeightCandidate(String quantity, String unit, Double textConfidence, String source,
            Boolean requiresConfirmation, String scope) {
        // 손상된 선택 필드 때문에 정상 v3 결과 전체를 버리지 않음
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public static WeightCandidate read(JsonNode value) {
            if (value == null || !value.isObject()) return null;
            return new WeightCandidate(text(value, "quantity"), text(value, "unit"),
                    value.path("textConfidence").isNumber() ? value.path("textConfidence").doubleValue() : null,
                    text(value, "source"), value.path("requiresConfirmation").isBoolean()
                        ? value.path("requiresConfirmation").booleanValue() : null, text(value, "scope"));
        }

        // 문자열 필드에 숫자나 객체를 묵시적으로 변환하지 않음
        private static String text(JsonNode value, String key) {
            return value.path(key).isTextual() ? value.path(key).textValue() : null;
        }
    }
}
