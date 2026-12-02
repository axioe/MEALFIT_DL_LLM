package com.mealfit.domain.intake;

import static com.mealfit.support.TestJwt.user;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.mealfit.domain.inventory.entity.InventoryLot;
import com.mealfit.domain.inventory.entity.StorageLocation;
import com.mealfit.domain.inventory.repository.InventoryLotRepository;
import com.mealfit.domain.mealplan.entity.MealPlan;
import com.mealfit.domain.mealplan.entity.MealType;
import com.mealfit.domain.mealplan.repository.MealPlanRepository;
import com.mealfit.domain.recipe.entity.Recipe;
import com.mealfit.domain.recipe.entity.RecipeSource;
import com.mealfit.domain.recipe.repository.RecipeRepository;
import com.mealfit.domain.shopping.entity.ShoppingItem;
import com.mealfit.domain.shopping.repository.ShoppingItemRepository;
import com.mealfit.domain.workout.entity.WorkoutRoutine;
import com.mealfit.domain.workout.entity.WorkoutSession;
import com.mealfit.domain.workout.repository.WorkoutRoutineRepository;
import com.mealfit.domain.workout.repository.WorkoutSessionRepository;
import com.mealfit.support.TestUserFixture;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.Map;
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

/**
 * [대시보드] GET /api/v1/dashboard 실데이터 집계 및 QA-22·QA-32 통합 테스트.
 * - 식단·섭취·임박 재료(EXPIRED/TODAY/IMMINENT 정렬)·부족분(PURCHASED 제외)
 * - 오늘의 운동 3상태(SESSION / REST_DAY / NO_ROUTINE) 및 완료 기록 반영
 * - 타 회원 데이터 격리 및 비인증 401 차단
 */
@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("test")
@Transactional
class DashboardApiTest {

    private static final long USER = 86001L;
    private static final long OTHER = 86002L;
    private static final String PATH = "/api/v1/dashboard";
    private static final LocalDate TODAY = LocalDate.now(ZoneId.of("Asia/Seoul"));

    @Autowired MockMvc mvc;
    @Autowired ObjectMapper mapper;
    @Autowired JdbcTemplate jdbc;
    @Autowired RecipeRepository recipeRepository;
    @Autowired MealPlanRepository mealPlanRepository;
    @Autowired InventoryLotRepository inventoryLotRepository;
    @Autowired ShoppingItemRepository shoppingItemRepository;
    @Autowired WorkoutRoutineRepository workoutRoutineRepository;
    @Autowired WorkoutSessionRepository workoutSessionRepository;

    private Recipe recipe;

    @BeforeEach
    void setUp() {
        TestUserFixture.create(jdbc, USER);
        TestUserFixture.create(jdbc, OTHER);
        recipe = recipeRepository.save(Recipe.builder()
            .name("대시보드 테스트 두부구이")
            .servingSize(1)
            .cookTimeMin(15)
            .calories(BigDecimal.valueOf(350))
            .proteinG(BigDecimal.valueOf(24))
            .carbsG(BigDecimal.valueOf(18))
            .fatG(BigDecimal.valueOf(14))
            .nutritionEstimated(true)
            .source(RecipeSource.LOCAL_FALLBACK)
            .build());
    }

