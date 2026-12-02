package com.mealfit.domain.user.service;

import com.mealfit.domain.user.dto.WeightRecord;
import com.mealfit.domain.user.repository.UserRepository;
import com.mealfit.domain.user.repository.WeightRecordRepository;
import com.mealfit.global.exception.BusinessException;
import com.mealfit.global.exception.ErrorCode;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.List;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@RequiredArgsConstructor
public class WeightRecordService {
    private final UserRepository users;
    private final WeightRecordRepository records;

    @Transactional(readOnly = true)
    public List<WeightRecord> list(Long userId) {
        return records.findByUserId(userId);
    }

    @Transactional
    public WeightRecord save(Long userId, LocalDate date, WeightRecord.Input input) {
        if (date.isAfter(LocalDate.now(ZoneId.of("Asia/Seoul")))) {
            throw new BusinessException(ErrorCode.INVALID_INPUT, "미래 날짜에는 체중을 기록할 수 없습니다.");
        }
        lockUser(userId);
        WeightRecord entry = new WeightRecord(date, input.weight(), input.memo() == null ? "" : input.memo().strip());
        records.save(userId, entry);
        return entry;
    }

    @Transactional
    public void delete(Long userId, LocalDate date) {
        lockUser(userId);
        records.delete(userId, date);
    }

    private void lockUser(Long userId) {
        users.findByIdForUpdate(userId).filter(user -> user.getDeletedAt() == null)
                .orElseThrow(() -> new BusinessException(ErrorCode.UNAUTHORIZED));
    }
}
