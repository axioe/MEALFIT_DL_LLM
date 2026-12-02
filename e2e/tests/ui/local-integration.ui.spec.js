import { createServer } from 'node:http'
import { once } from 'node:events'
import { test, expect } from '@playwright/test'
import { addLot, call, day, recommend, uiLogin, users } from '../helpers.js'

test('QA-22 재고 수정과 구매 완료가 대시보드·상세 화면에 일치한다', async ({ page, request }) => {
  const user = users().dashboard
  const name = '검증용양배추'
  await addLot(request, user, name, 2, '개')
  const plans = await recommend(request, user, day(0))
  expect(plans.status).toBe(201)
  const meal = plans.body.mealPlans[0]
  const confirm = await call(request, 'POST', '/api/v1/meal-plans/' + meal.id + '/confirm', { user })
  expect(confirm.status).toBe(200)
  const { body: shopping } = await call(request, 'GET', '/api/v1/shopping-items', { user })
  expect(shopping.length).toBeGreaterThan(0)
  const item = shopping[0]

  await uiLogin(page, user)
  await page.goto('/fridge')
  const group = page.getByRole('button', { name: new RegExp(name) }).first()
  await expect(group).toContainText('2개')
  if (await group.getAttribute('aria-expanded') !== 'true') await group.click()
  await page.getByRole('button', { name: '수정', exact: true }).first().click()
  await page.getByLabel(/변경 후 최종 수량/).fill('4')
  await page.getByRole('button', { name: '수정 저장' }).click()
  await expect(group).toContainText('4개')
  await page.goto('/dashboard')
  await expect(page.getByRole('listitem').filter({ hasText: name })).toContainText('4개')
  const shortages = page.locator('section').filter({ has: page.getByRole('heading', { name: '사야 할 재료' }) })
  await expect(shortages).toContainText(item.ingredientName)
  await page.goto('/shopping')
  await page.getByRole('button', { name: new RegExp(item.ingredientName) }).first().click()
  await page.getByLabel(/실제로 산 수량/).fill(String(item.remainingQty))
  await page.getByRole('button', { name: '구매 기록하기' }).click()
  await expect(page.getByRole('status')).toContainText('구매 수량을 기록')
  await page.goto('/dashboard')
  await expect(shortages).not.toContainText(item.ingredientName)
  const { body: dashboard } = await call(request, 'GET', '/api/v1/dashboard', { user })
  expect(dashboard.shortages.some(row => row.id === item.id)).toBe(false)
  expect(Number(dashboard.expiringLots.find(row => row.ingredientName === name).quantity)).toBe(4)
  await page.goto('/calendar')
  await expect(page.getByRole('link', { name: meal.recipe.name, exact: true })).toBeVisible()
  const intake = page.getByRole('group', { name: /섭취 기록/ })
  await intake.getByRole('button', { name: /먹/ }).click()
  await expect(intake.getByRole('button', { name: /먹/ })).toHaveAttribute('aria-pressed', 'true')
  await page.reload()
  await expect(intake.getByRole('button', { name: /먹/ })).toHaveAttribute('aria-pressed', 'true')
})

test('체중 기록을 저장·수정하면 새로고침과 홈에 반영되고 삭제할 수 있다', async ({ page }) => {
  await uiLogin(page, users().weight)
  await page.goto('/weight')
  await page.getByRole('button', { name: '+ 체중 기록' }).click()
  await page.getByRole('spinbutton', { name: '체중 (kg)' }).fill('71.2')
  await page.getByRole('button', { name: '저장하기' }).click()
  const edit = page.getByRole('button', { name: day(0) + ' 체중 수정' })
  await expect(edit).toBeVisible()
  await edit.click()
  await page.getByRole('spinbutton', { name: '체중 (kg)' }).fill('70.8')
  await page.getByRole('button', { name: '저장하기' }).click()
  await expect(page.getByRole('dialog')).not.toBeVisible()
  await page.reload()
  await expect(page.getByText('70.8 kg', { exact: true })).toBeVisible()
  await page.goto('/dashboard')
  const weight = page.locator('section').filter({ has: page.getByRole('heading', { name: '체중 추이' }) })
  await expect(weight).toContainText('70.8')
  await page.goto('/weight')
  page.once('dialog', dialog => dialog.accept())
  await page.getByRole('button', { name: day(0) + ' 체중 삭제' }).click()
  await expect(edit).toHaveCount(0)
})

test('15분 요리 연결 실패·시간 초과 뒤 수동 재시도 한 번으로 복구된다', async ({ page, request }) => {
  // Spring의 AI_SERVICE_URL을 같은 루프백 포트로 설정한다. 브라우저와 Spring API는 실제로 실행한다.
  const port = Number(process.env.E2E_AI_STUB_PORT ?? 59999)
  const user = users().quick
  await addLot(request, user, '달걀', 4, '개')
  await uiLogin(page, user)
  await page.goto('/recommend?mode=quick')
  const alert = page.getByRole('alert').filter({ hasText: '연결' })
  await expect(alert).toBeVisible()
  let responding = false
  let calls = 0
  const server = createServer((req, res) => {
    if (req.method !== 'POST' || req.url !== '/ai/quick-recipes') {
      res.writeHead(404).end()
      return
    }
    calls++
    req.resume()
    if (!responding) return
    const recipes = ['달걀찜', '달걀볶음', '달걀구이'].map(title => ({
      title, description: '재시도 검증용', reason: '선택한 재료 사용', servings: 1, cookingMinutes: 10,
      steps: ['달걀을 익힙니다.'], ingredients: [{ name: '달걀', quantity: 1, unit: '개',
        inventory: { quantity: 4, unit: '개', shortageQuantity: 0, status: 'SUFFICIENT', hasIncompatibleUnits: false } }],
    }))
    res.writeHead(200, { 'Content-Type': 'application/json' })
    res.end(JSON.stringify({ source: 'AI_GENERATED', asOfDate: day(0), recipes }))
  })
  try {
    server.listen(port, '127.0.0.1')
    await once(server, 'listening')
    await alert.getByRole('button', { name: '다시 시도' }).click()
    const timeout = page.getByRole('alert').filter({ hasText: '시간' })
    await expect(timeout).toBeVisible({ timeout: 28_000 })
    expect(calls).toBe(1)
    responding = true
    await timeout.getByRole('button', { name: '다시 시도' }).click()
    await expect(page.getByRole('list', { name: '요리 목록' }).getByRole('listitem')).toHaveCount(3)
    expect(calls).toBe(2)
    await expect(page.getByRole('alert')).toHaveCount(0)
  } finally {
    server.closeAllConnections()
    if (server.listening) await new Promise(resolve => server.close(resolve))
  }
})
