package com.mealfit.domain.inventory.repository;
import com.mealfit.domain.inventory.entity.InventoryExpiryEvent;
import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;
public interface InventoryExpiryEventRepository extends JpaRepository<InventoryExpiryEvent, Long> {
    boolean existsByUserIdAndProposalId(Long userId, String proposalId);
    boolean existsByUserIdAndLotIdAndProposalId(Long userId, Long lotId, String proposalId);
    List<InventoryExpiryEvent> findByUserIdAndLotIdOrderByIdDesc(Long userId, Long lotId);
}
