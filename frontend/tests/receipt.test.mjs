import { readInventoryMemo, writeInventoryMemo, inventoryProductLabel } from '../src/models/inventoryMemo.js'
import { buildLotAdjustBody } from '../src/models/inventoryForm.js'
import test from 'node:test'
import assert from 'node:assert/strict'
import { readReceiptResponse, receiptRow, buildReceiptBatch, applyReceiptWeightCandidate, receiptRowStatus, receiptRowIssues,
  summarizeReceiptRows, isLikelyNonFood, receiptRowTitle, receiptQuantityProposal, hasMisreadUnit, editReceiptRow, applyReceiptCandidate,
  RECEIPT_VALUE_SOURCE } from '../src/models/receipt.js'

const item = { productName: '국내산 당근', ingredientName: '당근', quantity: null, unit: null,
  mappingStatus: 'UNMAPPED', requiresConfirmation: true, parsingStatus: 'CHECK_REQUIRED', textConfidence: .98 }

const weightCandidate = { quantity: '500', unit: 'g', source: 'V5_CONTEXT', scope: 'PACKAGE_WEIGHT', textConfidence: .96, requiresConfirmation: true }

test('서울우유 표준명은 자동 입력하고 상품명·미확정 수량·수동 수정·등록 본문을 보존함', () => {
  const matched = { ...item, productName: '서울우유1', ingredientName: '우유', ingredientCandidateName: '우유',
    standardMatchStatus: 'MATCHED', quantityStatus: 'UNCERTAIN', purchaseQuantity: '2' }
  const response = readReceiptResponse({ modelVersion: 'receipt-test', status: 'SUCCESS', items: [matched] })
  const row = receiptRow(response.items[0])
  assert.equal(row.ingredientName, '우유')
  assert.equal(row.productName, '서울우유1')
  assert.equal(row.recognizedProductName, '서울우유1')
  assert.equal(row.selected, true)
  assert.equal(row.quantity, '')
  assert.equal(row.unit, '')
  assert.throws(() => buildReceiptBatch([row], 'milk-test'))
  row.productName = '서울우유'
  row.quantity = '2'
  row.unit = 'L'
  const body = buildReceiptBatch([row], 'milk-test')
  assert.equal(body.items[0].ingredientName, '우유')
  assert.equal(body.items[0].quantity, 2)
  assert.equal(body.items[0].unit, 'L')
  assert.equal(readInventoryMemo(body.items[0].memo).productInfo, '서울우유')
})

test('보조 중량 후보는 선택 전 입고 수량을 자동 입력하지 않고 원래 상품명을 유지함', () => {
  const row = receiptRow({ ...item, productName: '대추방울토마토5009', weightCandidate })
  assert.equal(row.quantity, '')
  assert.equal(row.unit, '')
  assert.equal(row.recognizedProductName, '대추방울토마토5009')
  assert.equal(row.weightCandidate.quantity, '500')
  assert.throws(() => buildReceiptBatch([row], 'key'))
  const applied = applyReceiptWeightCandidate(row)
  assert.equal(row.quantity, '')
  assert.equal(applied.quantity, '500')
  assert.equal(applied.unit, 'g')
  const body = buildReceiptBatch([applied], 'key')
  assert.equal(body.items[0].quantity, 500)
  assert.equal(body.items[0].weightCandidate, undefined)
  assert.equal(body.items[0].recognizedProductName, undefined)
  applied.quantity = '1000'
  assert.equal(buildReceiptBatch([applied], 'key').items[0].quantity, 1000)
})

test('손상된 선택 후보는 버리되 기존 영수증 품목은 보존함', () => {
  for (const candidate of [null, 'bad', {}, { ...weightCandidate, quantity: '5009' },
    { ...weightCandidate, requiresConfirmation: false }, { ...weightCandidate, unit: '개' },
    { ...weightCandidate, textConfidence: .5 }]) {
    const result = readReceiptResponse({modelVersion:'test',status:'SUCCESS',items:[{...item,weightCandidate:candidate}]})
    assert.equal(result.items.length, 1)
    const row = receiptRow(result.items[0])
    assert.equal(row.weightCandidate, null)
    assert.equal(applyReceiptWeightCandidate(row).quantity, '')
  }
})

