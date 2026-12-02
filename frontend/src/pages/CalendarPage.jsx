import { Link } from 'react-router-dom'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useCalendar } from '@/hooks/useCalendar'
import { useRecordIntake } from '@/hooks/useDashboard'
import { IntakeButtons } from '@/components/dashboard/IntakeButtons'
import { MEAL_PLAN_STATUS } from '@/lib/enums'
import { MealStatusBadge } from '@/components/common/StatusBadge'
import { today } from '@/lib/date'
import { MEAL_TYPE_LABEL } from '@/lib/labels'
import { WORKOUT_LOG_STATUS_LABEL } from '@/models/dashboard'
import { getErrorMessage } from '@/api/client'

export function CalendarPage() {
  const { selectedDate, setSelectedDate, monthTitle, dates, shift, dayMeals, dayWorkouts, query } = useCalendar()
  const intake = useRecordIntake()
  return <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
    <section className="card lg:col-span-2">
      <header className="mb-4 flex items-center justify-between">
        <h2 className="mf-section-title">{monthTitle}</h2>
        <div className="flex items-center gap-2">
          <button className="btn-secondary" aria-label="이전 달" onClick={() => shift(-1)}><ChevronLeft size={16}/></button>
          <button className="btn-secondary" onClick={() => setSelectedDate(today())}>오늘</button>
          <button className="btn-secondary" aria-label="다음 달" onClick={() => shift(1)}><ChevronRight size={16}/></button>
        </div>
      </header>
      <div className="grid grid-cols-7 gap-1 text-center">
        {['일','월','화','수','목','금','토'].map(label => <span key={label} className="text-xs font-bold text-gray-500">{label}</span>)}
        {dates.map(day => <button key={day.dateStr} aria-label={day.dateStr} aria-pressed={selectedDate === day.dateStr}
          onClick={() => setSelectedDate(day.dateStr)} className={`min-h-14 rounded-lg border p-1 text-left sm:min-h-20 ${day.dateStr === selectedDate ? 'border-emerald-600 bg-emerald-50' : 'border-gray-100'} ${day.isCurrentMonth ? '' : 'text-gray-400'}`}>
          <span className="block text-sm font-bold">{day.dayNum}</span>
          {day.mealCount > 0 && <span className="block text-xs text-emerald-700">식단 {day.mealCount}건</span>}
          {day.workoutCount > 0 && <span className="block text-xs text-teal-700">운동 {day.workoutCount}건</span>}
        </button>)}
      </div>
    </section>
    <section className="card space-y-4" aria-live="polite">
      <h2 className="mf-section-title">{selectedDate}</h2>
      {query.isPending ? <p role="status">기록을 불러오는 중입니다.</p> : query.isError ?
        <div role="alert">{getErrorMessage(query.error)} <button className="btn-secondary" onClick={() => query.refetch()}>다시 시도</button></div> :
        <>
          <h3 className="font-bold">식단·섭취</h3>
          {dayMeals.length === 0 && <p className="mf-copy">이 날짜에 등록된 식단이 없습니다.</p>}
          {dayMeals.map(meal => <div key={meal.id} className="space-y-2 rounded-xl border border-gray-200 p-3">
            <div className="flex justify-between text-sm"><span>{MEAL_TYPE_LABEL[meal.mealType]}</span><MealStatusBadge status={meal.status} intakeStatus={meal.intakeStatus}/></div>
            <Link className="font-bold text-emerald-700" to={`/recipes/${meal.recipeId}`}>{meal.recipeName}</Link>
            {meal.status === MEAL_PLAN_STATUS.CONFIRMED && selectedDate <= today() && <IntakeButtons meal={meal} recordIntake={intake} />}
            {intake.isError && intake.variables?.mealPlanId === meal.id && <p role="alert">{getErrorMessage(intake.error)}</p>}
          </div>)}
          <h3 className="font-bold">운동 기록</h3>
          {dayWorkouts.length === 0 && <p className="mf-copy">이 날짜에 저장된 운동 기록이 없습니다.</p>}
          {dayWorkouts.map(log => <p key={log.id} className="text-sm">{log.title} · {WORKOUT_LOG_STATUS_LABEL[log.status]} · {log.actualMinutes}분</p>)}
        </>}
    </section>
  </div>
}
