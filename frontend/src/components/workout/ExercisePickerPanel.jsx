import { useState } from 'react'
import { getErrorMessage } from '@/api/client'
import { useExerciseCandidates } from '@/hooks/useExerciseCandidates'
import { alternativeDetailText, paginate } from '@/models/workout'

/**
 * [운동교체·운동추가] 운동 고르기 창. 서버가 안전 기준(장비·부상·강도·시간)을 통과한 후보만 주고, 5개씩 페이지로 나눈다.
 * 이름 검색은 운동 사전 안에서만 한다 (자유 입력은 안전 검사를 할 수 없어 받지 않는다).
 */
export function ExercisePickerPanel({ routineId, date, target, title, actionLabel, busy, onPick, onClose }) {
  const [text, setText] = useState('')
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(1)
  const candidates = useExerciseCandidates({ routineId, date, target, query })
  const paged = paginate(candidates.data, page)
  return <div className="mf-stack rounded-xl border border-gray-200 bg-white p-3" role="region" aria-label={title}>
    <p className="text-sm font-semibold">{title}</p>
    <form className="flex flex-wrap gap-2" onSubmit={e => { e.preventDefault(); setQuery(text.trim()); setPage(1) }}>
      <input className="input min-w-0 flex-1" aria-label="운동 이름 검색" placeholder="운동 이름 검색 (예: 스쿼트)" maxLength={50} value={text} onChange={e => setText(e.target.value)} />
      <button type="submit" className="btn-secondary">검색</button>
      <button type="button" className="btn-secondary" onClick={onClose}>닫기</button>
    </form>
    {candidates.isPending ? <p className="text-sm" role="status">고를 수 있는 운동을 찾고 있어요.</p>
      : candidates.isError ? <p className="text-sm text-rose-700" role="alert">{getErrorMessage(candidates.error)}</p>
      : candidates.data.length === 0 ? <p className="text-sm">{query ? `'${query}'(으)로 찾은 운동 중 넣을 수 있는 운동이 없어요.` : '안전 기준과 오늘 운동 시간 안에서 넣을 수 있는 운동이 없어요.'}</p>
      : <>
        <ul className="mf-list" aria-label={`고를 수 있는 운동 (${paged.page}/${paged.totalPages}쪽)`}>{paged.items.map(alt => <li key={alt.code}>
          <span><b>{alt.name}</b><span className="block text-xs text-gray-500">{alternativeDetailText(alt)}</span></span>
          <button type="button" className="btn-secondary shrink-0" disabled={busy} onClick={() => onPick(alt)}>{actionLabel}</button>
        </li>)}</ul>
        {paged.totalPages > 1 && <nav className="flex flex-wrap items-center justify-center gap-1" aria-label="후보 페이지">
          <button type="button" className="mf-chip" disabled={paged.page <= 1} onClick={() => setPage(paged.page - 1)}>이전</button>
          {Array.from({ length: paged.totalPages }, (_, i) => i + 1).map(n => <button type="button" key={n} className="mf-chip" aria-pressed={n === paged.page} aria-label={n + '쪽'} onClick={() => setPage(n)}>{n}</button>)}
          <button type="button" className="mf-chip" disabled={paged.page >= paged.totalPages} onClick={() => setPage(paged.page + 1)}>다음</button>
        </nav>}
      </>}
    <p className="text-xs text-gray-500">가진 장비·불편한 부위·강도·오늘 운동 시간을 넘지 않는 운동만 보여요.</p>
  </div>
}