test('영수증 후보는 수량을 추정하지 않고 수정을 허용함', () => {
  const row = receiptRow(item, 'row1')
  assert.equal(row.quantity, '')
  assert.equal(row.unit, '')
  assert.throws(() => buildReceiptBatch([row], 'key'))
  row.quantity = '2'; row.unit = '개'; row.ingredientName = '수정한 당근'
  const result = buildReceiptBatch([row], 'key')
  assert.equal(result.items[0].ingredientName, '수정한 당근')
  assert.equal(result.items[0].quantity, 2)
  assert.equal(result.items[0].productName, undefined)
})

test('제외한 품목은 검증 및 저장하지 않음', () => {
  const selected = receiptRow({ ...item, quantity: '1', unit: '개' })
  assert.equal(buildReceiptBatch([selected, { ...receiptRow(), selected: false }], 'key').items.length, 1)
  assert.throws(() => buildReceiptBatch([], 'key'))
})

test('중량과 포장 수량은 자동 환산하지 않음', () => {
  const row = receiptRow({ ...item, quantity: '2', unit: '팩', netQuantity: '500', netUnit: 'g' })
  const result = buildReceiptBatch([row], 'key')
  assert.equal(result.items[0].quantity, 2)
  assert.equal(result.items[0].unit, '팩')
  assert.equal(result.items[0].netQuantity, undefined)
})

test('0·음수·범위·정밀도 오류를 차단함', () => {
  for (const quantity of ['0', '-1', '1.0001', '1000000000']) {
    assert.throws(() => buildReceiptBatch([receiptRow({ ...item, quantity, unit: '개' })], 'key'))
  }
})

test('잘못된 응답과 자동 확정 후보를 거부함', () => {
  const result = { modelVersion: 'receipt-test', status: 'SUCCESS', items: [item] }
  assert.equal(readReceiptResponse(result).items.length, 1)
  assert.throws(() => readReceiptResponse({ ...result, items: [{...item, requiresConfirmation:false}] }))
  assert.throws(() => readReceiptResponse({ ...result, items: [] }))
})

test('최종 확정 본문은 같은 키로 재시도할 수 있음', () => {
  const body = buildReceiptBatch([receiptRow({ ...item, quantity: '1', unit: '개' })], 'same-key')
  assert.deepEqual(JSON.parse(JSON.stringify(body)), body)
})

test('상품 정보와 사용자 메모를 모두 보존하고 표준 이름은 집계에 유지함', () => {
  const row = receiptRow({ ...item, quantity: '10', unit: '개' })
  row.productName = '불닭볶음면 치즈맛'; row.ingredientName = '라면'; row.memo = '사용자가 적은 메모'
  row.storageLocation = 'PANTRY'; row.expiryDate = '2027-01-01'
  const saved = buildReceiptBatch([row], 'key').items[0]
  assert.equal(saved.ingredientName, '라면')
  assert.equal(saved.quantity, 10)
  assert.equal(saved.storageLocation, 'PANTRY')
  assert.deepEqual(readInventoryMemo(saved.memo), { productInfo: row.productName, memo: row.memo })
  assert.equal(inventoryProductLabel(saved), '라면 (불닭볶음면 치즈맛)')
  assert.equal(receiptRow(saved).productName, row.productName)
  assert.equal(receiptRow(saved).memo, row.memo)
})

test('기존 영어명·일반 메모·손상된 구조를 상품명으로 오인하지 않음', () => {
  for (const memo of ['원래 메모', '@mealfit-product:v1:bad', '@mealfit-product:v1:[1,2]']) {
    assert.deepEqual(readInventoryMemo(memo), { productInfo: '', memo })
    assert.equal(inventoryProductLabel({ ingredientName: 'tomato', memo }), 'tomato')
  }
})

test('구조화 메모 수정 시 상품 정보를 유지하고 길이 초과를 차단함', () => {
  const memo = writeInventoryMemo('신라면', '기존 메모')
  const lot = { quantity: 5, storageLocation: 'PANTRY', expiryDate: null, minStockQty: 0, memo }
  const form = { quantity: '5', storageLocation: 'PANTRY', expiryDate: '', minStockQty: '0', productInfo: '신라면', memo: '바꾼 메모' }
  assert.deepEqual(readInventoryMemo(buildLotAdjustBody(form, lot).memo), { productInfo: '신라면', memo: '바꾼 메모' })
  assert.equal(buildLotAdjustBody({ ...form, memo: '기존 메모' }, lot).memo, undefined)
  const row = receiptRow({ ...item, quantity: '1', unit: '개' })
  row.productName = '가'.repeat(100); row.memo = '나'.repeat(200)
  assert.throws(() => buildReceiptBatch([row], 'key'), /255/)
})

