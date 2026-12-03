package com.mealfit.domain.mealplan.service;

import com.mealfit.domain.mealplan.dto.ReferenceRecipe;
import com.mealfit.domain.mealplan.entity.MealType;
import com.mealfit.domain.mealplan.model.IngredientRestriction;
import com.mealfit.domain.recipe.embedding.RecipeVectorSearcher;
import com.mealfit.domain.recipe.entity.Recipe;
import com.mealfit.domain.recipe.entity.RecipeIngredient;
import com.mealfit.domain.recipe.repository.RecipeRepository;
import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

/**
 * RAG 1단계(LLM-02): 검수 레시피 중에서 LLM에 참고 자료로 줄 레시피를 고른다.
 *
 * <p>벡터 검색 없이 재료 겹침으로 고른다. 제한 재료(알레르기·제외)가 든 레시피는 항상 빼고,
 * 보유 재료를 하나 이상 쓰는 레시피만 후보로 둔다. 순서는 ① 보유하지 않은 주재료(양념 제외)가 적은 것
 * ② 점수(기한 임박 재료 2점 + 보유 재료 1점)가 높은 것 ③ 등록 순이다. 보유하지 않은 주재료가 많은 레시피를
 * 참고로 주면 LLM이 그 재료를 사야 하는 메뉴를 따라 만들기 때문이다(2026-12-02 GPU 비교 시험).
 * 그래서 보유하지 않은 주재료가 {@link #MAX_MISSING}개를 넘는 레시피는 아예 주지 않는다.
 * 같은 요리의 변형(dishGroup)은 하나만 넣는다.
 *
 * <p>RAG 2단계(ai.recipe-search.enabled): 보유·임박 재료를 질의로 pgvector에서 의미가 가까운 레시피를 먼저 가져와(상위 topK)
 * 후보를 그 안으로 좁히고, 같은 점수일 때 더 가까운 레시피를 앞에 둔다. 위 규칙(제한 재료 제외·보유하지 않은 주재료 한도)은 그대로 적용한다.
 * 벡터 검색을 못 쓰거나(꺼짐·GPU PC 꺼짐) 결과가 규칙과 겹치지 않으면 1단계 후보를 그대로 쓴다.
 *
 * <p>알레르기·제외 재료가 있는 사용자에게만 쓴다. GPU 비교 시험(2026-12-02, 조건별 10회)에서 알레르기 계정은
 * 최종 사용 가능 끼니가 7% → 100%로 올랐지만, 제한이 없는 계정은 이득 없이 추가 구매 재료만 늘었다. 고른 결과는 엔티티가 아닌 값으로 돌려준다
 * (호출하는 쪽이 트랜잭션 밖이어도 지연 로딩이 일어나지 않게).
 */
@Component
public class ReferenceRecipeRetriever {

    /** 프롬프트 길이를 지키기 위한 한도 */
    static final int MAX_REFERENCES = 3;
    static final int MAX_STEPS = 4;
    static final int MAX_STEP_LENGTH = 120;
    /** 보유하지 않은 주재료가 이보다 많은 레시피는 참고로 주지 않는다 */
    static final int MAX_MISSING = 1;

    /** 보유 여부를 따지지 않는 기본 양념 (참고 레시피 순위 계산에서만 쓴다) */
    static final Set<String> SEASONINGS = Set.of("소금", "후추", "설탕", "물", "식용유", "올리브유", "참기름", "들기름",
            "다진 마늘", "마늘", "생강", "간 생강", "식초", "현미식초", "레몬즙", "고춧가루", "깨", "참깨", "통깨",
            "간장", "된장", "고추장", "김가루", "바질", "파슬리");

    /** 질의에 쓰는 재료 이름 수 한도 (임박 재료와 요청 재료를 앞에 둔다) */
    static final int MAX_QUERY_INGREDIENTS = 15;

    private final RecipeRepository recipeRepository;
    private final ObjectProvider<RecipeVectorSearcher> searcherProvider;

