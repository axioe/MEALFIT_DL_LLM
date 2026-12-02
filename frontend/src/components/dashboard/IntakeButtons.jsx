import { CircleCheck, SkipForward } from 'lucide-react'
import { INTAKE_STATUS } from '@/lib/enums'
import { INTAKE_STATUS_LABEL, MEAL_TYPE_LABEL } from '@/lib/labels'

export function IntakeButtons({ meal, recordIntake }) {
  const isSaving = recordIntake.isPending && recordIntake.variables?.mealPlanId === meal.id
  const options = [
    { status: INTAKE_STATUS.EATEN, icon: CircleCheck, selected: 'border-emerald-500 bg-emerald-50 text-emerald-800' },
    { status: INTAKE_STATUS.SKIPPED, icon: SkipForward, selected: 'border-gray-400 bg-gray-100 text-gray-700' },
  ]

  return (
    <div role="group" aria-label={`${MEAL_TYPE_LABEL[meal.mealType]} 섭취 기록`} className="grid grid-cols-2 gap-2">
      {options.map(({ status, icon: Icon, selected }) => {
        const isSelected = meal.intakeStatus === status
        return (
          <button
            key={status}
            type="button"
            aria-pressed={isSelected}
            disabled={isSaving || isSelected}
            onClick={() => recordIntake.mutate({ mealPlanId: meal.id, intakeStatus: status })}
            className={`flex min-h-11 cursor-pointer items-center justify-center gap-1 rounded-xl border-2 px-2 text-xs font-semibold transition disabled:cursor-default ${
              isSelected ? selected : 'border-gray-200 bg-white text-gray-600 hover:border-gray-300'
            }`}
          >
            <Icon aria-hidden="true" className="h-4 w-4" />
            {isSaving && recordIntake.variables?.intakeStatus === status ? '저장 중...' : INTAKE_STATUS_LABEL[status]}
          </button>
        )
      })}
    </div>
  )
}
