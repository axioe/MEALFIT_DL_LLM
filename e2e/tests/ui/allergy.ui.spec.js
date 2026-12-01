// SC-01 알레르기 설정 (화면) — BB-AL-01, BB-AL-06
import { test, expect } from '@playwright/test'
import { call, capture, setAllergies, uiLogin, users } from '../helpers.js'

async function openAllergyForm(page) {
  await page.goto('/mypage')
  await page.getByRole('tab', { name: /식단 · 알레르기/ }).click()
  const form = page.locator('form', { has: page.getByRole('heading', { name: '내 알레르기' }) })
  await expect(form).toBeVisible()
  return form
}

test.describe.serial('SC-01 알레르기 설정 (화면)', () => {
  test.beforeAll(async ({ request }) => {
    await setAllergies(request, users().ui1, [], [])
  })

  test('BB-AL-01 알레르기 설정을 열면 분류 8개 · 항목 23개가 보인다', async ({ page }, testInfo) => {
    await uiLogin(page, users().ui1)
    const form = await openAllergyForm(page)
    await expect(form.locator('fieldset fieldset > legend')).toHaveCount(8)
    await expect(form.getByRole('checkbox')).toHaveCount(23)
    await expect(form.getByRole('checkbox', { name: /땅콩/ })).toBeVisible()
    await form.scrollIntoViewIfNeeded()
    await capture(page, testInfo, 'BB-AL-01')
  })

  test('BB-AL-06 "계란" 검색 → 알류 선택 + "양배추" 직접 입력 → 저장 → 다시 열어도 유지된다', async ({ page, request }, testInfo) => {
    const u = users().ui1
    await uiLogin(page, u)
    let form = await openAllergyForm(page)
    await form.getByPlaceholder('예: 계란, 참기름').fill('계란')
    await expect(form.getByLabel('알레르기 검색 결과')).toContainText('알류')
    await form.getByLabel('알레르기 검색 결과').getByRole('checkbox', { name: /^알류/ }).check()
    await form.getByLabel('목록에 없는 재료 직접 입력').fill('양배추')
    await form.getByRole('button', { name: '추가', exact: true }).click()
    await form.getByRole('button', { name: '알레르기 저장' }).click()
    await expect(form.getByRole('status')).toBeVisible()
    await capture(page, testInfo, 'BB-AL-06-저장')

    await page.reload()
    form = await openAllergyForm(page)
    await expect(form.locator('fieldset fieldset').getByRole('checkbox', { name: /^알류/ })).toBeChecked()
    await expect(form.getByLabel('직접 입력한 재료')).toContainText('양배추')
    await capture(page, testInfo, 'BB-AL-06-다시열기')

    const saved = (await call(request, 'GET', '/api/v1/me/allergies', { user: u })).body
    expect(saved.selected.map((s) => s.name)).toEqual(['알류'])
    expect(saved.custom).toEqual(['양배추'])
  })
})
