import { useQuery } from '@tanstack/react-query'
import { workoutApi } from '@/api/workout'
import { queryKeys } from '@/api/queryKeys'

/**
 * [운동교체·운동추가] 고를 수 있는 운동 후보. query가 있으면 이름으로 찾는다.
 * target: { kind: 'swap', index } 이면 index번째 운동 대신 넣을 후보, { kind: 'add', phase } 이면 그 칸에 넣을 후보.
 */
export function useExerciseCandidates({ routineId, date, target, query }) {
  const swap = target?.kind === 'swap'
  return useQuery({
    queryKey: swap
      ? queryKeys.workout.alternatives(routineId, date, target.index, query)
      : queryKeys.workout.additions(routineId, date, target?.phase, query),
    queryFn: ({ signal }) => swap
      ? workoutApi.getAlternatives(routineId, date, target.index, query, signal)
      : workoutApi.getAdditions(routineId, date, target.phase, query, signal),
    enabled: routineId != null && (swap ? target.index >= 0 : Boolean(target?.phase)),
    retry: false,
  })
}
