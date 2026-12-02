import test from 'node:test'
import assert from 'node:assert/strict'
import { recommendationKey, stockInPreviewBody, stockInExpiryBody } from '../src/models/stockInRecommendation.js'

test('입고일이 없으면 오늘로 대체하지 않고 조회하지 않음', () => {
  assert.equal(stockInPreviewBody({ ingredientName: '달걀', storageLocation: 'FRIDGE' }), null)
  assert.deepEqual(stockInPreviewBody({ ingredientName: ' 달걀 ', storageLocation: 'FRIDGE', stockedOn: '2026-12-02' }),
    { ingredientName: '달걀', storageLocation: 'FRIDGE', stockedOn: '2026-12-02' })
})
test('식재료·보관 방법·입고일만 변경해도 이전 응답을 버림', () => {
  const form = { ingredientName: '달걀', storageLocation: 'FRIDGE', stockedOn: '2026-12-02' }
  for (const change of [{ ingredientName: '닭가슴살' }, { storageLocation: 'FREEZER' }, { stockedOn: '2026-12-01' }])
    assert.notEqual(recommendationKey(form), recommendationKey({ ...form, ...change }))
  assert.equal(recommendationKey(form), recommendationKey({ ...form, quantity: '2' }))
})
test('직접 기한을 유지하고 권장 수락은 최종 저장에 서명만 전송', () => {
  const result = { predictable: true, requiresConfirmation: true, source: 'RULE_BASED', referenceVersion: 'v1',
    recommendedMinDays: 21, recommendedMaxDays: 35, recommendedDate: '2026-12-23', sourceReferences: [{}], proposalToken: 'signed' }
  assert.deepEqual(stockInExpiryBody('manual', result, '2026-12-15'), { expiryDate: '2026-12-15' })
  assert.deepEqual(stockInExpiryBody('recommended', result, ''), { acceptedExpiryProposalToken: 'signed' })
  assert.deepEqual(stockInExpiryBody('manual', null, ''), {})
  assert.throws(() => stockInExpiryBody('recommended', null, ''), /직접 입력/)
})
