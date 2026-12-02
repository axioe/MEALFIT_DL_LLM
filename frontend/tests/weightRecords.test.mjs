import assert from 'node:assert/strict'
import test from 'node:test'
import { buildWeightChart, CHART } from '../src/models/weightChart.js'

test('목표 체중이 없어도 측정값으로만 그래프 범위를 정한다', () => {
  const chart = buildWeightChart([{ date: '2026-12-01', weight: 72 }], null)
  assert.equal(chart.targetLineY, null)
  assert.equal(chart.getY(72), CHART.height / 2)
  assert.equal(buildWeightChart([], null).polylinePoints, '')
})
