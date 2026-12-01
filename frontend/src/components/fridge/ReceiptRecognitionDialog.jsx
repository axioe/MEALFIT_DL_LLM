import { inventoryProductLabel } from '@/models/inventoryMemo'
import { receiptRowIssues, receiptRowTitle } from '@/models/receipt'
import { useEffect, useId, useRef } from 'react'
import { X } from 'lucide-react'
import { useReceiptRecognition } from '@/hooks/useReceiptRecognition'
import { ReceiptItemRow } from '@/components/fridge/ReceiptItemRow'

// 영수증 사진 → 품목 목록 확인(한 품목씩 수정) → 등록 가능 품목만 입고하는 대화상자
export function ReceiptRecognitionDialog({ onClose }) {
  const ref = useRef(null)
  const id = useId()
  const receipt = useReceiptRecognition()
  useEffect(() => { const dialog = ref.current; dialog.showModal(); return () => dialog.close() }, [])
  const locked = receipt.busy || Boolean(receipt.pending)
  const { ready, needsCheck, excluded } = receipt.groups
  const hasRows = receipt.rows.length > 0
  return <dialog ref={ref} aria-labelledby={`${id}-title`}
    onCancel={event => { event.preventDefault(); if (!receipt.saving) onClose() }}
    className="fixed inset-0 m-auto max-h-[90dvh] w-[calc(100%-1rem)] max-w-3xl overflow-y-auto overflow-x-hidden rounded-2xl border border-gray-200 bg-white p-0 text-gray-900 shadow-xl backdrop:bg-black/40">
    <div className="p-4 md:p-6">
      <div className="mb-4 flex items-center justify-between gap-3"><h2 id={`${id}-title`} className="font-bold">영수증으로 등록</h2>
        <button type="button" onClick={onClose} disabled={receipt.saving} aria-label="영수증 등록 닫기" className="btn-secondary min-h-11"><X className="h-4 w-4" /></button></div>
      <p className="mb-4 text-sm leading-6 text-gray-600">영수증은 메모리에서만 분석하고 저장하지 않습니다. 카드·회원 정보는 가리고 촬영해 주세요. 확인한 품목만 등록됩니다.</p>
      {receipt.pending && !receipt.saving && <p role="status" className="mb-3 rounded-xl bg-amber-50 p-3 text-sm">이전 저장 결과 확인이 필요합니다. 품목을 바꾸지 않고 같은 요청으로 다시 확인합니다. 새로고침 후에도 이 요청을 복원합니다.</p>}
      <label className="label" htmlFor={`${id}-image`}>영수증 JPEG·PNG (10MiB 이하)</label>
      <input id={`${id}-image`} type="file" accept="image/jpeg,image/png" capture="environment" disabled={locked}
        onChange={event => { const file = event.target.files?.[0]; event.target.value = ''; void receipt.select(file) }} className="input min-h-11 w-full max-w-full text-sm" />
      {receipt.selection && <p role="status" className="mt-2 text-xs text-emerald-700">영수증 사진 선택 완료 · 아래에서 분석할 수 있습니다.</p>}
      {receipt.selection && <img src={receipt.selection.preview} alt="선택한 영수증 미리보기" className={`mt-3 w-full rounded-xl bg-gray-50 object-contain ${hasRows ? 'max-h-32' : 'max-h-64'}`} />}
      <button type="button" onClick={receipt.recognize} disabled={!receipt.selection || locked} className="btn-primary mt-3 min-h-11 w-full">{receipt.busy && !receipt.saving ? '영수증 확인 중...' : '영수증 분석하기'}</button>
      {receipt.error && <p role="alert" className="mt-3 whitespace-pre-wrap break-words rounded-xl bg-rose-50 p-3 text-sm text-rose-800">{receipt.error}</p>}
      {receipt.message && <p role="status" className="mt-3 rounded-xl bg-emerald-50 p-3 text-sm">{receipt.message}</p>}
      {receipt.savedLots.length > 0 && <ul className="mt-3 space-y-1 rounded-xl bg-emerald-50 p-3 text-sm" aria-label="품목별 입고 결과">
        {receipt.savedLots.map(lot => <li key={lot.id} className="break-words">{inventoryProductLabel(lot)} · {lot.quantity}{lot.unit} · 저장 완료</li>)}
      </ul>}
      {receipt.info && <div className="mt-4 text-sm leading-6">
        <p>구매일: {receipt.info.purchaseDate ?? '확인되지 않음'}</p>
        {receipt.info.status !== 'SUCCESS' && <p>품목을 찾지 못했습니다. 선명하게 다시 촬영하거나 직접 추가해 주세요.</p>}
        {receipt.info.warnings?.map((warning, index) => <p key={index} role="status" className="mt-2 break-words text-xs text-amber-800">{warning}</p>)}
      </div>}
      {hasRows && <section className="mt-4" aria-labelledby={`${id}-items`}>
        <div className="mb-2 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
          <h3 id={`${id}-items`} className="text-sm font-bold">인식한 품목 {receipt.rows.length}개</h3>
          <p className="text-xs text-gray-500">영수증에서 확인된 값은 미리 입력했습니다. 틀린 값만 고쳐 주세요.</p>
        </div>
        <details className="mb-3 rounded-xl bg-gray-50 px-3 text-xs leading-5 text-gray-600">
          <summary className="min-h-11 cursor-pointer content-center font-semibold text-gray-700">상태 안내</summary>
          <ul className="space-y-1 pb-3">
            <li><b className="text-sky-800">영수증 값</b>: 파서가 규격·구매 수량 근거로 확정한 값입니다(kg·L은 g·mL로 환산). <b className="text-amber-800">점선 후보</b>는 추정값이라 눌러서 확인해야 입력됩니다. 원문 규격이 깨진 경우(예: 서울우유1나, 양파15&lt;9)는 보조 OCR로 다시 읽어 채우고 <b className="text-amber-900">보조 OCR 재인식 · 확인</b> 표시를 붙입니다. 다시 읽지 못하면 비워 둡니다.</li>
            <li><b className="text-emerald-700">등록 가능</b>: 표준 식재료명·수량·단위가 모두 입력된 체크 품목. 그래도 등록 전 값을 확인해 주세요.</li>
            <li><b className="text-amber-800">확인 필요</b>: 체크했지만 빈 값이 있는 품목. 자동 등록하지 않으며 수정 후 등록 가능으로 바뀝니다.</li>
            <li><b className="text-gray-700">제외</b>: 체크를 해제한 품목. 비식품으로 추정되면 처음부터 제외되며 다시 체크할 수 있습니다.</li>
            <li>수량은 규격·구매 수량이 명확할 때만 제안하며, 표준 사전에 없는 이름은 레시피 재료와 연결되지 않을 수 있습니다. 누락 품목·할인·반품은 직접 확인해 주세요.</li>
          </ul>
        </details>
        <ul className="space-y-2" aria-label="인식한 품목 목록">
          {receipt.rows.map((row, index) => <ReceiptItemRow key={row.id} row={row} index={index} editing={receipt.editingId === row.id} locked={locked} receipt={receipt} />)}
        </ul>
      </section>}
      <button type="button" onClick={receipt.add} disabled={locked || receipt.rows.length >= 50} className="btn-secondary mt-3 min-h-11">누락 품목 직접 추가</button>
    </div>
    {(hasRows || receipt.pending) && <div className="sticky bottom-0 border-t border-gray-200 bg-white/95 p-4 backdrop-blur md:px-6">
      {!receipt.pending && <p className="mb-2 flex flex-wrap gap-x-3 gap-y-1 text-sm" aria-live="polite">
        <span className="font-semibold text-emerald-700">등록 가능 {ready.length}</span>
        <span className={needsCheck.length ? 'font-semibold text-amber-800' : 'text-gray-500'}>확인 필요 {needsCheck.length}</span>
        <span className="text-gray-500">제외 {excluded.length}</span>
      </p>}
      {receipt.reviewing && <div role="alertdialog" aria-labelledby={`${id}-review`} className="mb-3 rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm">
        <p id={`${id}-review`} className="font-semibold">확인 필요 {needsCheck.length}개는 이번에 등록되지 않습니다.</p>
        <ul className="mt-1 max-h-28 list-disc overflow-y-auto pl-5 text-xs leading-5">
          {needsCheck.map(row => <li key={row.id} className="break-words">{receiptRowTitle(row)} — {receiptRowIssues(row).join('·')} 미입력</li>)}
        </ul>
        <p className="mt-1 text-xs">빠진 품목은 목록에 남아 수정 후 이어서 등록할 수 있습니다.</p>
        <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
          <button type="button" className="btn-secondary min-h-11" onClick={receipt.cancelReview}>돌아가서 수정</button>
          <button type="button" className="btn-primary min-h-11" onClick={() => void receipt.submit()}>{ready.length}개만 입고</button>
        </div>
      </div>}
      {!receipt.pending && !receipt.reviewing && <label className="mb-2 flex min-h-11 items-center gap-2 text-sm"><input type="checkbox" className="h-5 w-5 shrink-0 accent-emerald-600" checked={receipt.confirmed} disabled={locked || !ready.length} onChange={e => receipt.setConfirmed(e.target.checked)} />등록 가능 품목의 이름·수량·단위·기한을 확인했습니다.</label>}
      {!receipt.reviewing && <button type="button" onClick={receipt.requestSubmit}
        disabled={receipt.busy || (!receipt.pending && (!receipt.confirmed || !ready.length))} className="btn-primary min-h-11 w-full">
        {receipt.saving ? '입고 확인 중...' : receipt.pending ? '같은 요청으로 저장 결과 확인' : `등록 가능 ${ready.length}개 입고하기`}</button>}
      <p className="mt-2 text-xs leading-5 text-gray-500">한 번에 저장하며 하나라도 실패하면 전체가 취소됩니다. 응답이 끊겨도 같은 요청으로 확인해 중복 입고를 막습니다.</p>
    </div>}
  </dialog>
}
