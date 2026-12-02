import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { dashboardApi } from '@/api/dashboard'
import { queryKeys } from '@/api/queryKeys'
import { useAuthStore } from '@/stores/authStore'
import { buildMonthGrid, shiftMonth } from '@/models/calendar'
import { today, toLocalDateString } from '@/lib/date'

export function useCalendar() {
  const [selectedDate, setSelectedDate] = useState(today)
  const [year, month] = selectedDate.split('-').map(Number)
  const currentMonth = new Date(year, month - 1, 1)
  const days = buildMonthGrid(currentMonth)
  const from = days[0].dateStr
  const to = days.at(-1).dateStr
  const userId = useAuthStore(state => state.user?.id)
  const query = useQuery({
    queryKey: queryKeys.dashboard.calendar(userId, from, to),
    queryFn: ({ signal }) => dashboardApi.getCalendar(from, to, signal),
    enabled: Boolean(userId),
    staleTime: 0,
  })
  const meals = query.data?.meals ?? []
  const workouts = query.data?.workouts ?? []
  return {
    selectedDate, setSelectedDate, monthTitle: `${year}년 ${month}월`, query,
    shift: delta => setSelectedDate(toLocalDateString(shiftMonth(currentMonth, delta))),
    dayMeals: meals.filter(meal => meal.date === selectedDate),
    dayWorkouts: workouts.filter(log => log.workoutDate === selectedDate),
    dates: days.map(day => ({
      ...day, mealCount: meals.filter(meal => meal.date === day.dateStr).length,
      workoutCount: workouts.filter(log => log.workoutDate === day.dateStr).length,
    })),
  }
}
