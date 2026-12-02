// 사용자 입력 기한이 없는 활성 로트만 제안 대상으로 표시함.
export function canRequestExpiry(lot) {
  return lot.status === 'ACTIVE' && !lot.expiryDate
}

// 통계적 분위수가 아닌 출처 기반 기간·서명이 모두 있는 제안만 수락함.
export function canAcceptExpiry(result) {
  return result?.predictable === true && result.requiresConfirmation === true
    && result.source === 'RULE_BASED' && typeof result.referenceVersion === 'string'
    && result.referenceVersion.length > 0
    && typeof result.proposalToken === 'string' && result.proposalToken.length > 0
    && Number.isInteger(result.recommendedMinDays) && Number.isInteger(result.recommendedMaxDays)
    && result.recommendedMinDays > 0 && result.recommendedMinDays <= result.recommendedMaxDays
    && /^\d{4}-\d{2}-\d{2}$/.test(result.recommendedDate ?? '')
    && Array.isArray(result.sourceReferences) && result.sourceReferences.length > 0
}

// 온도와 연속 보관 조건을 사용자가 직접 확인한 경우에만 전송함.
export function storageRuleContext(form) {
  if (!form.foodState || form.storageTemperatureC === '' || !Number.isFinite(Number(form.storageTemperatureC)))
    throw new Error('식품 상태와 실제 보관 온도를 확인해 주세요.')
  if (!form.continuousStorageConfirmed || !form.storageStartConfirmed)
    throw new Error('입고일의 의미와 연속 보관 조건을 확인해 주세요.')
  return { foodState: form.foodState, storageTemperatureC: Number(form.storageTemperatureC),
    continuousStorageConfirmed: true, storageStartConfirmed: true }
}

// 기존 수정 폼에서 명시적으로 바뀐 조건만 전송함.
export function expiryMetadataChanges(form, lot) {
  const body = {}
  if (form.stockedOn && form.stockedOn !== lot.stockedOn) body.stockedOn = form.stockedOn
  if (['true', 'false'].includes(form.opened) && (lot.isOpened == null || form.opened !== String(lot.isOpened)))
    body.isOpened = form.opened === 'true'
  if (form.opened === 'true' && form.openedDate && form.openedDate !== lot.openedDate)
    body.openedDate = form.openedDate
  return body
}

// 사용자 입력 기한을 유지하면서 바뀐 보관 조건의 확인을 안내함.
export function needsUserExpiryReview(lot, changes) {
  return Boolean(lot.expiryDate) && ['storageLocation', 'stockedOn', 'isOpened', 'openedDate']
    .some(field => Object.hasOwn(changes, field))
}

// 입고일과 개봉 상태를 추정하지 않고 사용자가 확인한 값만 전송함.
export function expiryConditionBody(form) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(form.stockedOn ?? '') || !['true', 'false'].includes(form.opened))
    throw new Error('실제 입고일과 개봉 상태를 입력해 주세요.')
  if (form.opened === 'true' && !form.openedDate) throw new Error('개봉일을 입력해 주세요.')
  return { action: 'ADJUST', stockedOn: form.stockedOn, isOpened: form.opened === 'true',
    ...(form.opened === 'true' && { openedDate: form.openedDate }) }
}