    @Autowired
    public ReferenceRecipeRetriever(RecipeRepository recipeRepository, ObjectProvider<RecipeVectorSearcher> searcherProvider) {
        this.recipeRepository = recipeRepository;
        this.searcherProvider = searcherProvider;
    }

    /** 벡터 검색 없이(1단계 규칙만) 쓸 때 */
    public ReferenceRecipeRetriever(RecipeRepository recipeRepository) {
        this(recipeRepository, null);
    }

    /**
     * @param mealTypes   후보를 찾을 끼니 (하루 식단은 요청 끼니, 15분 요리는 모든 끼니)
     * @param restricted  알레르기·제외 재료 (IngredientRestriction 기준)
     * @param stocked     보유 재료명
     * @param imminent    기한 임박 재료명
     * @param mustUseAny  이 중 하나 이상을 쓰는 레시피만 (비어 있으면 조건 없음)
     * @param maxCookTime 이 시간을 넘는 레시피 제외 (null이면 조건 없음)
     * @param perMealType true면 끼니마다 한 개씩 먼저 고른다 (하루 식단)
     */
    @Transactional(readOnly = true)
    public List<ReferenceRecipe> retrieve(List<MealType> mealTypes, Set<String> restricted,
                                          Collection<String> stocked, Collection<String> imminent,
                                          Collection<String> mustUseAny, Integer maxCookTime, boolean perMealType) {
        Set<String> stock = normalized(stocked);
        Set<String> soon = normalized(imminent);
        Set<String> required = normalized(mustUseAny);
        if (restricted == null || restricted.isEmpty() || stock.isEmpty()) {
            return List.of();
        }
        Map<Long, Integer> vectorRank = vectorRank(required, soon, stock);
        Map<MealType, List<Recipe>> rankedByType = new LinkedHashMap<>();
        for (MealType type : mealTypes) {
            List<Recipe> ranked = recipeRepository.findFallbackCandidates(type).stream()
                    .filter(recipe -> maxCookTime == null || recipe.getCookTimeMin() <= maxCookTime)
                    .filter(recipe -> IngredientRestriction.violations(names(recipe), restricted).isEmpty())
                    .filter(recipe -> score(recipe, stock, soon) > 0)
                    .filter(recipe -> missing(recipe, stock) <= MAX_MISSING)
                    .filter(recipe -> required.isEmpty() || names(recipe).stream().anyMatch(required::contains))
                    .sorted(order(stock, soon, vectorRank))
                    .toList();
            rankedByType.put(type, narrowed(ranked, vectorRank));
        }
        List<Recipe> chosen = new ArrayList<>();
        Set<String> usedDishes = new HashSet<>();
        if (perMealType) {
            rankedByType.values().forEach(ranked -> pickNext(ranked, chosen, usedDishes));
        }
        List<Recipe> merged = rankedByType.values().stream().flatMap(List::stream).distinct()
                .sorted(order(stock, soon, vectorRank))
                .toList();
        while (chosen.size() < MAX_REFERENCES && pickNext(merged, chosen, usedDishes)) {
            // 남은 자리를 점수 순으로 채운다
        }
        return chosen.stream().limit(MAX_REFERENCES).map(ReferenceRecipeRetriever::toReference).toList();
    }

    private static boolean pickNext(List<Recipe> ranked, List<Recipe> chosen, Set<String> usedDishes) {
        for (Recipe recipe : ranked) {
            if (chosen.size() >= MAX_REFERENCES) {
                return false;
            }
            if (usedDishes.add(dishKey(recipe))) {
                chosen.add(recipe);
                return true;
            }
        }
        return false;
    }

    private static Comparator<Recipe> order(Set<String> stock, Set<String> soon, Map<Long, Integer> vectorRank) {
        return Comparator.comparingInt((Recipe recipe) -> missing(recipe, stock))
                .thenComparingInt(recipe -> -score(recipe, stock, soon))
                .thenComparingInt(recipe -> vectorRank.getOrDefault(recipe.getId(), Integer.MAX_VALUE))
                .thenComparing(Recipe::getId);
    }

