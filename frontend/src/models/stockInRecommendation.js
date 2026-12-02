import { canAcceptExpiry } from './expiryPrediction.js'

// 식재료·보관 방법·입고일 변경 시 이전 제안을 사용하지 못하게 구분함.
export function recommendationKey(form) {
  return JSON.stringify([form.ingredientName.trim(), form.storageLocation, form.stockedOn || ''])
}

// 실제 입고일이 없으면 조회하지 않으며 오늘로 보정하지 않음.
export function stockInPreviewBody(form) {
  if (!form.ingredientName.trim() || !/^\d{4}-\d{2}-\d{2}$/.test(form.stockedOn ?? '')) return null
  return { ingredientName: form.ingredientName.trim(), storageLocation: form.storageLocation, stockedOn: form.stockedOn }
}

// 화면에 현재 조건의 유효한 제안이 있는 경우에만 권장 날짜를 선택함.
export function recommendationAvailable(result) { return canAcceptExpiry(result) }

// 직접 입력 기한을 권장 날짜로 덮어쓰지 않고 최종 저장 선택을 분리함.
export function stockInExpiryBody(mode, result, manualDate) {
  if (mode === 'recommended') {
    if (!recommendationAvailable(result)) throw new Error('권장 날짜를 다시 확인하거나 소비기한을 직접 입력해 주세요.')
    return { acceptedExpiryProposalToken: result.proposalToken }
  }
  return manualDate ? { expiryDate: manualDate } : {}
}

// 제품 표시 기한을 따르는 경우 포장을 실제 확인하도록 안내함.
export function stockInGuidanceMessage(result, ingredientName) {
  if (result?.guidanceType === 'PRODUCT_LABEL')
    return `${ingredientName.trim()} 포장에 표시된 소비기한을 직접 확인한 뒤, 그 날짜를 입력해 주세요.`
  return result?.message || '권장 보관 정보가 없어 소비기한을 직접 입력해 주세요.'
}
