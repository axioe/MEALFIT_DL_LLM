// SC-03 레시피 알레르기 확인 — BB-RA-01~03
import { test, expect } from '@playwright/test'
import { call, day, findSoyEggRecipe, recommend, setAllergies, users } from '../helpers.js'

test.describe('SC-03 레시피 알레르기 확인', () => {
  test('BB-RA-01 밀·알류 알레르기면 간장은 확인 필요(밀), 달걀은 포함(알류)으로 경고한다', async ({ request }) => {
    const u = users().ra
    await setAllergies(request, u, ['WHEAT', 'EGG'], ['키위'])
    const id = await findSoyEggRecipe(request, u)
    const r = await call(request, 'GET', `/api/v1/recipes/${id}/allergen-check`, { user: u })
    expect(r.status).toBe(200)
    expect(r.body.safe).toBe(false)
    expect(r.body.warnings).toContainEqual(expect.objectContaining({ ingredientName: '간장', allergen: '밀', reason: 'MAY_CONTAIN' }))
    expect(r.body.warnings).toContainEqual(expect.objectContaining({ ingredientName: '달걀', reason: 'CONTAINS' }))
  })

  test('BB-RA-02 알레르기 재료가 없는 레시피는 안전으로 표시하고 경고가 없다', async ({ request }) => {
    const u = users().ra
    const catalog = (await call(request, 'GET', '/api/v1/recipes/public', { params: { page: 1 } })).body
    let safe = null
    for (const item of catalog.items) {
      const r = await call(request, 'GET', `/api/v1/recipes/${item.id}/allergen-check`, { user: u })
      if (r.body.safe) { safe = r.body; break }
    }
    expect(safe, '첫 페이지에 안전한 레시피가 하나 이상 있어야 함').not.toBeNull()
    expect(safe.warnings).toEqual([])
  })

  // 회원 개인 레시피는 LLM 생성으로만 만들어진다 → LLM을 켠 환경(E2E_LLM=1, README 'LLM 켠 실행')에서만 돈다.
  // LLM 꺼진 기본 실행에서는 건너뛰고, 같은 내용은 백엔드 NonFunctionalSecurityTest가 확인한다.
  test('BB-RA-03 다른 회원의 개인 레시피는 조회·알레르기 확인 모두 404', async ({ request }) => {
    test.skip(process.env.E2E_LLM !== '1', 'LLM 꺼진 실행: E2E_LLM=1로 LLM 켠 환경에서 확인 (README)')
    test.setTimeout(1_200_000) // CPU LLM 생성 대기 (1회 약 2분, 최대 3회)
    const owner = users().ra
    const other = users().other
    // BB-RA-01이 같은 계정에 밀·알류 알레르기를 남기므로 비우고 시작한다 (알레르기 재료가 든 LLM 응답은 거부됨)
    await setAllergies(request, owner, [], [])
    // LLM 응답이 형식 검사에서 거부되면(502) 그 끼니는 검수 레시피로 대체된다 → 날짜를 바꿔 최대 3번 시도
    let mine = []
    const tries = []
    for (let i = 1; i <= 3 && mine.length === 0; i++) {
      const r = await recommend(request, owner, day(i))
      expect(r.status, r.text).toBe(201)
      mine = r.body.mealPlans.map((m) => m.recipe).filter((x) => x.source === 'AI_GENERATED')
      tries.push(r.body.mealPlans.map((m) => `${m.mealType}:${m.recipe.source}`).join(' / '))
    }
    test.info().annotations.push({ type: '추천 시도', description: tries.join(' | ') })
    expect(mine.length, `AI 생성 개인 레시피가 있어야 함 (백엔드 AI 호출·LLM 응답 확인): ${tries.join(' | ')}`).toBeGreaterThan(0)
    for (const rec of mine) {
      expect((await call(request, 'GET', `/api/v1/recipes/${rec.id}`, { user: owner })).status, '본인 조회').toBe(200)
      expect((await call(request, 'GET', `/api/v1/recipes/${rec.id}/allergen-check`, { user: owner })).status, '본인 알레르기 확인').toBe(200)
      const view = await call(request, 'GET', `/api/v1/recipes/${rec.id}`, { user: other })
      const check = await call(request, 'GET', `/api/v1/recipes/${rec.id}/allergen-check`, { user: other })
      expect(view.status, view.text).toBe(404)
      expect(check.status, check.text).toBe(404)
      expect(view.text).not.toContain(rec.name)
      expect(check.text).not.toContain(rec.name)
    }
  })
})
