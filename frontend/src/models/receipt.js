import { readInventoryMemo, writeInventoryMemo } from './inventoryMemo.js'
import { STOCK_IN_INITIAL_FORM, validateStockInForm, buildStockInBody } from './inventoryForm.js'

// 손상된 분석 응답은 빈 성공으로 바꾸지 않음
export function readReceiptResponse(data) {
  if (!data || typeof data.modelVersion !== 'string' || !['SUCCESS', 'NO_TEXT', 'NO_ITEMS'].includes(data.status)
    || !Array.isArray(data.items) || data.items.length > 50 || (data.status === 'SUCCESS') !== (data.items.length > 0)
    || (data.purchaseDate != null && !/^\d{4}-\d{2}-\d{2}$/.test(data.purchaseDate))) throw new Error('영수증 분석 응답 형식을 확인하지 못했습니다.')
  const items = data.items.map(item => {
    if (typeof item?.productName !== 'string' || item.productName.length > 100 || typeof item.ingredientName !== 'string'
      || (item.ingredientName !== '' && !item.ingredientName.trim()) || item.ingredientName.length > 100 || item.mappingStatus !== 'UNMAPPED'
      || item.requiresConfirmation !== true || item.parsingStatus !== 'CHECK_REQUIRED'
      || !Number.isFinite(item.textConfidence) || item.textConfidence < 0 || item.textConfidence > 1) throw new Error('영수증 품목 형식을 확인하지 못했습니다.')
    if (item.standardMatchStatus != null && (!['MATCHED', 'UNMAPPED', 'AMBIGUOUS'].includes(item.standardMatchStatus)
      || typeof item.ingredientCandidateName !== 'string' || item.ingredientCandidateName.length > 100
      || (item.standardMatchStatus === 'MATCHED' ? !item.ingredientName.trim() : item.ingredientName !== ''))) throw new Error('표준 식재료 매핑 응답을 확인하지 못했습니다.')
    if (item.quantitySource != null && (item.quantitySource !== 'V5_REREAD' || item.quantity == null || !item.unit
      || item.quantityStatus !== 'PROPOSED')) throw new Error('영수증 수량 출처를 확인하지 못했습니다.')
    return { ...item, weightCandidate: readWeightCandidate(item.weightCandidate) }
  })
  const warnings = data.warnings ?? []
  if (!Array.isArray(warnings) || warnings.length > 10 || warnings.some(text => typeof text !== 'string' || text.length > 300)) throw new Error('영수증 안내 형식을 확인하지 못했습니다.')
  return { ...data, items, warnings }
}

// 선택 후보가 손상돼도 기존 v3 품목은 보존하고 실제 수량으로 승격하지 않음
export function readWeightCandidate(value) {
  if (!value || typeof value.quantity !== 'string' || !/^[0-9]{2,4}$/.test(value.quantity)
    || Number(value.quantity) < 50 || Number(value.quantity) > 3000 || Number(value.quantity) % 10 !== 0
    || value.unit !== 'g' || value.source !== 'V5_CONTEXT' || value.scope !== 'PACKAGE_WEIGHT'
    || value.requiresConfirmation !== true || !Number.isFinite(value.textConfidence)
    || value.textConfidence < .8 || value.textConfidence > 1) return null
  return value
}

// 사용자가 명시적으로 선택했을 때만 포장 표시 중량을 입고 입력에 반영함
export function applyReceiptWeightCandidate(row) {
  const candidate = readWeightCandidate(row.weightCandidate)
  if (!candidate) return row
  return { ...row, quantity: candidate.quantity, unit: candidate.unit, weightCandidateApplied: true, quantityBasis: '',
    sources: { ...row.sources, quantity: RECEIPT_VALUE_SOURCE.CANDIDATE } }
}

// 파서가 대부분 걸러 내지만 남은 생활용품은 기본 제외함 (사용자가 다시 포함 가능)
const NON_FOOD = /세제|샴푸|린스|휴지|화장지|봉투|수세미|치약|칫솔|건전지|물티슈|키친타[올월]|고무장갑|세정제|비누|섬유유연제|(?<!크)랩|호일|지퍼백|마스크/
export function isLikelyNonFood(name) {
  return NON_FOOD.test(name ?? '')
}

