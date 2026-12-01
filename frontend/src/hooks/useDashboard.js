import { useInventory } from '@/hooks/useInventory'
import { useSessionMutation } from '@/hooks/useSessionMutation'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { dashboardApi } from '@/api/dashboard'
import { queryKeys } from '@/api/queryKeys'

// [대시보드] GET /api/v1/dashboard 실데이터 집계 API를 단일 소스로 조회한다 (DOM-06, QA-22·32).
export function useDashboard(date) {
  const summary = useQuery({
    queryKey: queryKeys.dashboard.byDate(date),
    queryFn: ({ signal }) => dashboardApi.getDashboard(date, signal),
    staleTime: 0,
    refetchOnMount: 'always',
    retry: false,
  })
  // 상단 오늘 저녁 배너(HomeDinner)의 레시피 재료 충족 여부 비교와 첫 방문 판별에 냉장고 그룹이 필요하다.
  const fridge = useInventory()
  const shared = {
    isPending: summary.isPending,
    isError: summary.isError,
    error: summary.error,
    refetch: () => summary.refetch(),
  }

  return {
    summary,
    fridge,
    meals: { ...shared, data: summary.data && { meals: summary.data.meals ?? [] } },
    inventory: { ...shared, data: summary.data && { expiringLots: summary.data.expiringLots ?? [] } },
    shopping: { ...shared, data: summary.data && { shortages: summary.data.shortages ?? [] } },
    workout: { ...shared, data: summary.data?.workout ?? null },
  }
}

export function useRecordIntake() {
  const queryClient = useQueryClient()
  return useSessionMutation({
    mutationFn: dashboardApi.recordIntake,
    retry: false,
    onSuccess: () => Promise.all([
      queryClient.invalidateQueries({ queryKey: queryKeys.dashboard.all }),
      queryClient.invalidateQueries({ queryKey: queryKeys.intake.all }),
    ]),
  })
}

export function useProfileSummary() {
  return useQuery({ queryKey: queryKeys.dashboard.profile, queryFn: dashboardApi.getProfile })
}

export function useWeightSummary() {
  return useQuery({ queryKey: queryKeys.dashboard.weight, queryFn: dashboardApi.getWeightSummary })
}

export function useCoaching() {
  return useQuery({ queryKey: queryKeys.dashboard.coaching, queryFn: dashboardApi.getCoaching })
}

export function useCheckCondition() {
  const queryClient = useQueryClient()
  return useSessionMutation({
    mutationFn: dashboardApi.checkCondition,
    retry: false,
    onSuccess: (coaching) => queryClient.setQueryData(queryKeys.dashboard.coaching, coaching),
  })
}
