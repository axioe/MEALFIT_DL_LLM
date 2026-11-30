// SC-04 · SC-05 웹 통합 검색 — BB-SE-01~11
import { test, expect } from '@playwright/test'
import { addLot, call, day, recommend, setAllergies, users } from '../helpers.js'

const search = (request, user, params) => call(request, 'GET', '/api/v1/search', { user, params })
const GROUPS = ['recipes', 'inventory', 'mealPlans', 'shoppingItems', 'exercises', 'workouts']
const INJECTIONS = ['%', '_', "' OR '1'='1"]

test.describe.serial('SC-04 · SC-05 웹 통합 검색', () => {
  test.beforeAll(async ({ request }) => {
    const u = users().srch
    await addLot(request, u, '달걀', 6, '개')
    await recommend(request, u, day(1))
    await addLot(request, users().other, '용과', 1, '개')
  })

  test('BB-SE-01 "달걀"을 검색하면 6개 대상 묶음으로 결과가 나오고 내 재고가 잡힌다', async ({ request }) => {
    const r = await search(request, users().srch, { q: '달걀' })
    expect(r.status).toBe(200)
    for (const g of GROUPS) expect(r.body, g).toHaveProperty(g)
    expect(r.body.inventory.total).toBeGreaterThanOrEqual(1)
    expect(r.body.recipes.total).toBeGreaterThan(0)
  })

  test('BB-SE-02 별칭 "계란"과 "달걀"은 같은 대상을 찾는다', async ({ request }) => {
    const u = users().srch
    const a = (await search(request, u, { q: '달걀' })).body
    const b = (await search(request, u, { q: '계란' })).body
    expect(b.inventory.total).toBe(a.inventory.total)
    expect(b.recipes.total).toBe(a.recipes.total)
  })

  test('BB-SE-03 앞뒤 공백은 무시한다', async ({ request }) => {
    const u = users().srch
    const a = (await search(request, u, { q: '달걀' })).body
    const b = await search(request, u, { q: '   달걀   ' })
    expect(b.status).toBe(200)
    expect(b.body.recipes.total).toBe(a.recipes.total)
  })

  test('BB-SE-04 검색어 길이 경계값: 1자·50자 200 / 51자·공백만 400', async ({ request }) => {
    const u = users().srch
    expect((await search(request, u, { q: '파' })).status).toBe(200)
    expect((await search(request, u, { q: '가'.repeat(50) })).status).toBe(200)
    expect((await search(request, u, { q: '가'.repeat(51) })).status).toBe(400)
    expect((await search(request, u, { q: '   ' })).status).toBe(400)
  })

  test('BB-SE-05 limit 1·20 / 0·21, offset 0 / -1 경계값', async ({ request }) => {
    const u = users().srch
    for (const limit of [1, 20]) expect((await search(request, u, { q: '두부', limit })).status, `limit ${limit}`).toBe(200)
    for (const limit of [0, 21]) expect((await search(request, u, { q: '두부', limit })).status, `limit ${limit}`).toBe(400)
    expect((await search(request, u, { q: '두부', offset: 0 })).status).toBe(200)
    expect((await search(request, u, { q: '두부', offset: -1 })).status).toBe(400)
    const one = (await search(request, u, { q: '두부', limit: 1, types: 'RECIPE' })).body
    expect(one.recipes.items.length).toBeLessThanOrEqual(1)
  })

  test('BB-SE-06 types=RECIPE 이면 레시피 묶음만 돌려준다', async ({ request }) => {
    const r = await search(request, users().srch, { q: '달걀', types: 'RECIPE' })
    expect(r.status).toBe(200)
    expect(r.body.recipes).toBeTruthy()
    for (const g of GROUPS.slice(1)) expect(r.body[g], g).toBeUndefined()
  })

  test('BB-SE-07 %, _, 따옴표 주입은 글자 그대로 찾고 서버 오류가 없다', async ({ request }) => {
    const u = users().srch
    for (const q of INJECTIONS) {
      const r = await search(request, u, { q, types: 'RECIPE' })
      expect(r.status, q).toBe(200)
      expect(r.body.recipes.total, q).toBeLessThan(50)
    }
  })

  test('BB-SE-08 다른 회원의 재고는 검색되지 않는다', async ({ request }) => {
    expect((await search(request, users().srch, { q: '용과', types: 'INVENTORY' })).body.inventory.total).toBe(0)
    expect((await search(request, users().other, { q: '용과', types: 'INVENTORY' })).body.inventory.total).toBe(1)
  })

  test('BB-SE-09 알레르기 재료가 든 레시피는 빼지 않고 restricted로 표시한다', async ({ request }) => {
    const u = users().srch
    await setAllergies(request, u, ['EGG'], [])
    const r = await search(request, u, { q: '달걀', types: 'RECIPE', limit: 20 })
    const flagged = r.body.recipes.items.filter((x) => x.restricted)
    expect(flagged.length).toBeGreaterThan(0)
    expect(flagged[0].restrictedIngredients.join(',')).toMatch(/달걀|계란/)
  })

  test('BB-SE-10 로그인 없이 검색하면 레시피·운동 사전만 나온다', async ({ request }) => {
    const r = await call(request, 'GET', '/api/v1/search/public', { params: { q: '두부' } })
    expect(r.status).toBe(200)
    expect(r.body.recipes).toBeTruthy()
    expect(r.body.exercises).toBeTruthy()
    for (const g of ['inventory', 'mealPlans', 'shoppingItems', 'workouts']) expect(r.body[g], g).toBeUndefined()
  })

  test('BB-SE-11 로그인 없이 개인 대상을 요청하면 400, 회원 검색은 401', async ({ request }) => {
    expect((await call(request, 'GET', '/api/v1/search/public', { params: { q: '달걀', types: 'INVENTORY' } })).status).toBe(400)
    expect((await call(request, 'GET', '/api/v1/search', { params: { q: '달걀' } })).status).toBe(401)
  })
})
