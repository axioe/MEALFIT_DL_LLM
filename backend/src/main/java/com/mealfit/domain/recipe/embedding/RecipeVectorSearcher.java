package com.mealfit.domain.recipe.embedding;

import java.util.List;

/** 질의 문장과 의미가 가까운 공용 레시피 ID를 가까운 순으로 돌려준다 (RAG 2단계). */
public interface RecipeVectorSearcher {

    /** 검색을 못 쓰면(꺼짐·임베딩 서비스 실패·회로 열림) 빈 목록 — 호출한 쪽이 1단계 규칙으로 대체한다. */
    List<Long> similarRecipeIds(String query);
}
