// 운동 화면 블랙박스 테스트 (MEALFIT-129 QA-27 화면 흐름, D18 위험 신호 차단, QA-35 자세 판별 꺼짐 표시)
// 케이스 ID(BB-WO-nn)는 결과서에 운동 항목이 들어가기 전 임시 번호다.
import { test, expect } from '@playwright/test'
import { call, capture, day, uiLogin, users } from '../helpers.js'

const isSundayInSeoul = () => new Date(`${day(0)}T00:00:00Z`).getUTCDay() === 0

async function makeTodayRoutine(request, user) {
  const r = await call(request, 'POST', '/api/v1/workout-routines/recommend', {
    user, data: { goal: 'hypertrophy', daysPerWeek: 6, sessionMinutes: 30, equipment: ['dumbbell'], injuries: [], startDate: day(0) },
  })
  expect(r.status, r.text).toBe(201)
  return r.body
}

test('BB-WO-14 화면에서 오늘 운동을 15분으로 바꾸고 완료를 기록하면 새로고침 뒤에도 유지된다', async ({ page, request }, testInfo) => {
  test.skip(isSundayInSeoul(), '일요일에는 오늘 세션이 없다 (주 6일 = 월~토)')
  const user = users().woui
  await makeTodayRoutine(request, user)
  await uiLogin(page, user)
  await page.goto('/workout')
  await expect(page.getByRole('heading', { name: '오늘 운동' })).toBeVisible()
  await expect(page.getByText('의학적 진단')).toBeVisible()

  const minutes = page.getByLabel('운동 시간 변경')
  await minutes.getByRole('button', { name: '15분' }).click()
  await expect(page.getByRole('status').filter({ hasText: /조정|15분/ })).toBeVisible()
  // 조정 후 세션 시간은 15분 이내(동작 구성에 따라 14분 등)로 다시 계산되고, 그 값이 선택된 상태로 보인다
  const pressed = minutes.locator('button[aria-pressed="true"]')
  await expect(pressed).toHaveText(/^\d+분$/)
  const adjustedText = await pressed.innerText()
  expect(parseInt(adjustedText, 10)).toBeLessThanOrEqual(15)

  await page.getByRole('button', { name: '운동 시작' }).click()
  // 수행 상태는 운동별 체크·세트 수로 계산된다 (전부 완료 → 완료)
  await page.getByRole('button', { name: '전부 완료' }).click()
  const items = page.getByRole('list', { name: '운동별 수행 기록' }).getByRole('checkbox')
  await expect(items.first()).toBeChecked()
  await expect(page.getByRole('status').filter({ hasText: '수행 상태 · 완료' })).toBeVisible()
  await page.getByLabel('실제로 운동한 시간 (분)').fill('15')
  await page.getByRole('button', { name: '운동 기록 저장' }).click()
  await expect(page.getByRole('status').filter({ hasText: '운동 기록을 저장했어요' })).toBeVisible()
  await expect(page.getByText('기록 · 완료 · 15분')).toBeVisible()
  await capture(page, testInfo, 'BB-WO-14')

  await page.reload()
  await expect(page.getByText('기록 · 완료 · 15분')).toBeVisible()
  await expect(pressed).toHaveText(adjustedText)
  await expect(page.getByText(/이번 주 · 완료 1회/)).toBeVisible()
})

test('BB-WO-15 화면에서 위험 신호를 입력하면 119 안내가 뜨고 운동 시작 대신 건너뜀만 기록할 수 있다', async ({ page, request }, testInfo) => {
  test.skip(isSundayInSeoul(), '일요일에는 오늘 세션이 없다 (주 6일 = 월~토)')
  const user = users().wouisafe
  await makeTodayRoutine(request, user)
  await uiLogin(page, user)
  await page.goto('/workout')

  await page.getByText('문장으로 조정').click()
  await page.getByLabel('바꾸고 싶은 점').fill('가슴이 답답하고 어지러워요')
  await page.getByRole('button', { name: '루틴에 반영' }).click()
  await expect(page.getByRole('status').filter({ hasText: '119' })).toBeVisible()
  await expect(page.getByRole('status').filter({ hasText: '운동 시작이 제한됐어요' })).toBeVisible()
  await expect(page.getByRole('button', { name: '운동 시작' })).toHaveCount(0)
  await expect(page.getByLabel('운동 시간 변경').getByRole('button').first()).toBeDisabled()
  await capture(page, testInfo, 'BB-WO-15')

  await page.getByRole('button', { name: '건너뜀 기록' }).click()
  // 위험 신호로 차단된 세션은 모든 운동이 0세트로 고정되고 건너뜀으로만 기록된다
  await expect(page.getByRole('status').filter({ hasText: '수행 상태 · 건너뜀' })).toBeVisible()
  await expect(page.getByRole('button', { name: '전부 완료' })).toBeDisabled()
  const items = page.getByRole('list', { name: '운동별 수행 기록' }).getByRole('checkbox')
  await expect(items.first()).toBeDisabled()
  await expect(items.first()).not.toBeChecked()
  await expect(page.getByLabel('실제로 운동한 시간 (분)')).toHaveCount(0)
  await page.getByRole('button', { name: '운동 기록 저장' }).click()
  await expect(page.getByText('기록 · 건너뜀')).toBeVisible()
})

test('BB-PO-10 자세 판별이 꺼져 있으면 패널은 준비 중으로 보이고 운동 루틴 화면은 그대로 동작한다', async ({ page, request }, testInfo) => {
  test.skip(process.env.E2E_POSE === '1', '백엔드를 AI_POSE_ENABLED=true로 띄운 실행에서는 확인하지 않는다')
  const user = users().woui
  await makeTodayRoutine(request, user)
  await uiLogin(page, user)
  await page.goto('/workout')
  await expect(page.getByRole('heading', { name: '운동 자세 분석' })).toBeVisible()
  await expect(page.getByRole('status').filter({ hasText: '자세 분석은 아직 준비 중입니다.' })).toBeVisible()
  await expect(page.getByLabel('요일별 루틴')).toBeVisible()
  await capture(page, testInfo, 'BB-PO-10')
})
