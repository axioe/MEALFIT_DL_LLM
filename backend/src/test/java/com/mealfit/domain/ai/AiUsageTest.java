package com.mealfit.domain.ai;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

import com.mealfit.domain.ai.service.AiUsageService;
import com.mealfit.domain.mealplan.client.MealPlanAiClient;
import com.mealfit.global.exception.BusinessException;
import com.mealfit.global.exception.ErrorCode;
import com.mealfit.support.TestJwt;
import com.mealfit.support.TestUserFixture;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.transaction.annotation.Transactional;

@SpringBootTest(properties = "mealfit.ai.daily-generation-limit=1")
@ActiveProfiles("test")
@AutoConfigureMockMvc
class AiUsageTest {
    @Autowired AiUsageService usage;
    @Autowired JdbcTemplate jdbc;
    @Autowired MockMvc mvc;
    @MockitoBean MealPlanAiClient client;

    @Test
    void concurrentRequestsShareOneSlotAcrossOperations() throws Exception {
        long id = 90101L;
        try (var fixture = TestUserFixture.create(jdbc, id); var pool = Executors.newFixedThreadPool(2)) {
            var start = new CountDownLatch(1);
            var tasks = List.of("MEAL_PLAN", "QUICK_RECIPE").stream().map(operation -> pool.submit(() -> {
                start.await();
                try {
                    usage.finish(usage.reserve(id, operation), false);
                    return "RECORDED";
                } catch (BusinessException failure) {
                    assertThat(failure.getErrorCode()).isEqualTo(ErrorCode.AI_DAILY_LIMIT);
                    return "LIMIT";
                }
            })).toList();
            start.countDown();
            assertThat(List.of(tasks.get(0).get(10, TimeUnit.SECONDS), tasks.get(1).get(10, TimeUnit.SECONDS)))
                    .containsExactlyInAnyOrder("RECORDED", "LIMIT");
            assertThat(jdbc.queryForList("select outcome from ai_inference_logs where user_id = ?", String.class, id))
                    .containsExactly("FAILED");
        }
    }

    @Test
    @Transactional
    void quickRecipeAtLimitReturns429AndLeavesInventoryUntouched() throws Exception {
        long id = 90105L;
        TestUserFixture.create(jdbc, id);
        mvc.perform(post("/api/v1/inventory/lots").with(TestJwt.user(id))
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"ingredientName\":\"두부\",\"quantity\":2,\"unit\":\"모\",\"storageLocation\":\"FRIDGE\",\"minStockQty\":0}"))
                .andExpect(status().is2xxSuccessful());
        Long lotId = jdbc.queryForObject("select id from inventory_lots where user_id = ?", Long.class, id);
        usage.finish(usage.reserve(id, "MEAL_PLAN"), false);
        mvc.perform(post("/api/v1/quick-recipes/recommend").with(TestJwt.user(id))
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"selectedLotIds\":[" + lotId + "],\"maxCookingMinutes\":15,\"recommendationCount\":1}"))
                .andExpect(status().isTooManyRequests()).andExpect(jsonPath("$.code").value("AI_QUOTA_001"));
        assertThat(jdbc.queryForObject("select quantity from inventory_lots where id = ?", java.math.BigDecimal.class, lotId))
                .isEqualByComparingTo("2");
        assertThat(jdbc.queryForObject("select count(*) from ai_inference_logs where user_id = ?", Integer.class, id))
                .isEqualTo(1);
    }

    @Test
    @Transactional
    void priorDaysDoNotCountAndLimitFallsBackWithoutCallingTheModel() throws Exception {
        long id = 90102L;
        TestUserFixture.create(jdbc, id);
        LocalDate today = LocalDate.now(ZoneId.of("Asia/Seoul"));
        jdbc.update("insert into ai_inference_logs(id,user_id,usage_date,operation,outcome,started_at) " +
                "values(?,?,?,'MEAL_PLAN','FAILED',current_timestamp)", UUID.randomUUID(), id, today.minusDays(1));
        usage.finish(usage.reserve(id, "QUICK_RECIPE"), true);
        mvc.perform(post("/api/v1/meal-plans/recommend").with(TestJwt.user(id))
                        .contentType(MediaType.APPLICATION_JSON).content("{\"planDate\":\"" + today + "\"}"))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.mealPlans.length()").value(3))
                .andExpect(jsonPath("$.mealPlans[0].recipe.source").value("LOCAL_FALLBACK"))
                .andExpect(jsonPath("$.mealPlans[0].recommendationReason").value(org.hamcrest.Matchers.containsString("AI 생성 한도")));
        verify(client, never()).recommend(any());
    }
}
