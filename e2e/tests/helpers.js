import { readFileSync } from 'node:fs'
import { expect } from '@playwright/test'

export const API = process.env.E2E_API_URL ?? 'http://localhost:18080'
export const users = () => JSON.parse(readFileSync('.auth/users.json', 'utf8'))
export const day = (offset) => {
  const d = new Date(Date.now() + 9 * 3600_000 + offset * 86_400_000) // 서울 기준 날짜
  return d.toISOString().slice(0, 10)
}

/** API 호출. user가 있으면 Bearer 토큰을 붙인다. */
export async function call(request, method, path, { user, data, params, headers = {}, raw } = {}) {
  const h = { ...headers }
  if (user) h.Authorization = `Bearer ${user.token}`
  const opts = { method, headers: h, params, failOnStatusCode: false }
  if (raw !== undefined) { opts.data = raw; h['Content-Type'] = 'application/json' } else if (data !== undefined) opts.data = data
  const res = await request.fetch(`${API}${path}`, opts)
  let body = null
  const text = await res.text()
  try { body = JSON.parse(text) } catch { body = text }
  return { status: res.status(), body, text }
}

export async function setAllergies(request, user, codes = [], custom = []) {
  const r = await call(request, 'PUT', '/api/v1/me/allergies', { user, data: { codes, custom } })
  expect(r.status, r.text).toBeLessThan(300)
  return r
}

export async function setProfile(request, user, patch) {
  const cur = (await call(request, 'GET', '/api/v1/me/profile', { user })).body
  const body = {
    nickname: cur.nickname, goal: cur.goal ?? null, cookTimeMin: cur.cookTimeMin ?? null, mealBudget: cur.mealBudget ?? null,
    allergies: cur.allergies ?? [], excludedIngredients: cur.excludedIngredients ?? [], ...patch,
  }
  const r = await call(request, 'PUT', '/api/v1/me/profile', { user, data: body })
  expect(r.status, r.text).toBeLessThan(300)
  return r.body
}

export async function addLot(request, user, ingredientName, quantity, unit) {
  const r = await call(request, 'POST', '/api/v1/inventory/lots', {
    user, data: { ingredientName, quantity, unit, expiryDate: day(3), storageLocation: 'FRIDGE', minStockQty: 0 },
  })
  expect(r.status, r.text).toBeLessThan(300)
}

export async function recommend(request, user, planDate) {
  return call(request, 'POST', '/api/v1/meal-plans/recommend', { user, data: { planDate } })
}

export async function recipeIngredients(request, user, id) {
  const r = await call(request, 'GET', `/api/v1/recipes/${id}`, { user })
  expect(r.status, r.text).toBe(200)
  return r.body.ingredients.map((i) => i.ingredientName)
}

/** 오류 응답에 내부 정보가 없는지 */
export function expectSafeError(r) {
  expect(r.body).toHaveProperty('code')
  for (const leak of ['Exception', 'at com.', 'org.springframework', 'SQL', 'jdbc']) expect(r.text).not.toContain(leak)
}

/** 간장과 달걀이 함께 든 검수 레시피 id (화면 테스트에서도 사용) */
export async function findSoyEggRecipe(request, user) {
  for (let offset = 0; offset < 200; offset += 20) {
    const r = await call(request, 'GET', '/api/v1/search', { user, params: { q: '간장', types: 'RECIPE', limit: 20, offset } })
    for (const hit of r.body.recipes.items) {
      if ((await recipeIngredients(request, user, hit.id)).includes('달걀')) return hit.id
    }
    if (r.body.recipes.items.length < 20) break
  }
  throw new Error('간장과 달걀이 함께 든 레시피를 찾지 못했습니다')
}

/** 화면 로그인 */
export async function uiLogin(page, user) {
  await page.goto('/login')
  await page.getByPlaceholder('name@example.com').fill(user.email)
  await page.getByPlaceholder('비밀번호 입력').fill(user.password)
  await page.getByRole('button', { name: '로그인', exact: true }).click()
  await page.waitForURL((url) => !url.pathname.startsWith('/login'))
}

/** 결과서용 화면 캡처 (results/screens/<케이스 ID>.png) */
export async function capture(page, testInfo, id) {
  const path = `results/screens/${id}.png`
  await page.screenshot({ path, fullPage: false })
  await testInfo.attach(id, { path, contentType: 'image/png' })
}
