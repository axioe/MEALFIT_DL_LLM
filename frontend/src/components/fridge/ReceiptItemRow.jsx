import { Pencil, ChevronUp } from 'lucide-react'
import { RECEIPT_ROW_STATUS, RECEIPT_VALUE_SOURCE, isLikelyNonFood, receiptRowIssues, receiptRowStatus } from '@/models/receipt'
import { STOCK_IN_UNITS } from '@/models/inventoryForm'
import { ReceiptItemEditor } from '@/components/fridge/ReceiptItemEditor'

const STATUS_VIEW = {
  [RECEIPT_ROW_STATUS.READY]: { label: '등록 가능', className: 'bg-emerald-50 text-emerald-700 ring-emerald-200', border: 'border-gray-200' },
  [RECEIPT_ROW_STATUS.NEEDS_CHECK]: { label: '확인 필요', className: 'bg-amber-50 text-amber-800 ring-amber-200', border: 'border-amber-300' },
  [RECEIPT_ROW_STATUS.EXCLUDED]: { label: '제외', className: 'bg-gray-100 text-gray-600 ring-gray-200', border: 'border-gray-200 bg-gray-50' },
}

// 값의 출처: 영수증 확정값·환산값·적용한 후보·직접 입력을 글자로 구분함 (색만으로 구분하지 않음)
const SOURCE_VIEW = {
  [RECEIPT_VALUE_SOURCE.RECEIPT]: { label: '영수증 값', className: 'bg-sky-50 text-sky-800' },
  [RECEIPT_VALUE_SOURCE.CONVERTED]: { label: '영수증 값·환산', className: 'bg-sky-50 text-sky-800' },
  [RECEIPT_VALUE_SOURCE.REREAD]: { label: '보조 OCR 재인식 · 확인', className: 'bg-amber-50 text-amber-900 ring-1 ring-inset ring-amber-300' },
  [RECEIPT_VALUE_SOURCE.CANDIDATE]: { label: '추정값 · 확인', className: 'bg-violet-50 text-violet-800 ring-1 ring-inset ring-violet-200' },
  [RECEIPT_VALUE_SOURCE.USER]: { label: '직접 입력', className: 'bg-gray-100 text-gray-700' },
}

function SourceTag({ source }) {
  const view = SOURCE_VIEW[source]
  return view ? <span className={`shrink-0 rounded px-1.5 py-0.5 text-[11px] font-medium ${view.className}`}>{view.label}</span> : null
}

// 아직 적용하지 않은 추정 후보: 점선 버튼으로만 보여 주고 누를 때만 입력칸에 옮김
function CandidateChip({ label, hint, onApply, disabled }) {
  return <button type="button" onClick={onApply} disabled={disabled} title={hint}
    className="min-h-9 max-w-full rounded-lg border border-dashed border-amber-400 bg-white px-2 py-1 text-left text-xs text-amber-900 hover:bg-amber-50 disabled:opacity-50">
    <span className="font-semibold">후보</span> {label} <span className="text-amber-700">· 확인 후 적용</span>
  </button>
}

