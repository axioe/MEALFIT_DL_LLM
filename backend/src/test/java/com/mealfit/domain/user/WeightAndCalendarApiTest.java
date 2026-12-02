package com.mealfit.domain.user;

import static com.mealfit.support.TestJwt.user;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

import com.mealfit.support.TestUserFixture;
import java.time.LocalDate;
import java.time.ZoneId;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.transaction.annotation.Transactional;

@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("test")
@Transactional
class WeightAndCalendarApiTest {
    private static final long OWNER = 90103L, OTHER = 90104L;
    private final LocalDate today = LocalDate.now(ZoneId.of("Asia/Seoul"));
    @Autowired JdbcTemplate jdbc;
    @Autowired MockMvc mvc;

    @BeforeEach
    void users() {
        TestUserFixture.create(jdbc, OWNER);
        TestUserFixture.create(jdbc, OTHER);
    }

    @Test
    void weightIsUniquePerUserAndDate() throws Exception {
        String path = "/api/v1/me/weights/" + today;
        for (String value : new String[]{"69.3", "70.1"}) {
            mvc.perform(put(path).with(user(OWNER)).contentType(MediaType.APPLICATION_JSON)
                    .content("{\"weight\":" + value + ",\"memo\":\" 아침 \"}")).andExpect(status().isOk());
        }
        mvc.perform(delete(path).with(user(OTHER))).andExpect(status().isNoContent());
        mvc.perform(get("/api/v1/me/weights").with(user(OTHER))).andExpect(jsonPath("$.length()").value(0));
        mvc.perform(get("/api/v1/me/weights").with(user(OWNER))).andExpect(jsonPath("$.length()").value(1))
                .andExpect(jsonPath("$[0].weight").value(70.1)).andExpect(jsonPath("$[0].memo").value("아침"));
        mvc.perform(put("/api/v1/me/weights/" + today.plusDays(1)).with(user(OWNER)).contentType(MediaType.APPLICATION_JSON)
                .content("{\"weight\":70}")).andExpect(status().isBadRequest());
        mvc.perform(put(path).with(user(OWNER)).contentType(MediaType.APPLICATION_JSON)
                .content("{\"weight\":251}")).andExpect(status().isBadRequest());
        mvc.perform(delete(path).with(user(OWNER))).andExpect(status().isNoContent());
        mvc.perform(get("/api/v1/me/weights").with(user(OWNER))).andExpect(jsonPath("$.length()").value(0));
    }

    @Test
    void calendarRestrictsDatesAndUsersAndOmitsCancelledMeals() throws Exception {
        long recipe = jdbc.queryForObject("select min(id) from recipes where user_id is null", Long.class);
        for (String state : new String[]{"DRAFT", "CANCELED"}) {
            jdbc.update("insert into meal_plans(user_id,plan_date,meal_type,recipe_id,status,created_at,updated_at) " +
                    "values(?,?,'LUNCH',?,?,current_timestamp,current_timestamp)", OWNER, today, recipe, state);
        }
        var url = "/api/v1/calendar?from=" + today + "&to=";
        mvc.perform(get(url + today).with(user(OWNER))).andExpect(status().isOk())
                .andExpect(jsonPath("$.meals.length()").value(1)).andExpect(jsonPath("$.meals[0].status").value("DRAFT"));
        mvc.perform(get(url + today).with(user(OTHER))).andExpect(jsonPath("$.meals").isEmpty());
        mvc.perform(get(url + today.plusDays(42)).with(user(OWNER))).andExpect(status().isBadRequest());
        mvc.perform(get(url + today.minusDays(1)).with(user(OWNER))).andExpect(status().isBadRequest());
    }
}
