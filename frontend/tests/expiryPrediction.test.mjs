import test from 'node:test'
import assert from 'node:assert/strict'
import { canRequestExpiry, canAcceptExpiry, expiryConditionBody, expiryMetadataChanges, needsUserExpiryReview, storageRuleContext } from '../src/models/expiryPrediction.js'

test('사용자 입력 기한과 비활성 재고는 제안에서 제외', () => {
  assert.equal(canRequestExpiry({ status: 'ACTIVE', expiryDate: '2026-12-01' }), false)
  assert.equal(canRequestExpiry({ status: 'DISPOSED' }), false)
  assert.equal(canRequestExpiry({ status: 'ACTIVE', predictedExpiryDate: '2020-01-01' }), true)
})
test('출처 기반 기간과 서명이 있는 제안만 수락', () => {
  const result = { predictable: true, requiresConfirmation: true, proposalToken: 'signed', source: 'RULE_BASED', referenceVersion: 'storage-rules-20261202-v2', recommendedMinDays: 1, recommendedMaxDays: 2, recommendedDate: '2026-12-03', sourceReferences: [{ publisher: 'USDA FSIS' }] }
  assert.equal(canAcceptExpiry(result), true)
  for (const extra of [{ recommendedMinDays: NaN }, { recommendedMaxDays: 0 }, { source: 'MLP_QUANTILE' }, { sourceReferences: [] }, { proposalToken: '' }, { requiresConfirmation: false }])
    assert.equal(canAcceptExpiry({ ...result, ...extra }), false)
  assert.equal(canAcceptExpiry(null), false)
})
test('기존 수정 폼은 확인하지 않은 조건을 추정하지 않음', () => {
  assert.deepEqual(expiryMetadataChanges({}, {}), {})
  assert.deepEqual(expiryMetadataChanges({ stockedOn: '', opened: '', openedDate: '' }, {}), {})
  const changes = expiryMetadataChanges({ stockedOn: '2026-12-01', opened: 'false' }, {})
  assert.deepEqual(changes, { stockedOn: '2026-12-01', isOpened: false })
  assert.equal(needsUserExpiryReview({ expiryDate: '2026-12-10' }, changes), true)
  assert.equal(needsUserExpiryReview({ expiryDate: '2026-12-10' }, { memo: '메모' }), false)
  assert.equal(needsUserExpiryReview({}, changes), false)
})
test('실제 입고일과 개봉 상태를 임의로 채우지 않음', () => {
  assert.throws(() => expiryConditionBody({}), /입고일/)
  assert.throws(() => expiryConditionBody({ stockedOn: '2026-12-01', opened: 'true' }), /개봉일/)
  assert.deepEqual(expiryConditionBody({ stockedOn: '2026-12-01', opened: 'false' }),
    { action: 'ADJUST', stockedOn: '2026-12-01', isOpened: false })
})

test('확인되지 않은 온도·연속 보관 조건을 추정하지 않음', () => {
  assert.throws(() => storageRuleContext({}), /식품 상태/)
  assert.throws(() => storageRuleContext({ foodState: 'RAW_FRESH', storageTemperatureC: 4 }), /연속 보관/)
  assert.deepEqual(storageRuleContext({ foodState: 'RAW_FRESH', storageTemperatureC: '4',
    continuousStorageConfirmed: true, storageStartConfirmed: true }), { foodState: 'RAW_FRESH',
    storageTemperatureC: 4, continuousStorageConfirmed: true, storageStartConfirmed: true })
})
