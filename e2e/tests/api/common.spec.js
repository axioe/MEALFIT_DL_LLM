// SC-06 공통 오류 · 인증 + 검수 레시피 품질 — BB-CM-01~03, BB-RD-01~02
import { test, expect } from '@playwright/test'
import { call, expectSafeError, users } from '../helpers.js'

test.describe('SC-06 공통 오류 · 인증', () => {
  test('BB-CM-01 깨진 JSON은 400이고 응답에 내부 정보가 없다', async ({ request }) => {
    const r = await call(request, 'POST', '/api/v1/meal-plans/recommend', { user: users().rc1, raw: '{broken' })
    expect(r.status).toBe(400)
    expectSafeError(r)
  })

  test('BB-CM-02 없는 레시피는 404 공통 형식 (기능별 오류 코드)', async ({ request }) => {
    const r = await call(request, 'GET', '/api/v1/recipes/999999999', { user: users().rc1 })
    expect(r.status).toBe(404)
    expect(r.body).toMatchObject({ status: 404, code: 'RECIPE_001' })
    expect(r.body).toHaveProperty('message')
    expectSafeError(r)
  })

  test('BB-CM-03 형식이 틀리거나 서명이 틀린 토큰은 401', async ({ request }) => {
    for (const token of ['not-a-jwt', 'eyJhbGciOiJIUzI1NiJ9.e30.invalidsignature']) {
      const r = await call(request, 'GET', '/api/v1/me/allergies', { headers: { Authorization: `Bearer ${token}` } })
      expect(r.status, token).toBe(401)
    }
  })
})

test.describe('검수 레시피 품질 (V18)', () => {
  test('BB-RD-01 공개 레시피 목록 전체에 재료 나열식(·) 이름이 없다', async ({ request }) => {
    const first = (await call(request, 'GET', '/api/v1/recipes/public', { params: { page: 1 } })).body
    const bad = []
    let seen = 0
    for (let page = 1; page <= first.totalPages; page++) {
      const body = page === 1 ? first : (await call(request, 'GET', '/api/v1/recipes/public', { params: { page } })).body
      seen += body.items.length
      bad.push(...body.items.filter((x) => x.name.includes('·')).map((x) => x.name))
    }
    test.info().annotations.push({ type: '확인 건수', description: `${seen}개 / 전체 ${first.total}개` })
    expect(seen).toBe(first.total)
    expect(bad).toEqual([])
  })

  test('BB-RD-02 양념 조합 자연스러움 (사람 판정)', async () => {
    test.skip(true, '수동: 교차 검증 시트(MealFit_레시피_교차검증_20261127)에서 무작위 20개를 사람이 확인')
  })
})
