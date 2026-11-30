// SC-04 · SC-05 헤더 통합 검색 (화면) + SC-06 오류 안내 — BB-SE-01·09·10 화면, BB-CM-04
import { test, expect } from '@playwright/test'
import { addLot, capture, setAllergies, uiLogin, users } from '../helpers.js'

async function headerSearch(page, q) {
  const box = page.getByLabel('통합 검색어')
  await box.fill(q)
  await box.press('Enter')
  const results = page.getByRole('region', { name: '통합 검색 결과' })
  await expect(results).toBeVisible()
  return results
}

test.describe.serial('SC-04 · SC-05 헤더 통합 검색 (화면)', () => {
  test.beforeAll(async ({ request }) => {
    const u = users().ui1
    await addLot(request, u, '달걀', 4, '개')
    await setAllergies(request, u, ['EGG'], [])
  })

  test('BB-SE-01 [화면] 로그인 후 "달걀" 검색 → 레시피와 내 냉장고 결과가 묶여 보인다', async ({ page }, testInfo) => {
    await uiLogin(page, users().ui1)
    const results = await headerSearch(page, '달걀')
    await expect(results.getByRole('region', { name: '레시피' })).toBeVisible()
    await expect(results).toContainText('달걀')
    await capture(page, testInfo, 'BB-SE-01')
  })

  test('BB-SE-09 [화면] 알류 알레르기면 달걀 레시피에 "알레르기 주의"가 붙는다', async ({ page }, testInfo) => {
    await uiLogin(page, users().ui1)
    const results = await headerSearch(page, '달걀')
    await expect(results.getByText('알레르기 주의').first()).toBeVisible()
    await capture(page, testInfo, 'BB-SE-09')
  })

  test('BB-SE-10 [화면] 로그인 없이 "두부" 검색 → 레시피·운동만 보인다', async ({ page }, testInfo) => {
    await page.goto('/')
    const results = await headerSearch(page, '두부')
    await expect(results.getByRole('region', { name: '레시피' })).toBeVisible()
    await expect(results).not.toContainText('내 냉장고')
    await capture(page, testInfo, 'BB-SE-10')
  })

  test('BB-CM-04 [화면] 검색 API가 실패해도 화면이 멈추지 않고 "다시 시도"를 안내한다', async ({ page }, testInfo) => {
    await uiLogin(page, users().ui1)
    await page.route('**/api/v1/search?**', (route) => route.abort())
    const results = await headerSearch(page, '두부')
    await expect(results.getByRole('button', { name: '다시 시도' }).first()).toBeVisible()
    await capture(page, testInfo, 'BB-CM-04')
  })
})