// 입력값이 어디서 왔는지 구분해 화면에 표시함 (확정값과 후보를 섞지 않음)
export const RECEIPT_VALUE_SOURCE = {
  RECEIPT: 'RECEIPT', // 파서·Spring이 근거를 갖고 확정해 보낸 값
  CONVERTED: 'CONVERTED', // 확정값을 kg→g, L→mL로 같은 양만 환산한 값
  REREAD: 'REREAD', // 깨진 규격을 보조 OCR이 다시 읽어 채운 값 (사용자 확인 필요)
  CANDIDATE: 'CANDIDATE', // 사용자가 후보를 직접 눌러 적용한 값
  USER: 'USER', // 사용자가 입력·수정한 값
  EMPTY: 'EMPTY',
}

// "서울우유1", "감자6009", "국산양파1k5"처럼 숫자가 단위 없이 붙거나 단위가 깨진 원문은 수량을 확정하지 않음
const MISREAD_UNIT = /\d[kK]\d|[가-힣A-Za-z]\d{1,4}(?![\d.,]*\s*(?:kg|g|ml|mL|L|리터|개입|개|구|입|팩|봉지|봉|망|모|마리|판|캔|병))/
export function hasMisreadUnit(productName) {
  return MISREAD_UNIT.test(productName ?? '')
}

// 소수 3자리까지 문자열 그대로 1000배 함 (부동소수 오차 없이)
function times1000(value) {
  const match = /^(\d+)(?:\.(\d{1,3}))?$/.exec(value)
  if (!match) return null
  return String(BigInt(match[1] + (match[2] ?? '').padEnd(3, '0')))
}

const TO_BASE_UNIT = { kg: 'g', L: 'mL' }
const sameNumber = (a, b) => Number.isFinite(a) && Number.isFinite(b) && Math.abs(a - b) < 1e-9

// 파서가 PROPOSED로 보낸 수량만 미리 입력하고, 원문 근거(표시 중량×구매 수, 입수×구매 수)를 설명으로 붙임
// 근거가 부족(UNCERTAIN)하거나 원문 단위가 깨진 경우 값은 비우고 후보로만 남김
// quantityStatus가 없는 값(저장 대기 복원·직접 추가)은 사용자 입력으로 그대로 둠
export function receiptQuantityProposal(item = {}) {
  const raw = { quantity: item.quantity == null ? '' : String(item.quantity), unit: item.unit ?? '' }
  const empty = { quantity: '', unit: '', source: RECEIPT_VALUE_SOURCE.EMPTY, basis: '', candidate: null }
  if (item.quantityStatus == null) return { ...raw, source: raw.quantity ? RECEIPT_VALUE_SOURCE.USER : RECEIPT_VALUE_SOURCE.EMPTY, basis: '', candidate: null }
  if (item.quantityStatus !== 'PROPOSED' || !raw.quantity || !raw.unit) return empty
  const reread = item.quantitySource === 'V5_REREAD'
  if (!reread && hasMisreadUnit(item.productName)) return { ...empty,
    candidate: { ...raw, reason: `원문 "${item.productName}"의 숫자가 수량인지 단위인지 확실하지 않습니다.` } }
  const quantity = Number(raw.quantity), net = Number(item.netQuantity), purchase = Number(item.purchaseQuantity), pack = Number(item.packageCount)
  let basis = ''
  if (item.netUnit === raw.unit && purchase > 1 && sameNumber(net * purchase, quantity)) basis = `${item.netQuantity}${item.netUnit} × ${item.purchaseQuantity}`
  else if (raw.unit === '개' && purchase > 1 && sameNumber(pack * purchase, quantity)) basis = `${item.packageCount}개입 × ${item.purchaseQuantity}`
  else if (item.netUnit === raw.unit && sameNumber(net, quantity)) basis = `표시 ${item.netQuantity}${item.netUnit}`
  const base = TO_BASE_UNIT[raw.unit]
  const converted = base ? times1000(raw.quantity) : null
  if (reread) basis = `보조 OCR이 다시 읽은 규격 ${basis.replace(/^표시 /, '') || `${raw.quantity}${raw.unit}`}`
  if (converted) return { quantity: converted, unit: base, source: reread ? RECEIPT_VALUE_SOURCE.REREAD : RECEIPT_VALUE_SOURCE.CONVERTED,
    basis: `${basis || `${raw.quantity}${raw.unit}`} → ${converted}${base}`, candidate: null }
  return { ...raw, source: reread ? RECEIPT_VALUE_SOURCE.REREAD : RECEIPT_VALUE_SOURCE.RECEIPT, basis, candidate: null }
}