test('재시도 화면의 위치·기한·최소 유지량은 확정 본문과 일치함', () => {
  const source = { ...item, quantity: 5, unit: '개', storageLocation: 'PANTRY', expiryDate: '2027-01-01', minStockQty: 2 }
  const row = receiptRow(source)
  assert.equal(row.storageLocation, 'PANTRY')
  assert.equal(row.expiryDate, '2027-01-01')
  assert.equal(row.minStockQty, '2')
})

test('표준명 미확인 식품 후보는 선택되지만 확인 필요로 남고 이름을 입력해야 입고함', () => {
  const response = { modelVersion: 'receipt-test', status: 'SUCCESS', items: [{ ...item, ingredientName: '', productName: '마트자체상품', quantity: '2', unit: '개' }] }
  const row = receiptRow(readReceiptResponse(response).items[0])
  assert.equal(row.selected, true)
  assert.equal(receiptRowStatus(row), 'NEEDS_CHECK')
  assert.deepEqual(receiptRowIssues(row), ['표준 식재료명'])
  assert.throws(() => buildReceiptBatch([row], 'key'))
  row.ingredientName = '라면'
  assert.equal(buildReceiptBatch([row], 'key').items[0].ingredientName, '라면')
})

test('일부 처리된 영수증 경고는 보존하고 잘못된 안내를 차단함', () => {
  const response = { modelVersion: 'receipt-test', status: 'SUCCESS', items: [item], warnings: ['일부 내용만 처리했습니다. 누락 품목을 확인해 주세요.'] }
  assert.deepEqual(readReceiptResponse(response).warnings, response.warnings)
  assert.throws(() => readReceiptResponse({ ...response, warnings: [{}] }))
})


test('DB 표준명은 영수증 값으로, 미등록 상품 유형 후보는 추정 이름으로 미리 입력한다', async () => {
  const { receiptMappingLabel } = await import('../src/models/receipt.js')
  const matched = { ...item, productName: '감자', ingredientName: '감자', ingredientCandidateName: '감자', standardMatchStatus: 'MATCHED' }
  const unknown = { ...item, productName: '신라면', ingredientName: '', ingredientCandidateName: '라면', standardMatchStatus: 'UNMAPPED', quantity: '5', unit: '개' }
  const response = readReceiptResponse({ modelVersion: 'test', status: 'SUCCESS', items: [matched, unknown] })
  assert.equal(receiptRow(response.items[0]).ingredientName, '감자')
  const row = receiptRow(response.items[1])
  assert.equal(row.selected, true)
  assert.equal(receiptRowStatus(row), 'READY')
  assert.deepEqual([row.ingredientName, row.sources.ingredientName], ['라면', 'CANDIDATE'])
  assert.match(receiptMappingLabel(row), /미등록/)
  row.selected = true
  row.productName = '수정한 신라면'
  const body = buildReceiptBatch([row], 'key')
  assert.equal(body.items[0].ingredientName, '라면')
  assert.equal(body.items[0].ingredientCandidateName, undefined)
  assert.equal(body.items[0].standardMatchStatus, undefined)
  assert.equal(readInventoryMemo(body.items[0].memo).productInfo, '수정한 신라면')
  for (const change of [{standardMatchStatus:'BAD'}, {standardMatchStatus:'MATCHED'}, {ingredientCandidateName:3}]) {
    assert.throws(() => readReceiptResponse({modelVersion:'test',status:'SUCCESS',items:[{...unknown,...change}]}))
  }
})


test('자동 매핑된 이름을 수정하면 기존 일치 안내를 그대로 표시하지 않는다', async () => {
  const { receiptMappingLabel } = await import('../src/models/receipt.js')
  const row = receiptRow({...item, ingredientName:'감자', ingredientCandidateName:'감자', standardMatchStatus:'MATCHED'})
  assert.match(receiptMappingLabel(row), /표준 사전 일치/)
  row.ingredientName = '수정한 이름'
  assert.match(receiptMappingLabel(row), /이름 수정됨/)
})


test('비식품 추정 품목은 기본 제외하되 사용자가 다시 포함할 수 있음', () => {
  for (const name of ['주방세제 1.2L', '키친타올 4롤', '종량제봉투20L']) assert.equal(isLikelyNonFood(name), true)
  for (const name of ['감자6009', '서울우유1', '국내산 삼겹살', '두부', '크랩스틱']) assert.equal(isLikelyNonFood(name), false)
  const row = receiptRow({ ...item, productName: '주방세제 1.2L', ingredientName: '', quantity: '1', unit: '개' })
  assert.equal(row.selected, false)
  assert.equal(receiptRowStatus(row), 'EXCLUDED')
  row.selected = true
  assert.equal(receiptRowStatus(row), 'NEEDS_CHECK')
})