// 목록 한 줄: 미리 채운 이름·수량·단위를 바로 고칠 수 있고, 보관 위치·메모 등은 상세에서 수정함
export function ReceiptItemRow({ row, index, editing, locked, receipt }) {
  const status = receiptRowStatus(row)
  const view = STATUS_VIEW[status]
  const excluded = status === RECEIPT_ROW_STATUS.EXCLUDED
  const issues = status === RECEIPT_ROW_STATUS.NEEDS_CHECK ? receiptRowIssues(row) : []
  const nonFood = isLikelyNonFood(row.recognizedProductName || row.productName)
  const name = row.ingredientName.trim()
  const label = `품목 ${index + 1}`
  const editorId = `receipt-item-editor-${row.id}`
  const showWeight = row.weightCandidate && !row.weightCandidateApplied
  const showQuantity = row.quantityCandidate && row.sources?.quantity === RECEIPT_VALUE_SOURCE.EMPTY
  const showName = !name && row.ingredientCandidateName
  return <li className={`min-w-0 rounded-xl border ${editing ? 'border-emerald-400 ring-1 ring-emerald-200' : view.border}`}>
    <div className="flex items-start gap-2 p-2 sm:gap-3 sm:p-3">
      <label className="flex min-h-11 min-w-11 shrink-0 cursor-pointer flex-col items-center justify-center gap-0.5 text-[11px] text-gray-600">
        <input type="checkbox" className="h-5 w-5 accent-emerald-600" checked={row.selected} disabled={locked}
          aria-label={`${label} ${name || row.recognizedProductName || ''} 이번 입고에 포함`}
          onChange={event => receipt.update(row.id, 'selected', event.target.checked)} />
        포함
      </label>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          {name || excluded
            ? <span className={`break-words font-semibold ${name ? 'text-gray-900' : 'text-gray-500'}`}>{name || row.recognizedProductName || '새 품목'}</span>
            : <input className="input min-h-9 w-40 max-w-full py-1 text-sm" value={row.ingredientName} maxLength={100} disabled={locked}
              aria-label={`${label} 표준 식재료명`} placeholder="표준 식재료명 입력" onChange={event => receipt.update(row.id, 'ingredientName', event.target.value)} />}
          <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ring-inset ${view.className}`}>{view.label}</span>
          {name && !excluded && <SourceTag source={row.sources?.ingredientName} />}
          {nonFood && <span className="rounded-full bg-gray-100 px-2 py-0.5 text-xs text-gray-600">비식품 추정</span>}
        </div>
        {row.recognizedProductName && <p className="mt-0.5 break-words text-xs text-gray-500">영수증 표기: {row.recognizedProductName}</p>}
        {!excluded && <div className="mt-2 flex flex-wrap items-center gap-2">
          <input className="input min-h-9 w-20 py-1 text-sm sm:w-24" inputMode="decimal" value={row.quantity} disabled={locked}
            aria-label={`${label} 입고 수량`} placeholder="수량" onChange={event => receipt.update(row.id, 'quantity', event.target.value)} />
          <select className="input min-h-9 w-20 py-1 text-sm sm:w-24" value={row.unit} disabled={locked} aria-label={`${label} 입고 단위`}
            onChange={event => receipt.update(row.id, 'unit', event.target.value)}>
            <option value="">단위</option>{STOCK_IN_UNITS.map(unit => <option key={unit}>{unit}</option>)}
          </select>
          <SourceTag source={row.sources?.quantity} />
        </div>}
        {!excluded && (showName || showWeight || showQuantity) && <div className="mt-2 flex flex-wrap gap-2">
          {showName && <CandidateChip label={`이름 ${row.ingredientCandidateName}`} hint="상품 유형으로 추정한 이름입니다. 표준 사전과 일치하는지 확인해 주세요."
            disabled={locked} onApply={() => receipt.applyCandidate(row.id, 'name')} />}
          {showWeight && <CandidateChip label={`${row.weightCandidate.quantity}${row.weightCandidate.unit} (포장 표시 중량)`}
            hint="보조 OCR이 다시 읽은 포장 중량입니다. 구매 묶음 전체의 입고량인지 확인해 주세요." disabled={locked} onApply={() => receipt.applyCandidate(row.id, 'weight')} />}
          {showQuantity && <CandidateChip label={`${row.quantityCandidate.quantity}${row.quantityCandidate.unit}`} hint={row.quantityCandidate.reason}
            disabled={locked} onApply={() => receipt.applyCandidate(row.id, 'quantity')} />}
        </div>}
        {showQuantity && !excluded && <p className="mt-1 break-words text-xs text-amber-800">{row.quantityCandidate.reason}</p>}
        {issues.length > 0 && <p className="mt-1 break-words text-xs font-medium text-amber-800">입력 필요: {issues.join(' · ')}</p>}
      </div>
      <button type="button" onClick={() => receipt.toggleEdit(row.id)} disabled={locked} aria-expanded={editing} aria-controls={editorId}
        aria-label={`${label} 상세 ${editing ? '접기' : '수정'}`} className="btn-secondary min-h-11 min-w-11 shrink-0 px-3 text-sm">
        {editing ? <><ChevronUp className="h-4 w-4" aria-hidden="true" /><span className="ml-1 hidden sm:inline">접기</span></>
          : <><Pencil className="h-4 w-4" aria-hidden="true" /><span className="ml-1 hidden sm:inline">상세</span></>}
      </button>
    </div>
    {editing && <ReceiptItemEditor id={editorId} row={row} index={index} locked={locked} receipt={receipt} />}
  </li>
}
