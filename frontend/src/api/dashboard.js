import { intakeApi } from '@/api/intake'
import { api } from '@/api/client'
import { dashboardMock } from '@/api/mocks/dashboardMock'

// [대시보드] 식단·섭취·임박 재료·부족분·오늘의 운동은 실데이터 집계 API(GET /api/v1/dashboard)를 사용한다.
// 체중·코칭의 예시 데이터는 홈의 별도 접힌 미리보기에서만 사용한다.
export const dashboardApi = {
  getDashboard: (date, signal) =>
    api.get('/dashboard', { params: date ? { date } : undefined, signal }).then((r) => r.data),
  recordIntake: intakeApi.record,
  getProfile: () => api.get('/me/profile').then((r) => r.data),
  getWeightSummary: () => dashboardMock.getWeightSummary(),
  getCoaching: () => dashboardMock.getCoaching(),
  checkCondition: (condition) => dashboardMock.checkCondition(condition),
}
