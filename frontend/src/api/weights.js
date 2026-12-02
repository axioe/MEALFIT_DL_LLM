import { api } from './client'

export const weightsApi = {
  list: (signal) => api.get('/me/weights', { signal }).then(response => response.data),
  save: ({ date, weight, memo }) => api.put('/me/weights/' + date, { weight, memo }),
  remove: (date) => api.delete('/me/weights/' + date),
}