    @Test
    void 식단_섭취_임박재료_부족분과_루틴없음_상태를_한번에_집계한다() throws Exception {
        MealPlan lunch = MealPlan.builder()
            .userId(USER)
            .planDate(TODAY)
            .mealType(MealType.LUNCH)
            .recipe(recipe)
            .servings(1)
            .recommendationReason("테스트")
            .build();
        lunch.confirm();
        lunch = mealPlanRepository.save(lunch);

        // 섭취 기록: EATEN
        mvc.perform(post("/api/v1/intake-logs").with(user(USER))
                .contentType(MediaType.APPLICATION_JSON)
                .content(mapper.writeValueAsString(Map.of("mealPlanId", lunch.getId(), "intakeStatus", "EATEN"))))
            .andExpect(status().isOk());

        // 임박 재료 정렬 확인: EXPIRED -> TODAY -> IMMINENT (NORMAL, DISPOSED 제외)
        inventoryLotRepository.save(InventoryLot.builder()
            .userId(USER).ingredientName("우유").quantity(BigDecimal.ONE).unit("팩")
            .expiryDate(TODAY.plusDays(2)).storageLocation(StorageLocation.FRIDGE).build());
        inventoryLotRepository.save(InventoryLot.builder()
            .userId(USER).ingredientName("두부").quantity(BigDecimal.ONE).unit("모")
            .expiryDate(TODAY.minusDays(1)).storageLocation(StorageLocation.FRIDGE).build());
        inventoryLotRepository.save(InventoryLot.builder()
            .userId(USER).ingredientName("시금치").quantity(BigDecimal.ONE).unit("단")
            .expiryDate(TODAY).storageLocation(StorageLocation.FRIDGE).build());
        inventoryLotRepository.save(InventoryLot.builder()
            .userId(USER).ingredientName("쌀").quantity(BigDecimal.ONE).unit("kg")
            .expiryDate(TODAY.plusDays(30)).storageLocation(StorageLocation.PANTRY).build());
        InventoryLot disposed = InventoryLot.builder()
            .userId(USER).ingredientName("폐기양파").quantity(BigDecimal.ONE).unit("개")
            .expiryDate(TODAY.minusDays(2)).storageLocation(StorageLocation.FRIDGE).build();
        disposed.dispose(BigDecimal.ONE);
        inventoryLotRepository.save(disposed);

        // 장보기 부족분: NEEDED만 포함, PURCHASED 제외
        shoppingItemRepository.save(ShoppingItem.create(USER, "닭가슴살", BigDecimal.valueOf(300), "g"));
        ShoppingItem purchased = ShoppingItem.create(USER, "계란", BigDecimal.valueOf(10), "개");
        purchased.recordPurchase(BigDecimal.valueOf(10));
        shoppingItemRepository.save(purchased);

        mvc.perform(get(PATH).with(user(USER)).param("date", TODAY.toString()))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.date").value(TODAY.toString()))
            .andExpect(jsonPath("$.meals.length()").value(1))
            .andExpect(jsonPath("$.meals[0].id").value(lunch.getId()))
            .andExpect(jsonPath("$.meals[0].intakeStatus").value("EATEN"))
            .andExpect(jsonPath("$.expiringLots.length()").value(3))
            .andExpect(jsonPath("$.expiringLots[0].ingredientName").value("두부"))
            .andExpect(jsonPath("$.expiringLots[1].ingredientName").value("시금치"))
            .andExpect(jsonPath("$.expiringLots[2].ingredientName").value("우유"))
            .andExpect(jsonPath("$.shortages.length()").value(1))
            .andExpect(jsonPath("$.shortages[0].ingredientName").value("닭가슴살"))
            .andExpect(jsonPath("$.workout.state").value("NO_ROUTINE"))
            .andExpect(jsonPath("$.workout.sessionId").doesNotExist());
    }