test('식재료명·수량·단위가 비면 확인 필요이고 등록 가능 품목만 묶어 입고함', () => {
  const potato = receiptRow({ ...item, productName: '감자6009', ingredientName: '감자', standardMatchStatus: 'MATCHED',
    ingredientCandidateName: '감자', weightCandidate: { ...weightCandidate, quantity: '600' } })
  const pork = receiptRow({ ...item, productName: '국내산 삼겹살', ingredientName: '', ingredientCandidateName: '', standardMatchStatus: 'UNMAPPED', quantity: '600', unit: 'g' })
  const carrot = receiptRow({ ...item, quantity: '3', unit: '개' })
  const soap = receiptRow({ ...item, productName: '주방세제', ingredientName: '', quantity: '1', unit: '개' })
  assert.deepEqual(receiptRowIssues(potato), ['수량', '단위'])
  assert.equal(potato.quantity, '')
  const groups = summarizeReceiptRows([potato, pork, carrot, soap])
  assert.deepEqual([groups.ready.length, groups.needsCheck.length, groups.excluded.length], [1, 2, 1])
  assert.equal(buildReceiptBatch(groups.ready, 'key').items.length, 1)
  assert.equal(receiptRowTitle(pork), '국내산 삼겹살')
  const confirmed = applyReceiptWeightCandidate(potato)
  assert.equal(receiptRowStatus(confirmed), 'READY')
  assert.equal(buildReceiptBatch(summarizeReceiptRows([confirmed, carrot]).ready, 'key').items[0].quantity, 600)
})

test('잘못된 소비기한·최소 유지량도 확인 필요 사유로 알려 줌', () => {
  const row = receiptRow({ ...item, quantity: '1', unit: '개' })
  row.expiryDate = '2027-02-30'; row.minStockQty = '-1'
  assert.deepEqual(receiptRowIssues(row), ['최소 유지량', '소비기한'])
  assert.equal(receiptRowStatus(row), 'NEEDS_CHECK')
})

const proposed = { ...item, standardMatchStatus: 'MATCHED', ingredientCandidateName: '', quantityStatus: 'PROPOSED' }

test('근거가 있는 PROPOSED 수량은 미리 입력하고 kg·L은 같은 양의 g·mL로 환산함', () => {
  const onion = receiptRow({ ...proposed, productName: '국산양파', ingredientName: '양파', quantity: '1.5', unit: 'kg', netQuantity: '1.5', netUnit: 'kg' })
  assert.deepEqual([onion.quantity, onion.unit, onion.sources.quantity, onion.quantityBasis], ['1500', 'g', 'CONVERTED', '표시 1.5kg → 1500g'])
  const milk = receiptRow({ ...proposed, productName: '서울우유', ingredientName: '우유', quantity: '2', unit: 'L', netQuantity: '1', netUnit: 'L', purchaseQuantity: '2' })
  assert.deepEqual([milk.quantity, milk.unit, milk.quantityBasis], ['2000', 'mL', '1L × 2 → 2000mL'])
  const eggs = receiptRow({ ...proposed, productName: '계란', ingredientName: '달걀', quantity: '20', unit: '개', packageCount: '10', purchaseQuantity: '2' })
  assert.deepEqual([eggs.quantity, eggs.unit, eggs.sources.quantity, eggs.quantityBasis], ['20', '개', 'RECEIPT', '10개입 × 2'])
  assert.equal(receiptRowStatus(eggs), 'READY')
  assert.equal(receiptQuantityProposal({ ...proposed, quantity: '0.333', unit: 'kg' }).quantity, '333')
})

test('UNCERTAIN이거나 원문 단위가 깨진 수량은 채우지 않고 후보로만 남김', () => {
  for (const name of ['서울우유1', '국산양파1k5', '감자6009', '대추방울토마토5009']) assert.equal(hasMisreadUnit(name), true, name)
  for (const name of ['서울우유 1L', '양파1.5kg', '계란30구', 'CJ 햇반 3입', '두부']) assert.equal(hasMisreadUnit(name), false, name)
  const milk = receiptRow({ ...proposed, productName: '서울우유1', ingredientName: '우유', quantity: '1', unit: '개' })
  assert.deepEqual([milk.quantity, milk.unit, milk.sources.quantity], ['', '', 'EMPTY'])
  assert.equal(milk.quantityCandidate.quantity, '1')
  assert.equal(receiptRowStatus(milk), 'NEEDS_CHECK')
  const applied = applyReceiptCandidate(milk, 'quantity')
  assert.deepEqual([applied.quantity, applied.unit, applied.sources.quantity, receiptRowStatus(applied)], ['1', '개', 'CANDIDATE', 'READY'])
  const uncertain = receiptRow({ ...proposed, quantityStatus: 'UNCERTAIN', quantity: '3', unit: '개' })
  assert.deepEqual([uncertain.quantity, uncertain.quantityCandidate], ['', null])
})

