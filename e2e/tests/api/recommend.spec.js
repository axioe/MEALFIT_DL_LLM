// SC-02 알레르기 반영 하루 세 끼 추천 (결정 테이블 R1~R5) — LLM 꺼짐 = 검수 레시피 대체
import { test, expect } from '@playwright/test'
import { addLot, call, day, recipeIngredients, recommend, setAllergies, setProfile, users } from '../helpers.js'

async function threeMeals(request, user, date) {
  const r = await recommend(request, user, date)
  expect(r.status, r.text).toBeLessThan(300)
  expect(r.body.mealPlans).toHaveLength(3)
  return r.body.mealPlans
}

async function check(request, user, plan) {
  const r = await call(request, 'GET', `/api/v1/recipes/${plan.recipe.id}/allergen-check`, { user })
  expect(r.status).toBe(200)
  return r.body
}

test.describe('SC-02 알레르기 반영 추천', () => {
  test('BB-RC-01 [R1] 조건이 없으면 세 끼가 모두 검수 레시피로 만들어진다', async ({ request }) => {
    const plans = await threeMeals(request, users().rc1, day(1))
    expect(plans.map((p) => p.mealType)).toEqual(['BREAKFAST', 'LUNCH', 'DINNER'])
    for (const p of plans) expect(p.recipe.source).toBe('LOCAL_FALLBACK')
  })

  test('BB-RC-02 [R2] 밀 알레르기면 밀 포함·확인 필요 재료와 밀 계열 재고를 쓰지 않는다', async ({ request }) => {
    const u = users().rc2
    await setAllergies(request, u, ['WHEAT'], [])
    await addLot(request, u, '오트밀', 300, 'g')
    await addLot(request, u, '통밀 식빵', 300, 'g')
    const banned = ['간장', '된장', '오트밀', '통밀 식빵', '통밀 또띠아', '메밀면', '잡곡밥', '김치']
    for (const p of await threeMeals(request, u, day(1))) {
      const names = await recipeIngredients(request, u, p.recipe.id)
      for (const b of banned) expect(names, `${p.recipe.name}`).not.toContain(b)
      expect((await check(request, u, p)).safe, p.recipe.name).toBe(true)
    }
  })

  test('BB-RC-03 [R3] 우유 알레르기 + 제외 재료 계란이면 같은 계열·동의어를 모두 빼고 보유 퀴노아를 쓴다', async ({ request }) => {
    const u = users().rc3
    await setAllergies(request, u, ['MILK'], [])
    await setProfile(request, u, { excludedIngredients: ['계란'] })
    await addLot(request, u, '퀴노아', 200, 'g')
    const all = []
    for (const p of await threeMeals(request, u, day(1))) {
      const names = await recipeIngredients(request, u, p.recipe.id)
      all.push(...names)
      for (const b of ['치즈', '버터', '생크림', '요거트', '우유', '달걀', '계란', '마요네즈']) expect(names, p.recipe.name).not.toContain(b)
      expect((await check(request, u, p)).safe, p.recipe.name).toBe(true)
    }
    expect(all).toContain('퀴노아')
  })

  test('BB-RC-04 [R4] 직접 입력한 "양배추"가 이름에 든 재료는 쓰지 않는다', async ({ request }) => {
    const u = users().rc4
    await setAllergies(request, u, [], ['양배추'])
    for (const p of await threeMeals(request, u, day(1))) {
      const names = await recipeIngredients(request, u, p.recipe.id)
      expect(names.filter((n) => n.includes('양배추')), p.recipe.name).toEqual([])
    }
  })

  test('BB-RC-05 [R5] 날짜를 바꿔 세 번 추천해도 하루 안에 같은 요리 이름이 겹치지 않는다', async ({ request }) => {
    const u = users().rc5
    for (const offset of [1, 2, 3]) {
      const names = (await threeMeals(request, u, day(offset))).map((p) => p.recipe.name)
      expect(new Set(names).size, names.join(' / ')).toBe(3)
    }
  })

  test('BB-RC-06 추천된 레시피 이름은 재료 나열(·)이 아닌 요리 이름이다', async ({ request }) => {
    const u = users().rc5
    const r = await call(request, 'GET', '/api/v1/meal-plans', { user: u, params: { date: day(1) } })
    const plans = r.status === 200 && Array.isArray(r.body) ? r.body : (await threeMeals(request, u, day(4)))
    for (const p of plans) expect(p.recipe.name).not.toContain('·')
  })

  test('BB-RC-07 같은 날짜로 다시 추천해도 서버 오류(5xx) 없이 처리된다', async ({ request }) => {
    const r = await recommend(request, users().rc1, day(1))
    expect(r.status, r.text).toBeLessThan(500)
  })
})
