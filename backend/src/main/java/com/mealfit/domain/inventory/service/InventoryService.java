package com.mealfit.domain.inventory.service;

import com.mealfit.domain.inventory.dto.InventoryAction;
import com.mealfit.domain.inventory.dto.InventoryResponse;
import com.mealfit.domain.inventory.dto.LotResponse;
import com.mealfit.domain.inventory.dto.StockInRequest;
import com.mealfit.domain.inventory.dto.TransactionResponse;
import com.mealfit.domain.inventory.dto.UpdateLotRequest;
import com.mealfit.domain.inventory.entity.ExpirationStatus;
import com.mealfit.domain.inventory.entity.InventoryLot;
import com.mealfit.domain.inventory.entity.InventoryTransaction;
import com.mealfit.domain.inventory.entity.InventoryTransactionType;
import com.mealfit.domain.inventory.entity.LotStatus;
import com.mealfit.domain.inventory.repository.InventoryLotRepository;
import com.mealfit.domain.inventory.repository.InventoryTransactionRepository;
import com.mealfit.domain.recipe.model.Quantity;
import com.mealfit.global.exception.BusinessException;
import com.mealfit.global.exception.ErrorCode;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Supplier;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@RequiredArgsConstructor
@Transactional(readOnly = true)
public class InventoryService {

    private final InventoryLotRepository lotRepository;
    private final InventoryTransactionRepository transactionRepository;
    private final ExpiryPredictionService expiryPredictions;

    /**
     * 냉장고 목록. 같은 재료는 단위 계열로 묶는다 (1kg 묶음과 300g 묶음 → 한 그룹, 1300g).
     * 그룹 단위와 합계는 기본 단위(g·ml, 그 밖의 단위는 입력 그대로)이고, 묶음은 원래 단위를 유지한다.
     * 조리 차감·장보기 부족량과 같은 환산 규칙(Quantity)을 쓴다.
     */
    public InventoryResponse getInventory(Long userId) {
        LocalDate today = LocalDate.now(ZoneId.of("Asia/Seoul"));
        Map<IngredientKey, List<InventoryLot>> groups = new LinkedHashMap<>();
        for (InventoryLot lot : lotRepository.findByUserIdOrderByExpiryDateAscIdAsc(userId)) {
            groups.computeIfAbsent(new IngredientKey(lot.getIngredientName().strip(), baseQuantity(lot).unit()),
                    key -> new ArrayList<>()).add(lot);
        }
        List<InventoryResponse.IngredientGroup> responses = groups.entrySet().stream()
                .map(entry -> toGroup(entry.getKey(), entry.getValue(), today)).toList();
        return new InventoryResponse(today, responses);
    }

    @Transactional
    public LotResponse stockIn(Long userId, StockInRequest request) {
        return stockIn(userId, request, null);
    }

    /** prepared: 일괄 입고가 잠금 전에 조회해 둔 소비기한 기준표 결과 (없으면 null) */
    @Transactional
    public LotResponse stockIn(Long userId, StockInRequest request, Supplier<ExpiryPredictionService.Response> prepared) {
        InventoryLot lot = lotRepository.save(InventoryLot.builder()
                .userId(userId).ingredientName(request.ingredientName().trim())
                .quantity(request.quantity()).unit(request.unit().trim()).expiryDate(request.expiryDate())
                .storageLocation(request.storageLocation()).minStockQty(request.minStockQty())
                .memo(request.memo()).build());
        applyConditions(lot, request.stockedOn(), request.isOpened(), request.openedDate(), request.stockInSource());
        if(request.acceptedExpiryProposalToken()!=null) expiryPredictions.acceptStockIn(userId,lot,request,prepared);
        saveTransaction(userId, lot, InventoryTransactionType.STOCK_IN, request.quantity(), request.memo());
        return LotResponse.from(lot, LocalDate.now(ZoneId.of("Asia/Seoul")));
    }

    @Transactional
    public LotResponse update(Long userId, Long id, UpdateLotRequest request) {
        validateRequest(request);
        InventoryLot lot = lotRepository.findForUpdate(id, userId)
                .orElseThrow(() -> new BusinessException(ErrorCode.INVENTORY_NOT_FOUND));
        if (request.acceptedExpiryProposalToken() != null) {
            if (request.action()!=InventoryAction.ADJUST || request.quantity()!=null || request.storageLocation()!=null
                    || request.expiryDate()!=null || request.clearExpiryDate()!=null || request.minStockQty()!=null
                    || request.memo()!=null || request.stockedOn()!=null || request.isOpened()!=null
                    || request.openedDate()!=null || request.stockInSource()!=null)
                throw new BusinessException(ErrorCode.EXPIRY_INVALID);
            expiryPredictions.accept(userId,lot,request.acceptedExpiryProposalToken());
            lotRepository.flush();
            return LotResponse.from(lot,LocalDate.now(ZoneId.of("Asia/Seoul")));
        }
        String expiryBefore=expiryPredictions.snapshot(lot);
        BigDecimal before = lot.getQuantity();
        InventoryTransactionType type;
        if (request.action() == InventoryAction.DISPOSE) {
            lot.dispose(request.quantity());
            type = InventoryTransactionType.DISPOSE;
        } else {
            lot.adjust(request.quantity(), request.storageLocation(), request.expiryDate(),
                    Boolean.TRUE.equals(request.clearExpiryDate()), request.minStockQty(), request.memo());
            applyConditions(lot, request.stockedOn(), request.isOpened(), request.openedDate(), request.stockInSource());
            expiryPredictions.recordChange(userId,lot,expiryBefore);
            type = InventoryTransactionType.ADJUST;
        }
        BigDecimal change = lot.getQuantity().subtract(before);
        if (change.signum() != 0) {
            saveTransaction(userId, lot, type, change, request.memo());
        }
        lotRepository.flush();
        return LotResponse.from(lot, LocalDate.now(ZoneId.of("Asia/Seoul")));
    }

