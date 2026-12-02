package com.mealfit.domain.user.repository;

import com.mealfit.domain.user.dto.WeightRecord;
import java.time.LocalDate;
import java.util.List;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

@Repository
@RequiredArgsConstructor
public class WeightRecordRepository {
    private final JdbcTemplate jdbc;

    public List<WeightRecord> findByUserId(Long userId) {
        return jdbc.query("select measured_on, weight_kg, memo from weight_records where user_id = ? order by measured_on",
                (rs, row) -> new WeightRecord(rs.getObject(1, LocalDate.class), rs.getBigDecimal(2), rs.getString(3)), userId);
    }

    public void save(Long userId, WeightRecord entry) {
        int updated = jdbc.update("update weight_records set weight_kg = ?, memo = ? where user_id = ? and measured_on = ?",
                entry.weight(), entry.memo(), userId, entry.date());
        if (updated == 0) {
            jdbc.update("insert into weight_records (user_id, measured_on, weight_kg, memo) values (?, ?, ?, ?)",
                    userId, entry.date(), entry.weight(), entry.memo());
        }
    }

    public void delete(Long userId, LocalDate date) {
        jdbc.update("delete from weight_records where user_id = ? and measured_on = ?", userId, date);
    }
}
