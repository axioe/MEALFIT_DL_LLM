import { Fragment, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { getErrorMessage } from '@/api/client'
import { PoseAnalysisPanel } from '@/components/workout/pose/PoseAnalysisPanel'
import { ExercisePickerPanel } from '@/components/workout/ExercisePickerPanel'
import { BodyMuscleMap } from '@/components/workout/BodyMuscleMap'
import { useExerciseMuscles } from '@/hooks/useExerciseMuscles'
import { useWorkoutWeek } from '@/hooks/useWorkoutWeek'
import { today, formatKoreanDate } from '@/lib/date'
import { WORKOUT_LOG_STATUS } from '@/lib/enums'
import { FOCUS_ADJUST_OPTIONS, buildLogBody, initialWorkoutLogForm, routineDayKey, canRemoveExercise, clampDoneSets, deriveLogStatus, exerciseChecklist, exerciseDoseText, exerciseProgressText, highlightedMuscles, muscleSummary, muscleTargetCodes, phaseOfField, sessionExerciseIndex, needsNewRoutine, sessionFocusLabel, sessionMinuteOptions, dayChipNote, emptyDayText, firstWeekNotice } from '@/models/workout'

const statusLabels = { COMPLETED: '완료', PARTIAL: '일부 수행', SKIPPED: '건너뜀' }

function RoutineDay({ day, routine, now, routineId, saved, canRecord, canSwap, busy, run }) {
  const [prompt, setPrompt] = useState('')
  const [started, setStarted] = useState(false)
  const [minutes, setMinutes] = useState(() => initialWorkoutLogForm(day, saved).minutes)
  // [운동기록] 운동별 실제 세트 수. 상태(완료·일부 수행·건너뜀)는 이 값으로 정해진다
  const [rows, setRows] = useState([])
  // [운동교체] 지금 바꾸기 창을 연 운동의 세션 index (없으면 null)
  const [swapping, setSwapping] = useState(null)
  // [운동삭제] 빼기 확인을 띄운 운동의 세션 index (없으면 null)
  const [removing, setRemoving] = useState(null)
  // [운동추가] 운동 고르기 창을 연 칸(warmUp 등, 없으면 null)
  const [adding, setAdding] = useState(null)
  // [운동근육] 근육 그림에 칠할 운동 코드 (없으면 본운동 전체)
  const [muscleCode, setMuscleCode] = useState(null)
  const muscles = useExerciseMuscles()
  // 그림 색칠은 픽셀을 다시 계산하므로 운동·선택이 바뀔 때만 새로 만든다
  const highlight = useMemo(() => highlightedMuscles(muscles.data, muscleTargetCodes(day, muscleCode)), [muscles.data, day, muscleCode])
  const muscleText = muscleSummary(highlight)
  const muscleRow = [...(day.warmUp ?? []), ...(day.exercises ?? []), ...(day.coolDown ?? [])].find(row => row.code === muscleCode)
  const blocked = Boolean(day.startBlocked)
  const formStatus = deriveLogStatus(rows)
  function adjust(value) { return run({ action: 'adjust', routineId, date: day.date, prompt: value }) }
  const swappable = canSwap && !blocked && !started
  async function swapTo(index, currentCode, alt) {
    const ok = await run({ action: 'swap', routineId, date: day.date, body: { index, currentCode, newCode: alt.code } })
    if (ok) setSwapping(null)
  }
  async function addTo(field, alt) {
    const ok = await run({ action: 'add', routineId, date: day.date, body: { phase: phaseOfField(field), code: alt.code } })
    if (ok) setAdding(null)
  }
  function openOnly(kind, value) {
    setSwapping(kind === 'swap' ? value : null)
    setRemoving(kind === 'remove' ? value : null)
    setAdding(kind === 'add' ? value : null)
  }
  async function removeAt(index, currentCode) {
    const ok = await run({ action: 'remove', routineId, date: day.date, index, currentCode })
    if (ok) setRemoving(null)
  }
  function startRecord() {
    openOnly(null)
    const next = exerciseChecklist(day, saved?.exerciseResults)
    setRows(blocked ? next.map(row => ({ ...row, doneSets: 0 })) : next)
    // 저장된 기록이 있으면 그 시간으로 다시 맞춘다 (닫았다 다시 열 때 이전 입력이 남지 않게)
    setMinutes(initialWorkoutLogForm(day, saved).minutes)
    setStarted(true)
  }
  function setDone(key, value) { setRows(current => current.map(row => row.key === key ? { ...row, doneSets: clampDoneSets(value, row.plannedSets) } : row)) }
  function setAll(full) { setRows(current => current.map(row => ({ ...row, doneSets: full ? row.plannedSets : 0 }))) }
  async function record(event) {
    event.preventDefault()
    const ok = await run({ action: 'log', body: buildLogBody(day.sessionId, rows, minutes) })
    if (ok) setStarted(false)
  }
  if (!day.sessionId || day.isRestDay) { const empty = emptyDayText(routine, day, now); return <section className="card mf-stack"><h2 className="mf-section-title">{empty.title}</h2><p>{empty.description}</p></section> }
  return <div className="mf-two">
    <section className="card mf-stack"><span className="mf-status">{formatKoreanDate(day.date)} · {sessionFocusLabel(day.focusArea)}</span><h2 className="mf-title">{day.title}</h2>
      <div className="flex flex-wrap gap-2" aria-label="운동 시간 변경">{sessionMinuteOptions(day.durationMinutes).map(n => <button key={n} className="mf-chip" aria-pressed={day.durationMinutes === n} disabled={busy || blocked || started} onClick={() => { if (day.durationMinutes !== n) adjust(n + '분으로 변경') }}>{n}분</button>)}</div>
      <div className="mf-stack">{[['준비 운동', 'warmUp'], ['본운동', 'exercises'], ['마무리', 'coolDown']].map(([label, field]) => <section key={label}><div className="flex items-center justify-between gap-2"><h3 className="mf-label">{label}</h3>{swappable && <button type="button" className="mf-chip" aria-expanded={adding === field} aria-label={label + '에 운동 추가'} disabled={busy} onClick={() => openOnly('add', adding === field ? null : field)}>+ 운동 추가</button>}</div>
        {swappable && adding === field && <ExercisePickerPanel routineId={routineId} date={day.date} target={{ kind: 'add', phase: phaseOfField(field) }} title={label + '에 넣을 운동'} actionLabel="넣기" busy={busy} onPick={alt => addTo(field, alt)} onClose={() => setAdding(null)} />}
        {day[field]?.length ? <ul className="mf-list">{day[field].map((row, i) => { const index = sessionExerciseIndex(day, field, i); return <Fragment key={row.code + '-' + i}>
          <li><button type="button" className="text-left font-bold underline-offset-4 hover:underline" aria-pressed={muscleCode === row.code} title="자극 부위 보기" onClick={() => setMuscleCode(muscleCode === row.code ? null : row.code)}>{row.name}{muscleCode === row.code && <span className="ml-1 text-xs font-normal text-orange-600">부위 표시 중</span>}</button><span className="flex items-center gap-2 text-sm">{exerciseDoseText(row)}{swappable && <button type="button" className="mf-chip" aria-expanded={swapping === index} aria-label={row.name + ' 다른 운동으로 바꾸기'} disabled={busy} onClick={() => openOnly('swap', swapping === index ? null : index)}>바꾸기</button>}{swappable && <button type="button" className="mf-chip" aria-label={row.name + ' 오늘 운동에서 빼기'} title={canRemoveExercise(day, field) ? undefined : '본운동은 하나 이상 남아야 해요'} disabled={busy || !canRemoveExercise(day, field)} onClick={() => openOnly('remove', index)}>빼기</button>}</span></li>
          {swappable && removing === index && <li className="flex-wrap bg-rose-50 px-3" role="alert"><span className="text-rose-800"><b>{row.name}</b>을(를) 오늘 운동에서 뺄까요?</span><span className="flex gap-2"><button type="button" className="btn-secondary" disabled={busy} onClick={() => removeAt(index, row.code)}>빼기</button><button type="button" className="btn-secondary" disabled={busy} onClick={() => setRemoving(null)}>취소</button></span></li>}
          {swappable && swapping === index && <li className="block"><ExercisePickerPanel routineId={routineId} date={day.date} target={{ kind: 'swap', index }} title={row.name + ' 대신 할 운동'} actionLabel="이걸로 바꾸기" busy={busy} onPick={alt => swapTo(index, row.code, alt)} onClose={() => setSwapping(null)} /></li>}
        </Fragment> })}</ul> : <p className="text-sm">등록된 동작이 없어요.</p>}</section>)}</div>
      {swappable && <p className="text-xs text-gray-500">운동을 시작하기 전에 운동을 넣거나 바꾸거나 뺄 수 있어요. 기록한 뒤에는 바꿀 수 없어요.</p>}
      {day.adjustNote && <p className="mf-note">{day.adjustNote}</p>}
      {blocked && <p role="status" className="mf-status warn">이 세션의 운동 시작이 제한됐어요.</p>}
      {saved?.status && <p className="mf-status">기록 · {statusLabels[saved.status]}{saved.actualMinutes > 0 && ' · ' + saved.actualMinutes + '분'}{saved.exerciseResults?.length > 0 && ' · ' + exerciseProgressText(saved.exerciseResults)}</p>}
      {!started ? <button className="btn-primary justify-self-start" disabled={busy || !canRecord || (blocked && saved?.status === 'SKIPPED')} onClick={startRecord}>{!canRecord ? '해당 날짜에 기록 가능' : saved?.status ? '운동 기록 수정' : blocked ? '건너뜀 기록' : '운동 시작'}</button> :
      <form className="mf-stack rounded-xl border border-emerald-100 bg-emerald-50 px-4 py-3 text-sm text-emerald-900" onSubmit={record}>
        <div className="flex flex-wrap gap-2"><button type="button" className="btn-secondary" disabled={busy || blocked} onClick={() => setAll(true)}>전부 완료</button><button type="button" className="btn-secondary" disabled={busy} onClick={() => setAll(false)}>오늘 운동 안 함</button></div>
        <ul className="mf-list" aria-label="운동별 수행 기록">{rows.map(row => <li key={row.key}>
          <label className="flex min-h-11 items-center gap-2"><input type="checkbox" className="h-5 w-5" checked={row.doneSets >= row.plannedSets} disabled={busy || blocked} onChange={e => setDone(row.key, e.target.checked ? row.plannedSets : 0)} /><span><b>{row.name}</b> <span className="text-xs text-gray-500">{row.phaseLabel}</span></span></label>
          <span className="flex items-center gap-1"><button type="button" className="mf-chip" aria-label={row.name + ' 한 세트 빼기'} disabled={busy || blocked || row.doneSets <= 0} onClick={() => setDone(row.key, row.doneSets - 1)}>−</button><span className="min-w-14 text-center text-sm">{row.doneSets}/{row.plannedSets}세트</span><button type="button" className="mf-chip" aria-label={row.name + ' 한 세트 더하기'} disabled={busy || blocked || row.doneSets >= row.plannedSets} onClick={() => setDone(row.key, row.doneSets + 1)}>+</button></span>
        </li>)}</ul>
        <p className="mf-status" role="status">수행 상태 · {statusLabels[formStatus]}{rows.length > 0 && ' · ' + exerciseProgressText(rows)}</p>
        {formStatus !== WORKOUT_LOG_STATUS.SKIPPED && <label className="label">실제로 운동한 시간 (분)<input className="input mt-1" type="number" min="1" max="300" required value={minutes} onChange={e => setMinutes(e.target.value)} disabled={busy} /></label>}
        <button className="btn-primary" disabled={busy}>운동 기록 저장</button><button className="btn-secondary" type="button" disabled={busy} onClick={() => setStarted(false)}>닫기</button>
      </form>}
    </section><aside className="card mf-stack lg:sticky lg:top-4 lg:max-h-[calc(100dvh-2rem)] lg:self-start lg:overflow-y-auto"><h2 className="mf-section-title">운동 부위 조정</h2>
      <BodyMuscleMap highlight={highlight} />
      <div className="text-sm" aria-live="polite">
        <p className="font-semibold">{muscleRow ? muscleRow.name + ' 자극 부위' : '오늘 본운동 자극 부위'}{muscleRow && <button type="button" className="mf-text-link ml-2 text-xs" onClick={() => setMuscleCode(null)}>본운동 전체 보기</button>}</p>
        {muscles.isError ? <p className="text-xs text-gray-500">근육 정보를 불러오지 못했어요.</p> : <>
          {muscleText.primary && <p><span className="mr-1 inline-block h-3 w-3 rounded-sm bg-orange-600 align-middle" aria-hidden="true" />주요 · {muscleText.primary}</p>}
          {muscleText.secondary && <p><span className="mr-1 inline-block h-3 w-3 rounded-sm bg-orange-300 align-middle" aria-hidden="true" />보조 · {muscleText.secondary}</p>}
        </>}
        <p className="text-xs text-gray-500">운동 이름을 누르면 그 운동의 자극 부위를 보여 줘요. 참고용 표시예요.</p>
      </div>
      <p className="mf-copy">현재 부위 · {sessionFocusLabel(day.focusArea)}</p><div className="flex flex-wrap gap-2">{FOCUS_ADJUST_OPTIONS.map(option => <button className="mf-chip" key={option.focus} aria-pressed={day.focusArea === option.focus} disabled={busy || blocked || started} onClick={() => { if (day.focusArea !== option.focus) adjust(option.prompt) }}>{option.label}</button>)}</div>
      <details className="mf-options"><summary>문장으로 조정</summary><form onSubmit={e => { e.preventDefault(); if (prompt.trim()) adjust(prompt.trim()) }} className="mf-stack mt-3"><label className="label">바꾸고 싶은 점<input required maxLength={500} className="input mt-1" placeholder="오늘은 15분만 할래요" value={prompt} onChange={e => setPrompt(e.target.value)} /></label><button className="btn-secondary" disabled={!prompt.trim() || busy || blocked || started}>루틴에 반영</button></form></details>
      <Link className="mf-text-link" to="/mypage?tab=fitness">운동 조건 보기</Link>
    </aside>
  </div>
}

export function WorkoutPage() {
  const now = today()
  const [date, setDate] = useState(now)
  const [feedback, setFeedback] = useState('')
  const [failure, setFailure] = useState('')
  const lock = useRef(false)
  const { routine, summary, change } = useWorkoutWeek(now)
  const day = routine.data?.days?.find(item => item.date === date)
  const saved = day ? summary.data?.items?.find(row => row.sessionId === day.sessionId) : undefined
  async function run(input) {
    if (lock.current || change.isPending || routine.isFetching) return false
    lock.current = true; setFeedback(''); setFailure('')
    try {
      const result = await change.mutateAsync(input)
      const notes = result?.notices?.filter(Boolean).join(' ')
      setFeedback(notes || (input.action === 'make' ? '이번 주 루틴을 만들었어요.' : input.action === 'log' ? '운동 기록을 저장했어요.' : result.adjusted ? '운동을 조정했어요.' : result.adjustNote || '기존 루틴을 유지해요.'))
      return true
    } catch (error) { setFailure(getErrorMessage(error)); return false }
    finally { lock.current = false }
  }
  return <div className="mf-stack"><header className="mf-heading"><div><h1>오늘 운동</h1><p>요일별 루틴을 보고 오늘 가능한 시간과 부위를 고르세요.</p></div></header>
    {feedback && <p className="mf-note" role="status">{feedback}</p>}{failure && <p className="card" role="alert">{failure}</p>}
    {routine.isPending ? <p className="card" role="status">이번 주 루틴을 확인하고 있어요.</p> : routine.isError ? <div className="card mf-stack" role="alert"><p>{getErrorMessage(routine.error)}</p><button className="btn-secondary justify-self-start" onClick={() => routine.refetch()}>다시 조회</button></div> :
      needsNewRoutine(routine.data, now) ? <div className="card mf-stack"><h2 className="mf-section-title">이번 주 루틴을 만들어 볼까요?</h2><p>{routine.data?.routineId ? '지난 루틴 기간이 끝났어요. ' : ''}내 설정에 등록한 운동 조건을 반영해요.</p><div className="flex gap-2"><button className="btn-primary" disabled={change.isPending || routine.isFetching} onClick={() => run({ action: 'make' })}>이번 주 루틴 만들기</button><Link className="btn-secondary" to="/mypage">내 설정</Link></div></div> :
      <><div className="flex flex-wrap gap-2" aria-label="요일별 루틴">{routine.data.days.map(item => <button className="mf-chip" key={item.date} aria-pressed={date === item.date} disabled={change.isPending} onClick={() => { setDate(item.date); setFeedback(''); setFailure('') }}>{formatKoreanDate(item.date)}{dayChipNote(routine.data, item) && <span className="ml-1 text-xs font-normal text-gray-500">{dayChipNote(routine.data, item)}</span>}</button>)}</div>
        {firstWeekNotice(routine.data) && <p className="mf-note" role="status">{firstWeekNotice(routine.data)}</p>}
        {routine.data.notices?.map(note => <p key={note} className="mf-note">{note}</p>)}
        {day && <RoutineDay key={routineDayKey(day, saved)} day={day} routine={routine.data} now={now} routineId={routine.data.routineId} saved={saved} canRecord={day.date <= now && summary.isSuccess}
          canSwap={day.date >= now && summary.isSuccess && !saved?.status}
          busy={change.isPending || routine.isFetching || summary.isFetching} run={run} />}
        {summary.isError && <div className="mf-note" role="alert">운동 기록을 확인하지 못했어요.<button className="btn-secondary" onClick={() => summary.refetch()}>기록 다시 조회</button></div>}
        {summary.isSuccess && <p className="text-sm text-gray-600">이번 주 · 완료 {summary.data.completedCount}회 / 예정 {summary.data.plannedSessions}회 · 총 {summary.data.totalActualMinutes}분</p>}
        {routine.data.disclaimer && <p className="text-xs text-gray-600">{routine.data.disclaimer}</p>}</>}
    {/* [자세판별] 영상은 이 기기에서만 처리한다. 서버 쪽이 꺼져 있으면 패널이 '준비 중'을 보여 준다 (MEALFIT-120) */}
    <PoseAnalysisPanel />
  </div>
}
