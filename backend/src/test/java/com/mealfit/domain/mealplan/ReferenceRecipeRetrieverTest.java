package com.mealfit.domain.mealplan;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

import com.mealfit.domain.mealplan.dto.ReferenceRecipe;
import com.mealfit.domain.mealplan.entity.MealType;
import com.mealfit.domain.mealplan.service.ReferenceRecipeRetriever;
import com.mealfit.domain.recipe.embedding.RecipeVectorSearcher;
import com.mealfit.domain.recipe.entity.Recipe;
import com.mealfit.domain.recipe.entity.RecipeSource;
import com.mealfit.domain.recipe.repository.RecipeRepository;
import java.math.BigDecimal;
import java.util.List;
import java.util.Set;
import java.util.concurrent.atomic.AtomicLong;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.test.util.ReflectionTestUtils;

/** RAG 1단계: 검수 레시피 중 참고 자료로 줄 레시피를 고르는 규칙 */
class ReferenceRecipeRetrieverTest {

    private final AtomicLong ids = new AtomicLong();
    private RecipeRepository repository;
    private ReferenceRecipeRetriever retriever;

    @BeforeEach
    void setUp() {
        repository = mock(RecipeRepository.class);
        retriever = new ReferenceRecipeRetriever(repository);
    }

    private Recipe recipe(String name, int minutes, List<String> steps, String... ingredients) {
        Recipe recipe = Recipe.builder().name(name).servingSize(1).cookTimeMin(minutes)
                .source(RecipeSource.LOCAL_FALLBACK).steps(steps).build();
        for (String ingredient : ingredients) {
            recipe.addIngredient(ingredient, new BigDecimal("100.000"), "g");
        }
        ReflectionTestUtils.setField(recipe, "id", ids.incrementAndGet());
        return recipe;
    }

    @Test
    void excludesRestrictedAndUnrelatedRecipesAndRanksImminentFirst() {
        Recipe shrimp = recipe("새우 두부 볶음", 15, List.of("볶는다."), "새우", "두부");
        Recipe unrelated = recipe("소고기 무국", 20, List.of("끓인다."), "소고기", "무");
        Recipe stocked = recipe("두부 조림", 15, List.of("굽는다.", "졸인다."), "두부", "간장");
        Recipe imminent = recipe("양배추 달걀 볶음", 10, List.of("볶는다."), "양배추", "달걀");
        when(repository.findFallbackCandidates(any(MealType.class))).thenReturn(List.of(shrimp, unrelated, stocked, imminent));

        List<ReferenceRecipe> result = retriever.retrieve(List.of(MealType.LUNCH), Set.of("새우"),
                List.of("두부", "양배추", "달걀"), List.of("양배추"), List.of(), null, false);

        assertThat(result).extracting(ReferenceRecipe::name).containsExactly("양배추 달걀 볶음", "두부 조림");
        assertThat(result.getFirst().ingredients()).containsExactly("양배추 100g", "달걀 100g");
    }

    @Test
    void respectsCookTimeRequiredIngredientAndLimit() {
        Recipe slow = recipe("두부 전골", 40, List.of("끓인다."), "두부");
        List<Recipe> quick = List.of(
                recipe("두부 부침", 10, List.of("부친다."), "두부"),
                recipe("두부 샐러드", 5, List.of("섞는다."), "두부", "양상추"),
                recipe("두부 덮밥", 15, List.of("올린다."), "두부", "밥"),
                recipe("달걀말이", 10, List.of("만다."), "달걀"),
                recipe("두부 스크램블", 10, List.of("볶는다."), "두부", "달걀"));
        when(repository.findFallbackCandidates(any(MealType.class)))
                .thenReturn(java.util.stream.Stream.concat(java.util.stream.Stream.of(slow), quick.stream()).toList());

        List<ReferenceRecipe> result = retriever.retrieve(List.of(MealType.LUNCH), Set.of("땅콩"),
                List.of("두부", "달걀"), List.of(), List.of("두부"), 15, false);

        assertThat(result).hasSize(3);
        assertThat(result).extracting(ReferenceRecipe::name).doesNotContain("두부 전골", "달걀말이");
        assertThat(result.getFirst().name()).isEqualTo("두부 스크램블");
    }

    @Test
    void picksOnePerMealTypeAndTrimsSteps() {
        String longStep = "가".repeat(200);
        Recipe breakfast = recipe("두부 토스트", 10, List.of(longStep, "2", "3", "4", "5"), "두부");
        Recipe lunch = recipe("두부 덮밥", 15, List.of("올린다."), "두부");
        when(repository.findFallbackCandidates(MealType.BREAKFAST)).thenReturn(List.of(breakfast));
        when(repository.findFallbackCandidates(MealType.LUNCH)).thenReturn(List.of(lunch));

        List<ReferenceRecipe> result = retriever.retrieve(List.of(MealType.BREAKFAST, MealType.LUNCH), Set.of("땅콩"),
                List.of("두부"), List.of(), List.of(), null, true);

        assertThat(result).extracting(ReferenceRecipe::name).containsExactly("두부 토스트", "두부 덮밥");
        assertThat(result.getFirst().steps()).hasSize(4);
        assertThat(result.getFirst().steps().getFirst()).hasSize(120);
    }

