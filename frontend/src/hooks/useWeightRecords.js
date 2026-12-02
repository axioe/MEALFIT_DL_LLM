import { useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { today } from '@/lib/date'
import { weightsApi } from '@/api/weights'
import { queryKeys } from '@/api/queryKeys'
import { useAuthStore } from '@/stores/authStore'
import { useProfileDetails } from './useProfile'
import { useSessionMutation } from './useSessionMutation'

export function useWeightRecords() {
  const userId = useAuthStore(state => state.user?.id)
  const profile = useProfileDetails()
  const records = useQuery({
    queryKey: queryKeys.weights.byUser(userId),
    queryFn: ({ signal }) => weightsApi.list(signal),
    enabled: Boolean(userId),
    staleTime: 0,
  })
  const entries = records.data ?? []
  const latest = entries.at(-1)
  return {
    entries, currentKg: latest?.weight ?? profile.data?.body?.currentWeight ?? null,
    targetKg: profile.data?.body?.targetWeight ?? null,
    isPending: records.isPending || profile.isPending, error: records.error ?? profile.error,
    refetch: () => Promise.all([records.refetch(), profile.refetch()]),
  }
}

export function useWeightEditor(currentWeight) {
  const userId = useAuthStore(state => state.user?.id)
  const client = useQueryClient()
  const refresh = () => client.invalidateQueries({ queryKey: queryKeys.weights.byUser(userId) })
  const save = useSessionMutation({ mutationFn: weightsApi.save, onSuccess: refresh })
  const remove = useSessionMutation({ mutationFn: weightsApi.remove, onSuccess: refresh })
  const entryDialog = useRef(null)
  const [inputDate, setInputDate] = useState(today)
  const [editing, setEditing] = useState(false)
  const [inputWeight, setInputWeight] = useState('')
  const [inputMemo, setInputMemo] = useState('')

  function openEntry(record) {
    save.reset()
    setEditing(Boolean(record))
    setInputDate(record?.date ?? today())
    setInputWeight(record?.weight ?? currentWeight ?? '')
    setInputMemo(record?.memo ?? '')
    entryDialog.current.showModal()
  }

  function submit(event) {
    event.preventDefault()
    save.mutate({ date: inputDate, weight: Number(inputWeight), memo: inputMemo }, {
      onSuccess: () => entryDialog.current?.close(),
    })
  }

  function deleteEntry(date) {
    if (window.confirm(date + ' 체중 기록을 삭제할까요?')) remove.mutate(date)
  }

  return {
    save, remove, entryDialog, editing, openEntry, submit, deleteEntry,
    inputDate, setInputDate, inputWeight, setInputWeight, inputMemo, setInputMemo,
  }
}