    @Test
    void QA32_운동루틴의_세션일_휴식일_완료기록_반영을_정확히_구분한다() throws Exception {
        // 요일과 무관하게 오늘(TODAY)=세션일, 내일(TODAY+1)=휴식일로 확정 구성
        WorkoutRoutine routine = workoutRoutineRepository.save(WorkoutRoutine.builder()
            .userId(USER)
            .goal("health")
            .level("beginner")
            .daysPerWeek(3)
            .sessionMinutes(30)
            .equipmentSnapshot("BODYWEIGHT")
            .injuriesSnapshot("")
            .unknownInjury(false)
            .intensityCap(3)
            .source("RULE")
            .ruleVersion("wr-1.0")
            .startDate(TODAY)
            .plannedUntil(TODAY.plusDays(6))
            .build());

        WorkoutSession todaySession = workoutSessionRepository.save(WorkoutSession.builder()
            .routineId(routine.getId())
            .userId(USER)
            .sessionDate(TODAY)
            .focusArea("하체")
            .title("하체 30분")
            .plannedMinutes(30)
            .items("[{\"phase\":\"MAIN\",\"code\":\"squat\",\"name\":\"맨몸 스쿼트\",\"sets\":3,\"reps\":12,\"restSeconds\":45}]")
            .source("RULE")
            .build());

        long todaySessionId = todaySession.getId();
        LocalDate restDate = TODAY.plusDays(1);

        // 1) 세션일 조회 (기록 전)
        mvc.perform(get(PATH).with(user(USER)).param("date", TODAY.toString()))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.workout.state").value("SESSION"))
            .andExpect(jsonPath("$.workout.sessionId").value(todaySessionId))
            .andExpect(jsonPath("$.workout.focusArea").value("하체"))
            .andExpect(jsonPath("$.workout.plannedMinutes").value(30))
            .andExpect(jsonPath("$.workout.totalExerciseCount").value(1))
            .andExpect(jsonPath("$.workout.mainExerciseNames[0]").value("맨몸 스쿼트"))
            .andExpect(jsonPath("$.workout.logStatus").doesNotExist())
            .andExpect(jsonPath("$.workout.weeklyCompletedCount").value(0));

        // 2) 휴식일 조회 -> REST_DAY
        mvc.perform(get(PATH).with(user(USER)).param("date", restDate.toString()))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.workout.state").value("REST_DAY"))
            .andExpect(jsonPath("$.workout.sessionId").doesNotExist());

        // 3) 오늘 세션 완료 기록 후 재조회 -> logStatus=COMPLETED & weeklyCompletedCount=1
        mvc.perform(post("/api/v1/workout-logs").with(user(USER))
                .contentType(MediaType.APPLICATION_JSON)
                .content(mapper.writeValueAsString(Map.of(
                    "sessionId", todaySessionId,
                    "status", "COMPLETED",
                    "actualMinutes", 25
                ))))
            .andExpect(status().isOk());

        mvc.perform(get(PATH).with(user(USER)).param("date", TODAY.toString()))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.workout.state").value("SESSION"))
            .andExpect(jsonPath("$.workout.logStatus").value("COMPLETED"))
            .andExpect(jsonPath("$.workout.actualMinutes").value(25))
            .andExpect(jsonPath("$.workout.weeklyCompletedCount").value(1))
            .andExpect(jsonPath("$.workout.weeklyTotalActualMinutes").value(25));
    }

    @Test
    void 타회원_데이터는_노출되지_않고_비인증_요청은_401을_반환한다() throws Exception {
        MealPlan otherPlan = MealPlan.builder()
            .userId(OTHER).planDate(TODAY).mealType(MealType.DINNER)
            .recipe(recipe).servings(1).recommendationReason("타인").build();
        otherPlan.confirm();
        mealPlanRepository.save(otherPlan);
        inventoryLotRepository.save(InventoryLot.builder()
            .userId(OTHER).ingredientName("타인우유").quantity(BigDecimal.ONE).unit("팩")
            .expiryDate(TODAY).storageLocation(StorageLocation.FRIDGE).build());
        shoppingItemRepository.save(ShoppingItem.create(OTHER, "타인닭가슴살", BigDecimal.ONE, "팩"));

        mvc.perform(get(PATH).with(user(USER)).param("date", TODAY.toString()))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.meals.length()").value(0))
            .andExpect(jsonPath("$.expiringLots.length()").value(0))
            .andExpect(jsonPath("$.shortages.length()").value(0))
            .andExpect(jsonPath("$.workout.state").value("NO_ROUTINE"));

        mvc.perform(get(PATH))
            .andExpect(status().isUnauthorized());
    }
}
