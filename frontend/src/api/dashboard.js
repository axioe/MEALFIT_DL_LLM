import { intakeApi } from '@/api/intake'
import { api } from '@/api/client'
import { dashboardMock } from '@/api/mocks/dashboardMock'

// [대시보드] 식단·섭취·임박 재료·부족분·오늘의 운동은 실데이터 집계 API(GET /api/v1/dashboard)를 사용한다.
// 컨디션 코칭 예시는 홈의 접힌 미리보기에서 사용한다.
export const dashboardApi = {
  getDashboard: (date, signal) =>
    api.get('/dashboard', { params: date ? { date } : undefined, signal }).then((r) => r.data),
  recordIntake: intakeApi.record,
  getProfile: () => api.get('/me/profile').then((r) => r.data),
  getCalendar: (from, to, signal) => api.get('/calendar', { params: { from, to }, signal }).then(r => r.data),
  getCoaching: () => dashboardMock.getCoaching(),
  checkCondition: (condition) => dashboardMock.checkCondition(condition),
}