test('6009 중량 후보는 눌러야만 적용되고, 미매핑 이름 후보는 추정값으로 미리 들어감', () => {
  const potato = receiptRow({ ...item, productName: '감자6009', ingredientName: '', standardMatchStatus: 'UNMAPPED', ingredientCandidateName: '감자',
    quantityStatus: 'UNCERTAIN', weightCandidate: { ...weightCandidate, quantity: '600' } })
  assert.deepEqual([potato.ingredientName, potato.quantity, potato.sources.ingredientName], ['감자', '', 'CANDIDATE'])
  const named = applyReceiptCandidate({ ...potato, ingredientName: '', sources: { ...potato.sources, ingredientName: 'EMPTY' } }, 'name')
  assert.deepEqual([named.ingredientName, named.sources.ingredientName], ['감자', RECEIPT_VALUE_SOURCE.CANDIDATE])
  const weighed = applyReceiptCandidate(named, 'weight')
  assert.deepEqual([weighed.quantity, weighed.unit, weighed.sources.quantity, receiptRowStatus(weighed)], ['600', 'g', 'CANDIDATE', 'READY'])
  const edited = editReceiptRow(weighed, 'quantity', '1200')
  assert.deepEqual([edited.sources.quantity, edited.weightCandidateApplied, edited.sources.ingredientName], ['USER', false, 'CANDIDATE'])
  assert.equal(editReceiptRow(named, 'ingredientName', '햇감자').sources.ingredientName, 'USER')
})

test('저장 대기 복원과 직접 추가 품목은 기존 값을 그대로 유지함', () => {
  const restored = receiptRow({ ingredientName: '우유', quantity: 1000, unit: 'mL', storageLocation: 'FRIDGE' })
  assert.deepEqual([restored.quantity, restored.unit, restored.sources.quantity], ['1000', 'mL', 'USER'])
  assert.deepEqual([receiptRow().quantity, receiptRow().sources.quantity], ['', 'EMPTY'])
})

test('보조 OCR 재인식 수량은 바로 채우고 출처를 따로 표시함', () => {
  const response = readReceiptResponse({ modelVersion: 'receipt-test', status: 'SUCCESS', items: [
    { ...proposed, productName: '서울우유', ingredientName: '우유', quantity: '2', unit: 'L', netQuantity: '1', netUnit: 'L', purchaseQuantity: '2', quantitySource: 'V5_REREAD' },
    { ...proposed, productName: '국내산삼겹살', ingredientName: '', ingredientCandidateName: '삼겹살', standardMatchStatus: 'UNMAPPED', quantity: '600', unit: 'g', netQuantity: '600', netUnit: 'g', purchaseQuantity: '1', quantitySource: 'V5_REREAD' }] })
  const [milk, pork] = response.items.map(item => receiptRow(item))
  assert.deepEqual([milk.quantity, milk.unit, milk.sources.quantity, milk.quantityBasis], ['2000', 'mL', 'REREAD', '보조 OCR이 다시 읽은 규격 1L × 2 → 2000mL'])
  assert.equal(receiptRowStatus(milk), 'READY')
  assert.deepEqual([pork.quantity, pork.unit, pork.sources.quantity], ['600', 'g', 'REREAD'])
  assert.deepEqual([pork.ingredientName, pork.sources.ingredientName, receiptRowStatus(pork)], ['삼겹살', 'CANDIDATE', 'READY'])
  assert.equal(editReceiptRow(milk, 'quantity', '1000').sources.quantity, 'USER')
  for (const bad of [{ quantitySource: 'GUESS' }, { quantitySource: 'V5_REREAD', quantityStatus: 'UNCERTAIN' }]) {
    assert.throws(() => readReceiptResponse({ modelVersion: 'receipt-test', status: 'SUCCESS', items: [{ ...proposed, quantity: '1', unit: '개', ...bad }] }))
  }
})
