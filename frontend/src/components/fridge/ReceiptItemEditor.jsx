import { receiptMappingLabel } from '@/models/receipt'
import { STORAGE_LOCATION } from '@/lib/enums'
import { STORAGE_LABEL } from '@/lib/labels'

// 선택한 한 품목의 나머지 입고 입력과 OCR 참고 정보를 보여 줌. 이름·수량·단위·후보는 목록 줄에서 바로 수정함. 자동 저장하지 않음
export function ReceiptItemEditor({ id, row, index, locked, receipt }) {
  const set = field => event => receipt.update(row.id, field, event.target.value)
  return <fieldset id={id} disabled={locked} className="min-w-0 border-t border-gray-100 p-3 pt-3">
    <legend className="sr-only">품목 {index + 1} 상세 수정</legend>
    <div className="grid min-w-0 grid-cols-1 gap-3 sm:grid-cols-2">
      <label className="min-w-0 text-sm">표준 식재료명 *<input className="input mt-1 w-full" value={row.ingredientName} maxLength={100} onChange={set('ingredientName')} placeholder="예: 우유, 감자" /></label>
      <label className="min-w-0 text-sm">추가 상품 정보 (괄호 표시용)<input className="input mt-1 w-full" value={row.productName} maxLength={100} onChange={set('productName')} /></label>
      <label className="min-w-0 text-sm">보관 위치 *<select className="input mt-1 w-full" value={row.storageLocation} onChange={set('storageLocation')}>{Object.values(STORAGE_LOCATION).map(value => <option key={value} value={value}>{STORAGE_LABEL[value]}</option>)}</select></label>
      <label className="min-w-0 text-sm">소비기한 (비워 두기 가능)<input className="input mt-1 w-full" type="date" value={row.expiryDate} onChange={set('expiryDate')} /></label>
      <label className="min-w-0 text-sm">상품 표시 중량·용량 (참고)<input className="input mt-1 w-full" value={row.netQuantity} inputMode="decimal" onChange={set('netQuantity')} placeholder={row.netUnit || '표시된 값만 입력'} /></label>
      <label className="min-w-0 text-sm">최소 유지량 (선택)<input className="input mt-1 w-full" value={row.minStockQty} inputMode="decimal" onChange={set('minStockQty')} /></label>
      <label className="min-w-0 text-sm sm:col-span-2">사용자 메모 (선택)<textarea className="input mt-1 w-full" value={row.memo} maxLength={255} onChange={set('memo')} /></label>
    </div>
    <p className="mt-3 break-words text-sm font-semibold">저장될 이름: {row.ingredientName || '식재료명 미입력'}{row.productName ? ` (${row.productName})` : ''} — {row.quantity || '수량 확인 필요'}{row.unit}</p>
    <details className="mt-3 rounded-xl bg-gray-50 p-3 text-xs leading-5 text-gray-600">
      <summary className="min-h-11 cursor-pointer content-center font-semibold text-gray-700">인식 상세 정보</summary>
      <p className="break-words">{receiptMappingLabel(row)}</p>
      <p>{row.quantityStatus === 'PROPOSED' ? '영수증 규격·구매 수량으로 계산한 수량입니다. 다르면 고쳐 주세요.' : '구매 수량·총량이 불확실하거나 수동 입력한 품목입니다.'}</p>
      <p>포장당 개수: {row.packageCount ?? '미확인'} · 구매 묶음: {row.purchaseQuantity ?? '미확인'}{row.purchaseUnit ?? ''}</p>
      <p>표시 중량 단위: {row.netUnit || '미확인'} · 금액: {row.price ?? '미확인'}</p>
      <p>문자 신뢰도: {row.textConfidence == null ? '수동 입력' : `${Math.round(row.textConfidence * 100)}%`} (상품·수량 정답 확률이 아님)</p>
    </details>
    <button type="button" className="btn-secondary mt-3 min-h-11 w-full sm:w-auto" onClick={() => receipt.toggleEdit(row.id)}>상세 닫기</button>
  </fieldset>
}
