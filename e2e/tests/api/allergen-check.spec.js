// SC-03 레시피 알레르기 확인 — BB-RA-01~03
import { test, expect } from '@playwright/test'
import { call, findSoyEggRecipe, setAllergies, users } from '../helpers.js'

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

  test('BB-RA-03 다른 회원의 개인 레시피는 조회·알레르기 확인 모두 404', async () => {
    test.skip(true, '보류: 회원 개인 레시피는 LLM 생성으로만 만들어지는데 이번 환경은 LLM 꺼짐. 같은 내용은 NonFunctionalSecurityTest에서 확인됨')
  })
})
