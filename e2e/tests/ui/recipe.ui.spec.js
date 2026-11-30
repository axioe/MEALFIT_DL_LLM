// SC-03 레시피 알레르기 확인 (화면) — BB-RA-01 화면
import { test, expect } from '@playwright/test'
import { capture, findSoyEggRecipe, setAllergies, uiLogin, users } from '../helpers.js'

test('BB-RA-01 [화면] 레시피 상세에서 간장(확인 필요)·달걀(포함) 경고를 보여 준다', async ({ page, request }, testInfo) => {
  const u = users().ra
  await setAllergies(request, u, ['WHEAT', 'EGG'], [])
  const id = await findSoyEggRecipe(request, u)
  await uiLogin(page, u)
  await page.goto(`/recipes/${id}`)
  const box = page.getByRole('region', { name: '내 알레르기 확인' })
  await expect(box).toContainText('간장')
  await expect(box).toContainText('달걀')
  await box.scrollIntoViewIfNeeded()
  await capture(page, testInfo, 'BB-RA-01')
})