    public List<TransactionResponse> getTransactions(Long userId, Long lotId) {
        if (lotId != null) {
            lotRepository.findByIdAndUserId(lotId, userId)
                    .orElseThrow(() -> new BusinessException(ErrorCode.INVENTORY_NOT_FOUND));
            return transactionRepository.findByUserIdAndLotIdOrderByCreatedAtDescIdDesc(userId, lotId)
                    .stream().map(TransactionResponse::from).toList();
        }
        return transactionRepository.findByUserIdOrderByCreatedAtDescIdDesc(userId)
                .stream().map(TransactionResponse::from).toList();
    }

    private void validateRequest(UpdateLotRequest request) {
        if (request.action() == null) {
            throw new BusinessException(ErrorCode.INVENTORY_INVALID_REQUEST);
        }
        if (request.action() == InventoryAction.ADJUST
                && request.quantity() == null && request.storageLocation() == null
                && request.expiryDate() == null && !Boolean.TRUE.equals(request.clearExpiryDate())
                && request.minStockQty() == null && request.memo() == null
                && request.stockedOn()==null && request.isOpened()==null && request.openedDate()==null
                && request.stockInSource()==null && request.acceptedExpiryProposalToken()==null) {
            throw new BusinessException(ErrorCode.INVENTORY_INVALID_REQUEST,
                    "수정할 항목을 하나 이상 입력해 주세요.");
        }
        if (request.action() == InventoryAction.DISPOSE) {
            if (request.quantity() == null || request.quantity().signum() <= 0) {
                throw new BusinessException(ErrorCode.INVENTORY_INVALID_QUANTITY,
                        "폐기 수량은 0보다 커야 합니다.");
            }
            if (request.stockedOn()!=null || request.isOpened()!=null || request.openedDate()!=null
                    || request.stockInSource()!=null || request.acceptedExpiryProposalToken()!=null
                    || request.storageLocation() != null || request.expiryDate() != null
                    || request.clearExpiryDate() != null || request.minStockQty() != null) {
                throw new BusinessException(ErrorCode.INVENTORY_INVALID_REQUEST,
                        "폐기와 재고 정보 수정은 별도로 요청해 주세요.");
            }
        } else if (Boolean.TRUE.equals(request.clearExpiryDate()) && request.expiryDate() != null) {
            throw new BusinessException(ErrorCode.INVENTORY_INVALID_REQUEST,
                    "소비기한 지정과 미등록 변경을 동시에 요청할 수 없습니다.");
        }
    }

    // 선택 조건을 반영하기 전에 개봉일·입고일의 조합을 검증함.
    private void applyConditions(InventoryLot lot, LocalDate stocked, Boolean opened, LocalDate openedOn,
                                 com.mealfit.domain.inventory.entity.StockInSource source) {
        LocalDate nextStocked=stocked==null?lot.getStockedOn():stocked;
        Boolean nextOpened=opened==null?lot.getIsOpened():opened;
        LocalDate nextDate=Boolean.FALSE.equals(nextOpened)?null:(openedOn==null?lot.getOpenedDate():openedOn);
        if (Boolean.FALSE.equals(nextOpened) && openedOn!=null) throw new BusinessException(ErrorCode.EXPIRY_INVALID);
        ExpiryPredictionService.validateConditions(nextStocked,nextOpened,nextDate,LocalDate.now(ZoneId.of("Asia/Seoul")));
        lot.updateExpiryConditions(stocked,opened,openedOn,source);
    }

    private void saveTransaction(Long userId, InventoryLot lot, InventoryTransactionType type,
                                 BigDecimal qtyChange, String memo) {
        transactionRepository.save(InventoryTransaction.builder()
                .userId(userId).lot(lot).type(type).qtyChange(qtyChange).memo(memo).build());
    }

    private InventoryResponse.IngredientGroup toGroup(IngredientKey key, List<InventoryLot> lots,
                                                     LocalDate today) {
        BigDecimal total = BigDecimal.ZERO;
        BigDecimal expired = BigDecimal.ZERO;
        for (InventoryLot lot : lots) {
            if (lot.getStatus() == LotStatus.ACTIVE) {
                BigDecimal amount = baseQuantity(lot).amount();
                total = total.add(amount);
                if (lot.expirationStatus(today) == ExpirationStatus.EXPIRED) {
                    expired = expired.add(amount);
                }
            }
        }
        return new InventoryResponse.IngredientGroup(key.ingredientName(), key.unit(), total,
                total.subtract(expired), expired, lots.stream().map(lot -> LotResponse.from(lot, today)).toList());
    }

    /** 묶음 수량을 기본 단위로 (kg → g, L → ml) */
    private static Quantity baseQuantity(InventoryLot lot) {
        return Quantity.of(lot.getQuantity(), lot.getUnit()).toBaseUnit();
    }

    private record IngredientKey(String ingredientName, String unit) {
    }
}
