import { useQuery } from '@tanstack/react-query'
import { workoutApi } from '@/api/workout'
import { queryKeys } from '@/api/queryKeys'

/** [운동근육] 운동별 자극 근육 목록. 운동 목록(카탈로그)이 바뀔 때만 달라지므로 한 번 받아 계속 쓴다. */
export function useExerciseMuscles() {
  return useQuery({
    queryKey: queryKeys.workout.muscles,
    queryFn: ({ signal }) => workoutApi.getMuscles(signal),
    staleTime: Infinity,
    retry: false,
  })
}
