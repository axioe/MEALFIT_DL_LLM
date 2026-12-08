package com.mealfit.integration;

import static org.assertj.core.api.Assertions.*;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.mockingDetails;
import com.mealfit.domain.mealplan.entity.MealPlan;
import com.mealfit.domain.mealplan.entity.MealType;
import com.mealfit.domain.mealplan.repository.MealPlanRepository;
import com.mealfit.domain.recipe.entity.Recipe;
import com.mealfit.domain.recipe.entity.RecipeSource;
import com.mealfit.domain.recipe.repository.RecipeRepository;
import com.mealfit.domain.shopping.repository.ShoppingItemRepository;
import com.mealfit.domain.shopping.service.ShoppingItemService;
import com.mealfit.support.TestUserFixture;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import javax.sql.DataSource;
import org.junit.jupiter.api.*;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.bean.override.mockito.MockitoSpyBean;

@SpringBootTest @ActiveProfiles("test")
class ShoppingRecalculationConcurrencyTest {
    private static final long USER = 91025L;
    @Autowired ShoppingItemService service;
    @Autowired JdbcTemplate jdbc;
    @Autowired DataSource dataSource;
    @Autowired RecipeRepository recipes;
    @Autowired MealPlanRepository plans;
    @MockitoSpyBean ShoppingItemRepository items;
    private TestUserFixture user;
    private Long recipeId;

    @BeforeEach void setup() throws Exception {
        try (var connection = dataSource.getConnection()) {
            assertThat(connection.getMetaData().getURL()).startsWith("jdbc:h2:");
        }
        user = TestUserFixture.create(jdbc, USER);
        // 확정 식단에 달걀 4개가 필요하고 재고는 없음 → 장보기 한 줄
        Recipe recipe = Recipe.builder().name("동시 계산 달걀찜").servingSize(1).cookTimeMin(10)
                .nutritionEstimated(true).source(RecipeSource.SEED).steps(List.of("조리한다.")).build();
        recipe.addIngredient("동시달걀", new BigDecimal("4"), "개");
        recipeId = recipes.save(recipe).getId();
        MealPlan plan = MealPlan.builder().userId(USER).planDate(LocalDate.now().plusDays(2))
                .mealType(MealType.BREAKFAST).recipe(recipe).servings(1).build();
        plan.confirm();
        plans.save(plan);
    }
    @AfterEach void cleanup() {
        if (user == null) return;
        jdbc.update("delete from shopping_items where user_id = ?", USER);
        jdbc.update("delete from meal_plans where user_id = ?", USER);
        jdbc.update("delete from recipe_ingredients where recipe_id = ?", recipeId);
        jdbc.update("delete from recipe_steps where recipe_id = ?", recipeId);
        jdbc.update("delete from recipes where id = ?", recipeId);
        user.close();
    }

    @Test void concurrentReadsDoNotDuplicateShoppingRows() throws Exception {
        var bothRead = new CountDownLatch(2);
        doAnswer(call -> {
            Object result = mockingDetails(items).getMockCreationSettings().getDefaultAnswer().answer(call);
            bothRead.countDown();
            bothRead.await(500, TimeUnit.MILLISECONDS);
            return result;
        }).when(items).findByUserIdOrderByIdAsc(USER);
        var start = new CountDownLatch(1);
        try (var executor = Executors.newFixedThreadPool(2)) {
            java.util.concurrent.Callable<Object> request = () -> {
                start.await();
                return service.getItems(USER);
            };
            var first = executor.submit(request); var second = executor.submit(request); start.countDown();
            first.get(15, TimeUnit.SECONDS); second.get(15, TimeUnit.SECONDS);
        }
        assertThat(jdbc.queryForObject("select count(*) from shopping_items where user_id = ?", Integer.class, USER)).isEqualTo(1);
    }
}