// 식품 후보는 기본 등록 대상으로 두고, 비식품 추정만 기본 제외함
// 서버가 확정한 표준명·수량만 미리 채우고 상품 정보와 사용자 메모를 분리함
export function receiptRow(item = {}, id = crypto.randomUUID()) {
  const stored = readInventoryMemo(item.memo)
  const productInfo = item.productName && item.productName !== item.ingredientName
    && !/^서울우유\s*딸기우유$/.test(item.productName) ? item.productName : ''
  const proposal = receiptQuantityProposal(item)
  // 표준 사전에 없는 상품도 추정 이름(삼겹살, 라면 등)을 미리 넣고, 출처를 표시해 사용자가 확인·수정하게 함
  const candidateName = !item.ingredientName && item.ingredientCandidateName ? item.ingredientCandidateName : ''
  const nameSource = candidateName ? RECEIPT_VALUE_SOURCE.CANDIDATE : !item.ingredientName ? RECEIPT_VALUE_SOURCE.EMPTY
    : item.standardMatchStatus === 'MATCHED' ? RECEIPT_VALUE_SOURCE.RECEIPT : RECEIPT_VALUE_SOURCE.USER
  return { ...STOCK_IN_INITIAL_FORM, ...stored, id, selected: !isLikelyNonFood(item.productName), productName: productInfo || stored.productInfo,
    storageLocation: item.storageLocation ?? STOCK_IN_INITIAL_FORM.storageLocation,
    expiryDate: item.expiryDate ?? '', minStockQty: item.minStockQty == null ? '' : String(item.minStockQty),
    ingredientName: item.ingredientName || candidateName, quantity: proposal.quantity, unit: proposal.unit,
    netQuantity: item.netQuantity == null ? '' : String(item.netQuantity), netUnit: item.netUnit ?? '',
    packageCount: item.packageCount, purchaseQuantity: item.purchaseQuantity, purchaseUnit: item.purchaseUnit,
    matchedIngredientName: item.standardMatchStatus === 'MATCHED' ? item.ingredientName : '',
    ingredientCandidateName: item.ingredientCandidateName ?? '', standardMatchStatus: item.standardMatchStatus ?? null,
    quantityStatus: item.quantityStatus, price: item.price, textConfidence: item.textConfidence,
    recognizedProductName: item.productName ?? '', weightCandidate: readWeightCandidate(item.weightCandidate), weightCandidateApplied: false,
    quantityCandidate: proposal.candidate, quantityBasis: proposal.basis,
    sources: { ingredientName: nameSource, quantity: proposal.source } }
}

// 사용자가 고친 칸은 직접 입력으로 표시하고, 수량·단위를 바꾸면 적용한 후보·계산 근거 표시는 지움
export function editReceiptRow(row, field, value) {
  const next = { ...row, [field]: value }
  if (field === 'ingredientName') next.sources = { ...row.sources, ingredientName: value.trim() ? RECEIPT_VALUE_SOURCE.USER : RECEIPT_VALUE_SOURCE.EMPTY }
  if (field === 'quantity' || field === 'unit') {
    next.weightCandidateApplied = false
    next.quantityBasis = ''
    next.sources = { ...row.sources, quantity: next.quantity.trim() || next.unit ? RECEIPT_VALUE_SOURCE.USER : RECEIPT_VALUE_SOURCE.EMPTY }
  }
  return next
}

// 후보는 사용자가 누를 때만 입력칸에 옮김: weight(포장 중량), quantity(단위 불확실 수량), name(상품 유형 후보)
export function applyReceiptCandidate(row, kind) {
  if (kind === 'weight') return applyReceiptWeightCandidate(row)
  if (kind === 'quantity' && row.quantityCandidate) return { ...row, quantity: row.quantityCandidate.quantity, unit: row.quantityCandidate.unit,
    weightCandidateApplied: false, quantityBasis: '', sources: { ...row.sources, quantity: RECEIPT_VALUE_SOURCE.CANDIDATE } }
  if (kind === 'name' && row.ingredientCandidateName) return { ...row, ingredientName: row.ingredientCandidateName,
    sources: { ...row.sources, ingredientName: RECEIPT_VALUE_SOURCE.CANDIDATE } }
  return row
}