    /** 벡터 검색 후보와 겹치는 레시피만 남긴다. 겹치는 것이 없으면(검색 실패 포함) 1단계 후보를 그대로 쓴다. */
    private static List<Recipe> narrowed(List<Recipe> ranked, Map<Long, Integer> vectorRank) {
        if (vectorRank.isEmpty()) {
            return ranked;
        }
        List<Recipe> inPool = ranked.stream().filter(recipe -> vectorRank.containsKey(recipe.getId())).toList();
        return inPool.isEmpty() ? ranked : inPool;
    }

    /** 레시피 ID → 질의와 가까운 순위(0부터). 검색을 못 쓰면 빈 맵 */
    private Map<Long, Integer> vectorRank(Set<String> required, Set<String> soon, Set<String> stock) {
        RecipeVectorSearcher searcher = searcherProvider == null ? null : searcherProvider.getIfAvailable();
        if (searcher == null) {
            return Map.of();
        }
        String query = queryOf(required, soon, stock);
        List<Long> ids = query.isEmpty() ? List.of() : searcher.similarRecipeIds(query);
        Map<Long, Integer> rank = new HashMap<>();
        for (int i = 0; i < ids.size(); i++) {
            rank.putIfAbsent(ids.get(i), i);
        }
        return rank;
    }

    /** 색인 문장("재료: a, b, c")과 같은 모양의 질의. 요청한 재료 → 임박 재료 → 나머지 보유 재료 순 */
    public static String queryOf(Set<String> required, Set<String> soon, Set<String> stock) {
        List<String> names = new ArrayList<>();
        for (Collection<String> group : List.of(required, soon, stock)) {
            group.stream().sorted().filter(name -> !names.contains(name)).forEach(names::add);
        }
        return names.isEmpty() ? "" : "재료: " + String.join(", ", names.subList(0, Math.min(names.size(), MAX_QUERY_INGREDIENTS)));
    }

    /** 보유하지 않은 주재료 수 (기본 양념 제외) */
    private static int missing(Recipe recipe, Set<String> stock) {
        return (int) new HashSet<>(names(recipe)).stream()
                .filter(name -> !stock.contains(name) && !SEASONINGS.contains(name))
                .count();
    }

    private static int score(Recipe recipe, Set<String> stock, Set<String> soon) {
        Set<String> used = new HashSet<>(names(recipe));
        int stockedHits = (int) used.stream().filter(stock::contains).count();
        int imminentHits = (int) used.stream().filter(soon::contains).count();
        return stockedHits + imminentHits * 2;
    }

    private static ReferenceRecipe toReference(Recipe recipe) {
        List<String> ingredients = recipe.getIngredients().stream()
                .map(ingredient -> ingredient.getIngredientName().strip() + " " + amount(ingredient))
                .toList();
        List<String> steps = recipe.getSteps().stream().limit(MAX_STEPS)
                .map(step -> step.length() > MAX_STEP_LENGTH ? step.substring(0, MAX_STEP_LENGTH) : step)
                .toList();
        return new ReferenceRecipe(recipe.getName(), recipe.getCookTimeMin(), ingredients, steps);
    }

    private static String amount(RecipeIngredient ingredient) {
        BigDecimal qty = ingredient.getRequiredQty();
        String text = qty == null ? "" : qty.stripTrailingZeros().toPlainString();
        return (text + (ingredient.getUnit() == null ? "" : ingredient.getUnit())).strip();
    }

    private static String dishKey(Recipe recipe) {
        return recipe.getDishGroup() != null ? recipe.getDishGroup() : recipe.getName();
    }

    private static List<String> names(Recipe recipe) {
        return recipe.getIngredients().stream().map(i -> i.getIngredientName().strip()).toList();
    }

    private static Set<String> normalized(Collection<String> values) {
        return values == null ? Set.of() : values.stream().filter(v -> v != null && !v.isBlank())
                .map(String::strip).collect(Collectors.toSet());
    }
}
