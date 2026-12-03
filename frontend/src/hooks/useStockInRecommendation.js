import { useEffect, useRef, useState } from 'react'
import { inventoryApi } from '@/api/inventory'
import { useSessionMutation } from '@/hooks/useSessionMutation'
import { recommendationAvailable, recommendationKey, stockInPreviewBody } from '@/models/stockInRecommendation'

// 입력 변경을 모아 자동 조회하고 늦게 도착한 이전 조건의 응답을 무시함.
export function useStockInRecommendation(form) {
  const mutation = useSessionMutation({ mutationFn: inventoryApi.predictExpiry, retry: false })
  const mutate = mutation.mutateAsync
  const send = useRef(mutate)
  useEffect(() => { send.current = mutate }, [mutate])
  const key = recommendationKey(form)
  const [answer, setAnswer] = useState(null)
  const [choice, setChoice] = useState(null)
  useEffect(() => {
    let cancelled = false
    const [ingredientName, storageLocation, stockedOn] = JSON.parse(key)
    const body = stockInPreviewBody({ ingredientName, storageLocation, stockedOn })
    if (!body) return
    const timer = setTimeout(() => {
      send.current(body).then(result => {
        if (!cancelled) setAnswer({ key, result })
      }).catch(() => {
        if (!cancelled) setAnswer({ key, result: null })
      })
    }, 300)
    return () => { clearTimeout(timer); cancelled = true }
  }, [key])
  const result = answer?.key === key ? answer.result : null
  const available = recommendationAvailable(result)
  const mode = form.expiryDate ? 'manual' : choice?.key === key ? choice.mode : available ? 'recommended' : 'manual'
  return { result, available, mode, select: mode => setChoice({ key, mode }),
    loading: Boolean(stockInPreviewBody(form)) && answer?.key !== key }
}