// 모든 선택 품목을 기존 입고 규칙으로 검증하고 원문·가격·구매일은 저장 요청에서 제외함
export function buildReceiptBatch(rows, clientRequestId) {
  const selected = rows.filter(row => row.selected)
  if (!selected.length || selected.length > 50) throw new Error('등록할 품목을 1~50개 선택해 주세요.')
  for (const row of selected) {
    if (row.productName.length > 100) throw new Error('추가 상품 정보는 100자 이내로 입력해 주세요.')
    const errors = validateStockInForm({ ...row, memo: writeInventoryMemo(row.productName, row.memo) })
    if (Object.keys(errors).length) throw new Error(`${row.ingredientName || '새 품목'}: ${Object.values(errors)[0]}`)
  }
  return { clientRequestId, items: selected.map(row => buildStockInBody({ ...row, memo: writeInventoryMemo(row.productName, row.memo) })) }
}

// DB 표준명 일치와 단순 상품 유형 후보를 구분해 안내함
export function receiptMappingLabel(row) {
  if (row.standardMatchStatus === 'MATCHED' && row.ingredientName !== row.matchedIngredientName) return '이름 수정됨 · 표준 사전 일치 여부를 다시 확인해 주세요.'
  return ({ MATCHED: '표준 사전 일치 · 등록 전 확인 필요', UNMAPPED: '표준 사전 미등록 · 추정 이름을 넣었으니 확인하거나 직접 고쳐 주세요.', AMBIGUOUS: '별칭이 여러 표준명에 해당합니다. 직접 확인해 주세요.' })[row.standardMatchStatus]
    ?? '표준 사전 연결 상태를 확인하지 못했습니다.'
}

export const RECEIPT_ROW_STATUS = { READY: 'READY', NEEDS_CHECK: 'NEEDS_CHECK', EXCLUDED: 'EXCLUDED' }

// 선택한 품목이 기존 입고 규칙을 통과하는지와 사용자가 고쳐야 할 항목을 알려 줌
export function receiptRowIssues(row) {
  const issues = []
  if (!row.ingredientName.trim()) issues.push('표준 식재료명')
  if (!row.quantity.trim()) issues.push('수량')
  if (!row.unit) issues.push('단위')
  if (issues.length) return issues
  if (row.productName.length > 100) return ['추가 상품 정보 길이']
  const errors = validateStockInForm({ ...row, memo: writeInventoryMemo(row.productName, row.memo) })
  const labels = { ingredientName: '표준 식재료명', quantity: '수량', unit: '단위', storageLocation: '보관 위치',
    expiryDate: '소비기한', minStockQty: '최소 유지량', memo: '메모 길이' }
  return Object.keys(errors).map(field => labels[field] ?? field)
}

// 등록 가능·확인 필요·제외를 한 가지 규칙으로 정함. 확인 필요는 자동 등록하지 않음
export function receiptRowStatus(row) {
  if (!row.selected) return RECEIPT_ROW_STATUS.EXCLUDED
  return receiptRowIssues(row).length ? RECEIPT_ROW_STATUS.NEEDS_CHECK : RECEIPT_ROW_STATUS.READY
}

// 하단 요약과 최종 등록 대상 계산에 같은 분류를 사용함
export function summarizeReceiptRows(rows) {
  const groups = { ready: [], needsCheck: [], excluded: [] }
  for (const row of rows) {
    const status = receiptRowStatus(row)
    groups[status === RECEIPT_ROW_STATUS.READY ? 'ready' : status === RECEIPT_ROW_STATUS.NEEDS_CHECK ? 'needsCheck' : 'excluded'].push(row)
  }
  return groups
}

// 목록에 표시할 이름: 표준명이 없으면 인식한 상품명으로 구분함
export function receiptRowTitle(row) {
  return row.ingredientName.trim() || row.recognizedProductName || row.productName || '새 품목'
}
