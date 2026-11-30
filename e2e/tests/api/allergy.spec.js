// SC-01 알레르기 설정 (API 확인분) — BB-AL-02~05, 07~10
import { test, expect } from '@playwright/test'
import { call, setAllergies, setProfile, users } from '../helpers.js'

const search = (request, user, q) => call(request, 'GET', '/api/v1/allergens/search', { user, params: { q } })

test.describe('SC-01 알레르기 설정', () => {
  test('BB-AL-02 정식 이름 "땅콩"으로 검색하면 땅콩이 이름 일치로 나온다', async ({ request }) => {
    const r = await search(request, users().alg, '땅콩')
    expect(r.status).toBe(200)
    expect(r.body.find((x) => x.code === 'PEANUT')).toMatchObject({ name: '땅콩', matchedBy: 'NAME' })
  })

  test('BB-AL-03 별칭 "계란"으로 검색하면 알류가 별칭 일치로 나온다', async ({ request }) => {
    const r = await search(request, users().alg, '계란')
    expect(r.status).toBe(200)
    expect(r.body.find((x) => x.code === 'EGG')).toMatchObject({ name: '알류', matchedBy: 'ALIAS' })
  })

  test('BB-AL-04 재료 이름 "식빵"으로 검색하면 알류가 재료 일치(확인 필요)로 나온다', async ({ request }) => {
    // 계획서의 '마요네즈'는 재료 기준표(59종)에 없어 사전 검색 대상이 아님 → 기준표에 있는 재료로 정정 (개선 의견 OBS-01)
    const r = await search(request, users().alg, '식빵')
    expect(r.status).toBe(200)
    expect(r.body.find((x) => x.code === 'EGG')).toMatchObject({ matchedBy: 'INGREDIENT', certainty: 'MAY_CONTAIN' })
  })

  test('BB-AL-05 검색어 경계값: 50자 200 · 51자 400 · 공백만 빈 목록', async ({ request }) => {
    const u = users().alg
    expect((await search(request, u, '가'.repeat(50))).status).toBe(200)
    const over = await search(request, u, '가'.repeat(51))
    expect(over.status).toBe(400)
    expect(over.body.code).toBe('COMMON_400')
    const blank = await search(request, u, '   ')
    expect(blank.status).toBe(200)
    expect(blank.body).toEqual([])
  })

  test('BB-AL-07 알레르기를 모두 비우고 저장하면 빈 상태로 돌아온다', async ({ request }) => {
    const u = users().alg
    await setAllergies(request, u, ['EGG'], ['양배추'])
    await setAllergies(request, u, [], [])
    const r = await call(request, 'GET', '/api/v1/me/allergies', { user: u })
    expect(r.body).toEqual({ selected: [], custom: [] })
  })

  test('BB-AL-08 알레르기만 바꿔 저장해도 식단 목표·조리 시간·예산·제외 재료는 그대로다', async ({ request }) => {
    const u = users().alg
    await setProfile(request, u, { goal: 'LOSE', cookTimeMin: 20, mealBudget: 8000, excludedIngredients: ['오이'] })
    await setAllergies(request, u, ['MILK'], [])
    const p = (await call(request, 'GET', '/api/v1/me/profile', { user: u })).body
    expect(p).toMatchObject({ goal: 'LOSE', cookTimeMin: 20, mealBudget: 8000 })
    expect(p.excludedIngredients).toEqual(['오이'])
  })

  test('BB-AL-09 없는 알레르기 코드는 400으로 거절하고 저장하지 않는다', async ({ request }) => {
    const u = users().alg
    await setAllergies(request, u, ['MILK'], [])
    const r = await call(request, 'PUT', '/api/v1/me/allergies', { user: u, data: { codes: ['NOPE'], custom: [] } })
    expect(r.status).toBe(400)
    const mine = (await call(request, 'GET', '/api/v1/me/allergies', { user: u })).body
    expect(mine.selected.map((s) => s.code)).toEqual(['MILK'])
  })

  test('BB-AL-10 로그인하지 않으면 알레르기 목록·저장이 401', async ({ request }) => {
    expect((await call(request, 'GET', '/api/v1/allergens')).status).toBe(401)
    expect((await call(request, 'PUT', '/api/v1/me/allergies', { data: { codes: [], custom: [] } })).status).toBe(401)
  })
})
