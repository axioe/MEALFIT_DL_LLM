package com.mealfit.domain.inventory.service;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.mealfit.domain.inventory.dto.*;
import com.mealfit.domain.inventory.entity.InventoryBatchRequest;
import com.mealfit.domain.inventory.repository.InventoryBatchRequestRepository;
import com.mealfit.domain.user.repository.UserRepository;
import com.mealfit.global.exception.BusinessException;
import com.mealfit.global.exception.ErrorCode;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HashMap;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.function.Supplier;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;

@Service
@RequiredArgsConstructor
public class InventoryBatchService {
    private final UserRepository users;
    private final InventoryBatchRequestRepository requests;
    private final InventoryService inventory;
    private final ObjectMapper mapper;
    private final ExpiryPredictionService expiryPredictions;
    private final TransactionTemplate transaction;

    // 사용자별 직렬화와 단일 트랜잭션으로 전체 입고·최초 응답을 한 번만 확정함
    public BatchStockInResponse stockIn(Long userId, BatchStockInRequest request) {
        String key = UUID.fromString(request.clientRequestId()).toString();
        // AI 서비스 호출은 회원 잠금과 트랜잭션 밖에서 끝낸다. 이미 처리한 요청은 다시 조회하지 않는다.
        var prepared = requests.findByUserIdAndClientRequestId(userId, key).isPresent()
                ? Map.<List<Object>, Supplier<ExpiryPredictionService.Response>>of() : preview(userId, request.items());
        return transaction.execute(status -> save(userId, key, request, prepared));
    }

    // 조회 오류는 담아 두었다가 제안 검사를 통과한 뒤에 던진다 (오류 응답 순서 유지)
    private Map<List<Object>, Supplier<ExpiryPredictionService.Response>> preview(Long userId, List<StockInRequest> items) {
        var prepared = new HashMap<List<Object>, Supplier<ExpiryPredictionService.Response>>();
        items.stream().filter(item -> item.acceptedExpiryProposalToken() != null).forEach(item ->
                prepared.computeIfAbsent(conditions(item), ignored -> {
                    try {
                        var result = expiryPredictions.previewStockIn(
                                userId, item.ingredientName().trim(), item.storageLocation(), item.stockedOn());
                        return () -> result;
                    } catch (BusinessException failure) {
                        return () -> { throw failure; };
                    }
                }));
        return prepared;
    }

    // 기준표 결과를 정하는 값: 재료명, 보관 위치, 입고일
    private static List<Object> conditions(StockInRequest item) {
        return java.util.Arrays.asList(item.ingredientName().trim(), item.storageLocation(), item.stockedOn());
    }

    private BatchStockInResponse save(Long userId, String key, BatchStockInRequest request,
                                      Map<List<Object>, Supplier<ExpiryPredictionService.Response>> prepared) {
        users.findByIdForUpdate(userId).orElseThrow(() -> new BusinessException(ErrorCode.UNAUTHORIZED));
        try {
            String hash = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
                    .digest(mapper.writeValueAsString(request.items()).getBytes(StandardCharsets.UTF_8)));
            var previous = requests.findByUserIdAndClientRequestId(userId, key);
            if (previous.isPresent()) {
                if (!previous.get().getPayloadSha256().equals(hash))
                    throw new BusinessException(ErrorCode.INVALID_STATUS_TRANSITION);
                return mapper.readValue(previous.get().getResponseJson(), BatchStockInResponse.class);
            }
            var lots = request.items().stream().map(item -> inventory.stockIn(userId, item,
                    item.acceptedExpiryProposalToken() == null ? null : prepared.get(conditions(item)))).toList();
            var result = new BatchStockInResponse(key, lots);
            requests.saveAndFlush(new InventoryBatchRequest(userId, key, hash, mapper.writeValueAsString(result)));
            return result;
        } catch (JsonProcessingException | NoSuchAlgorithmException error) {
            throw new BusinessException(ErrorCode.INTERNAL_ERROR);
        }
    }
}
