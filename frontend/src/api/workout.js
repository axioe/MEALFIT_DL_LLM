import { api } from '@/api/client'

// [문장조정] 운동 루틴 추천·조회·문장 키워드 해석 조정 API (FR-WORK-01·02)
export const workoutApi = {
  recommend: (body = {}) =>
    api.post('/workout-routines/recommend', body).then((r) => r.data),
  getCurrent: (week, signal) =>
    api.get('/workout-routines/current', { params: week ? { week } : undefined, signal }).then((r) => r.data),
  adjustSession: (routineId, sessionDate, prompt) =>
    api.patch(`/workout-routines/${routineId}/sessions/${sessionDate}`, { prompt }).then((r) => r.data),
  // [운동교체] 시작 전 운동 한 개 바꾸기: 후보 조회(같은 단계·서버 검증 통과분, q로 이름 검색)와 교체
  getAlternatives: (routineId, sessionDate, index, q, signal) =>
    api.get(`/workout-routines/${routineId}/sessions/${sessionDate}/exercises/${index}/alternatives`, { params: q ? { q } : undefined, signal }).then((r) => r.data),
  swapExercise: (routineId, sessionDate, body) =>
    api.post(`/workout-routines/${routineId}/sessions/${sessionDate}/exercise-swaps`, body).then((r) => r.data),
  // [운동근육] 운동별 자극 근육 전체 (그림 색칠용, 참고)
  getMuscles: (signal) =>
    api.get('/workout-exercises/muscles', { signal }).then((r) => r.data),
  // [운동추가] 시작 전 운동 넣기: phase 칸 후보 조회(서버 검증 통과분, q로 이름 검색)와 넣기
  getAdditions: (routineId, sessionDate, phase, q, signal) =>
    api.get(`/workout-routines/${routineId}/sessions/${sessionDate}/exercises/additions`, { params: q ? { phase, q } : { phase }, signal }).then((r) => r.data),
  addExercise: (routineId, sessionDate, body) =>
    api.post(`/workout-routines/${routineId}/sessions/${sessionDate}/exercises`, body).then((r) => r.data),
  // [운동삭제] 시작 전 운동 한 개 빼기 (currentCode: 화면이 본 그 자리 운동 코드)
  removeExercise: (routineId, sessionDate, index, currentCode) =>
    api.delete(`/workout-routines/${routineId}/sessions/${sessionDate}/exercises/${index}`, { params: { currentCode } }).then((r) => r.data),
  // [운동기록] 운동 완료 기록 저장·정정, 기간 조회, 주간 현황 집계 (FR-WORK-03·04)
  recordLog: (body) =>
    api.post('/workout-logs', body).then((r) => r.data),
  getLogs: (params, signal) =>
    api.get('/workout-logs', { params, signal }).then((r) => r.data),
  getWeeklySummary: (week, signal) =>
    api.get('/workout-logs/summary', { params: week ? { week } : undefined, signal }).then((r) => r.data),
}
