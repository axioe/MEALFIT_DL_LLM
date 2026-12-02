package com.mealfit.domain.intake.repository;

import com.mealfit.domain.intake.dto.CalendarResponse.Meal;
import java.time.LocalDate;
import java.util.List;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

@Repository
@RequiredArgsConstructor
public class CalendarRepository {
    private final JdbcTemplate jdbc;

    public List<Meal> meals(Long userId, LocalDate from, LocalDate to) {
        return jdbc.query("""
                select p.id, p.plan_date, p.meal_type, p.status, i.intake_status, r.id, r.name
                from meal_plans p join recipes r on r.id = p.recipe_id
                left join intake_logs i on i.meal_plan_id = p.id and i.user_id = p.user_id
                where p.user_id = ? and p.plan_date between ? and ? and p.status <> 'CANCELED'
                order by p.plan_date, case p.meal_type when 'BREAKFAST' then 1 when 'LUNCH' then 2 else 3 end, p.id
                """, (rs, n) -> new Meal(rs.getLong(1), rs.getObject(2, LocalDate.class), rs.getString(3),
                rs.getString(4), rs.getString(5), rs.getLong(6), rs.getString(7)), userId, from, to);
    }
}
