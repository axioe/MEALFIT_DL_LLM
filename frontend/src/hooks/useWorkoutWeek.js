import { useQuery, useQueryClient } from '@tanstack/react-query'
import { workoutApi } from '@/api/workout'
import { queryKeys } from '@/api/queryKeys'
import { useSessionMutation } from '@/hooks/useSessionMutation'

export function useWorkoutWeek(week) {
  const client = useQueryClient()
  const routine = useQuery({ queryKey: queryKeys.workout.current(week), queryFn: ({ signal }) => workoutApi.getCurrent(week, signal), retry: false })
  const summary = useQuery({ queryKey: queryKeys.workout.summary(week), queryFn: ({ signal }) => workoutApi.getWeeklySummary(week, signal), retry: false, enabled: Boolean(routine.data?.routineId) })
  const change = useSessionMutation({ retry: false, mutationFn: input => {
    if (input.action === 'make') return workoutApi.recommend({ startDate: week })
    if (input.action === 'add') return workoutApi.addExercise(input.routineId, input.date, input.body)
    if (input.action === 'remove') return workoutApi.removeExercise(input.routineId, input.date, input.index, input.currentCode)
    if (input.action === 'swap') return workoutApi.swapExercise(input.routineId, input.date, input.body)
    if (input.action === 'adjust') return workoutApi.adjustSession(input.routineId, input.date, input.prompt)
    return workoutApi.recordLog(input.body)
    // [대시보드] 운동 루틴 생성·조정·완료 기록 후 대시보드 오늘의 운동 요약도 함께 갱신한다 (QA-32)
  }, onSettled: () => Promise.all([
    client.invalidateQueries({ queryKey: queryKeys.workout.all }),
    client.invalidateQueries({ queryKey: queryKeys.dashboard.all }),
  ]) })
  return { routine, summary, change }
}
