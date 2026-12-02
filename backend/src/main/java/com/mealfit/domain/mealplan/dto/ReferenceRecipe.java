package com.mealfit.domain.mealplan.dto;

import java.util.List;

/**
 * LLM 생성에 참고 자료로 넘기는 검수 레시피 (RAG, LLM-02 1단계).
 * Spring이 알레르기·제외 재료를 걸러 낸 공용 레시피만 담는다. 개인 데이터는 넣지 않는다.
 *
 * @param name        메뉴명
 * @param cookTimeMin 검수된 조리 시간(분). LLM이 조리 시간을 길게 잡지 않게 함께 준다
 * @param ingredients "재료명 수량단위" 형식 (예: "두부 300g")
 * @param steps       조리 단계 (짧게 자른 것)
 */
public record ReferenceRecipe(String name, int cookTimeMin, List<String> ingredients, List<String> steps) {
}