    @Test
    void prefersRecipesWithoutMissingMainIngredients() {
        // 현미밥(임박)만 겹치고 참치를 사야 하는 레시피보다, 보유 재료만으로 되는 레시피를 먼저 고른다
        Recipe tuna = recipe("들깨 참치 덮밥", 15, List.of("올린다."), "현미밥", "참치", "들기름");
        Recipe tofu = recipe("두부 양배추 볶음", 15, List.of("볶는다."), "두부", "양배추", "간장");
        Recipe tuna2 = recipe("참치 당근 덮밥", 15, List.of("올린다."), "현미밥", "참치", "당근");
        when(repository.findFallbackCandidates(any(MealType.class))).thenReturn(List.of(tuna, tofu, tuna2));

        List<ReferenceRecipe> result = retriever.retrieve(List.of(MealType.LUNCH), Set.of("땅콩"),
                List.of("현미밥", "두부", "양배추"), List.of("현미밥"), List.of(), null, false);

        // 참치 1개만 없는 레시피는 뒤에, 참치·당근 2개가 없는 레시피는 아예 빠진다
        assertThat(result).extracting(ReferenceRecipe::name).containsExactly("두부 양배추 볶음", "들깨 참치 덮밥");
    }

    @Test
    void usersWithoutRestrictionsGetNoReferences() {
        when(repository.findFallbackCandidates(any(MealType.class)))
                .thenReturn(List.of(recipe("두부 조림", 15, List.of("졸인다."), "두부")));
        assertThat(retriever.retrieve(List.of(MealType.LUNCH), Set.of(), List.of("두부"), List.of(), List.of(), null, true))
                .isEmpty();
        assertThat(retriever.retrieve(List.of(MealType.LUNCH), null, List.of("두부"), List.of(), List.of(), null, true))
                .isEmpty();
    }

    @Test
    void emptyStockMeansNoReferences() {
        assertThat(retriever.retrieve(List.of(MealType.DINNER), Set.of("땅콩"), List.of(), List.of(), List.of(), null, true))
                .isEmpty();
    }

    @SuppressWarnings("unchecked")
    private ReferenceRecipeRetriever withSearcher(RecipeVectorSearcher searcher) {
        ObjectProvider<RecipeVectorSearcher> provider = mock(ObjectProvider.class);
        when(provider.getIfAvailable()).thenReturn(searcher);
        return new ReferenceRecipeRetriever(repository, provider);
    }

    @Test
    void vectorSearchNarrowsTheCandidatesAndBreaksTies() {
        Recipe a = recipe("두부 부침", 10, List.of("부친다."), "두부");
        Recipe b = recipe("두부 조림", 10, List.of("졸인다."), "두부");
        Recipe c = recipe("두부 구이", 10, List.of("굽는다."), "두부");
        when(repository.findFallbackCandidates(any(MealType.class))).thenReturn(List.of(a, b, c));
        RecipeVectorSearcher searcher = mock(RecipeVectorSearcher.class);
        when(searcher.similarRecipeIds("재료: 두부")).thenReturn(List.of(c.getId(), a.getId())); // b는 후보 밖

        List<ReferenceRecipe> result = withSearcher(searcher).retrieve(List.of(MealType.LUNCH), Set.of("땅콩"),
                List.of("두부"), List.of(), List.of(), null, false);

        assertThat(result).extracting(ReferenceRecipe::name).containsExactly("두부 구이", "두부 부침");
    }

    @Test
    void vectorSearchNeverBringsBackRestrictedOrMissingIngredientRecipes() {
        Recipe shrimp = recipe("새우 두부 볶음", 10, List.of("볶는다."), "새우", "두부");
        Recipe needsBuy = recipe("참치 연어 덮밥", 10, List.of("올린다."), "참치", "연어");
        Recipe safe = recipe("두부 조림", 10, List.of("졸인다."), "두부");
        when(repository.findFallbackCandidates(any(MealType.class))).thenReturn(List.of(shrimp, needsBuy, safe));
        RecipeVectorSearcher searcher = mock(RecipeVectorSearcher.class);
        when(searcher.similarRecipeIds(any())).thenReturn(List.of(shrimp.getId(), needsBuy.getId(), safe.getId()));

        List<ReferenceRecipe> result = withSearcher(searcher).retrieve(List.of(MealType.LUNCH), Set.of("새우"),
                List.of("두부"), List.of(), List.of(), null, false);

        assertThat(result).extracting(ReferenceRecipe::name).containsExactly("두부 조림");
    }

    @Test
    void fallsBackToStageOneWhenVectorSearchIsUnavailableOrDisjoint() {
        Recipe a = recipe("두부 부침", 10, List.of("부친다."), "두부");
        Recipe b = recipe("두부 조림", 10, List.of("졸인다."), "두부");
        when(repository.findFallbackCandidates(any(MealType.class))).thenReturn(List.of(a, b));
        RecipeVectorSearcher searcher = mock(RecipeVectorSearcher.class);
        when(searcher.similarRecipeIds(any())).thenReturn(List.of()).thenReturn(List.of(9999L));

        for (int i = 0; i < 2; i++) { // 1) 검색 실패(빈 목록) 2) 규칙 후보와 겹치지 않음
            assertThat(withSearcher(searcher).retrieve(List.of(MealType.LUNCH), Set.of("땅콩"), List.of("두부"),
                    List.of(), List.of(), null, false)).extracting(ReferenceRecipe::name).containsExactly("두부 부침", "두부 조림");
        }
    }

    @Test
    void queryPutsRequestedThenImminentThenStockIngredients() {
        assertThat(ReferenceRecipeRetriever.queryOf(Set.of("두부"), Set.of("양배추"), Set.of("두부", "양배추", "달걀")))
                .isEqualTo("재료: 두부, 양배추, 달걀");
        assertThat(ReferenceRecipeRetriever.queryOf(Set.of(), Set.of(), Set.of())).isEmpty();
    }
}
