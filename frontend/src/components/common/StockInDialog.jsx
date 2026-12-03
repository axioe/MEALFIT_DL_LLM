import { today } from '@/lib/date'
import { useStockInRecommendation } from '@/hooks/useStockInRecommendation'
import { stockInExpiryBody, stockInGuidanceMessage } from '@/models/stockInRecommendation'
import { useEffect, useId, useRef, useState } from 'react'
import { PackagePlus, X } from 'lucide-react'
import { getErrorMessage } from '@/api/client'
import { useStockIn } from '@/hooks/useInventory'
import { STORAGE_LOCATION } from '@/lib/enums'
import { STORAGE_LABEL } from '@/lib/labels'
import { buildStockInBody, STOCK_IN_INITIAL_FORM as INITIAL_FORM, STOCK_IN_UNITS as UNITS, validateStockInForm as validateForm } from '@/models/inventoryForm'


// 전달한 이름만 초기값으로 사용하고 기존 수동 등록 기본값은 유지함.
export function StockInDialog({ onClose, onSuccess, initialIngredientName = '' }) {
  const dialogRef = useRef(null)
  const submitLock = useRef(false)
  const lastSubmission = useRef(null)
  const id = useId()
  const [form, setForm] = useState(() => ({ ...INITIAL_FORM, ingredientName: initialIngredientName, stockedOn: today() }))
  const [errors, setErrors] = useState({})
  const stockIn = useStockIn()
  const recommendation = useStockInRecommendation(form)

  useEffect(() => {
    const dialog = dialogRef.current
    dialog.showModal()
    return () => dialog.close()
  }, [])

  function updateField(event) {
    const { name, value } = event.target
    setForm((current) => ({ ...current, [name]: value }))
    setErrors((current) => ({ ...current, [name]: undefined }))
    if (stockIn.isError) stockIn.reset()
  }

  async function handleSubmit(event) {
    event.preventDefault()
    if (submitLock.current) return
    const nextErrors = validateForm({ ...form, expiryDate: recommendation.mode === 'manual' ? form.expiryDate : '' })
    if (form.stockedOn && (!/^\d{4}-\d{2}-\d{2}$/.test(form.stockedOn) || form.stockedOn > today()))
      nextErrors.stockedOn = '입고일을 오늘 또는 이전 날짜로 입력해 주세요.'
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0) {
      const firstField = Object.keys(nextErrors)[0]
      if (['minStockQty', 'memo'].includes(firstField)) dialogRef.current.querySelector('details').open = true
      dialogRef.current.querySelector(`[name="${firstField}"]`)?.focus()
      return
    }
    submitLock.current = true
    try {
      const body = { ...buildStockInBody({ ...form, expiryDate: '' }),
        ...(form.stockedOn && { stockedOn: form.stockedOn, stockInSource: 'DIRECT' }),
        ...stockInExpiryBody(recommendation.mode, recommendation.result, form.expiryDate) }
      const serialized = JSON.stringify(body)
      if (lastSubmission.current?.serialized !== serialized)
        lastSubmission.current = { serialized, clientRequestId: crypto.randomUUID() }
      const result = await stockIn.mutateAsync({ ...body, clientRequestId: lastSubmission.current.clientRequestId })
      onSuccess(result)
    } catch {
      // 등록 실패 시 입력값을 유지한다.
    } finally {
      submitLock.current = false
    }
  }

  function fieldProps(name) {
    return {
      id: `${id}-${name}`, name, value: form[name], onChange: updateField,
      'aria-invalid': Boolean(errors[name]),
      'aria-describedby': errors[name] ? `${id}-${name}-error` : undefined,
      className: 'input min-h-11',
    }
  }

  function fieldError(name) {
    return errors[name] ? <p id={`${id}-${name}-error`} className="mt-1 text-xs text-rose-700">{errors[name]}</p> : null
  }

  return (
    <dialog ref={dialogRef} aria-labelledby={`${id}-title`} aria-describedby={`${id}-description`}
      onCancel={(event) => { event.preventDefault(); if (!stockIn.isPending) onClose() }}
      className="fixed inset-0 m-auto max-h-[90dvh] w-[calc(100%-2rem)] max-w-3xl overflow-y-auto overscroll-contain rounded-2xl border border-gray-200 bg-white p-5 text-gray-900 shadow-xl backdrop:bg-black/40 md:p-6">
      <div className="mb-4 flex items-center justify-between gap-2 border-b border-gray-100 pb-3">
        <h3 id={`${id}-title`} className="flex items-center gap-2 text-base font-bold"><PackagePlus aria-hidden="true" className="h-5 w-5 text-emerald-600" />재료 등록</h3>
        <button type="button" aria-label="등록 폼 닫기" disabled={stockIn.isPending} onClick={onClose} className="flex h-11 w-11 shrink-0 cursor-pointer items-center justify-center rounded-xl text-gray-500 hover:bg-gray-100 disabled:cursor-not-allowed"><X aria-hidden="true" className="h-5 w-5" /></button>
      </div>
      <p id={`${id}-description`} className="mb-5 text-xs leading-5 text-gray-500">넣을 재료를 고른 뒤 실제 수량과 보관 위치를 확인하세요.</p>
      <form onSubmit={handleSubmit} noValidate aria-busy={stockIn.isPending}>
        <fieldset disabled={stockIn.isPending} className="min-w-0 space-y-4 disabled:opacity-70">
          <div className="mf-stock-grid"><section className="mf-stack"><h4 className="mf-section-title">어떤 재료를 넣을까요?</h4><div>
            <label htmlFor={`${id}-ingredientName`} className="label">식재료명 *</label>
            <input {...fieldProps('ingredientName')} required maxLength={100} placeholder="예: 두부, 달걀, 양파" autoComplete="off" />
            {fieldError('ingredientName')}</div>
            <div><p className="mf-label">자주 쓰는 재료</p><div className="flex flex-wrap gap-2">{[['두부','모'],['달걀','개'],['양파','개'],['대파','g']].map(([name, unit]) => <button className="mf-chip" key={name} type="button" aria-pressed={form.ingredientName === name} onClick={() => { setForm(old => ({ ...old, ingredientName: name, unit })); setErrors({}); stockIn.reset() }}>{name}</button>)}</div></div>
            </section><section className="mf-stack"><h4 className="mf-section-title">{form.ingredientName || '등록할 재료'}</h4>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor={`${id}-quantity`} className="label">수량 *</label>
              <input {...fieldProps('quantity')} type="number" inputMode="decimal" required min="0.001" max="999999999.999" step="0.001" placeholder="예: 300" />
              {fieldError('quantity')}
            </div>
            <div>
              <label htmlFor={`${id}-unit`} className="label">단위 *</label>
              <select {...fieldProps('unit')} required>{UNITS.map((unit) => <option key={unit} value={unit}>{unit}</option>)}</select>
              {fieldError('unit')}
            </div>
          </div>
          <div>
            <label htmlFor={`${id}-storageLocation`} className="label">보관 위치 *</label>
            <select {...fieldProps('storageLocation')} required>{Object.values(STORAGE_LOCATION).map((value) => <option key={value} value={value}>{STORAGE_LABEL[value]}</option>)}</select>
            {fieldError('storageLocation')}
          </div>
          <div>
            <label htmlFor={`${id}-stockedOn`} className="label">입고일</label>
            <input {...fieldProps('stockedOn')} type="date" max={today()} />
            {fieldError('stockedOn')}
            <p className="mt-1 text-xs text-gray-500">오늘 날짜로 시작합니다. 실제 넣은 날이 다르면 수정해 주세요.</p>
          </div>
          <section aria-label="기한 선택" className="space-y-3 rounded-xl border border-emerald-100 bg-emerald-50/40 p-3">
            {recommendation.loading ? <p role="status" className="text-sm">권장 보관 정보를 확인하고 있습니다.</p>
              : recommendation.available ? <>
                <p className="font-semibold">권장 보관 날짜: {recommendation.result.recommendedDate}</p>
                <details className="text-xs"><summary className="cursor-pointer font-semibold">보관 기준 및 주의사항</summary>
                  <ul className="mt-2 list-disc space-y-1 pl-4">{recommendation.result.conditions.map(text => <li key={text}>{text}</li>)}</ul>
                </details>
                <p className="text-xs text-gray-600">위 기준과 실제 상태가 다르거나 확인하기 어려우면 직접 입력해 주세요. 제품에 표시된 소비기한을 우선하며 식품 안전을 보장하지 않습니다.</p>
              </> : <>
                <p className="text-sm">{stockInGuidanceMessage(recommendation.result, form.ingredientName)}</p>
                {recommendation.result?.conditions?.length > 0 && <details className="text-xs"><summary className="cursor-pointer font-semibold">보관 기준 및 주의사항</summary>
                  <ul className="mt-2 list-disc space-y-1 pl-4">{recommendation.result.conditions.map(text => <li key={text}>{text}</li>)}</ul>
                </details>}
              </>}
            <div className="flex flex-wrap gap-3 text-sm">
              {recommendation.available && <label><input type="radio" name="expiryChoice" value="recommended"
                checked={recommendation.mode === 'recommended'} onChange={() => { setForm(old => ({ ...old, expiryDate: '' })); recommendation.select('recommended') }} /> 권장 날짜 사용</label>}
              <label><input type="radio" name="expiryChoice" value="manual" checked={recommendation.mode === 'manual'}
                onChange={() => recommendation.select('manual')} /> 소비기한 직접 입력</label>
            </div>
            {recommendation.mode === 'manual' ? <div>
              <label htmlFor={`${id}-expiryDate`} className="label">소비기한 (선택)</label>
              <input {...fieldProps('expiryDate')} type="date" />{fieldError('expiryDate')}
              <p className="mt-1 text-xs text-gray-500">모르면 비워 두셔도 됩니다.</p>
            </div> : <p className="text-xs">아래 등록 버튼을 누르면 보관 기준을 확인하고 권장 날짜 사용에 동의한 것으로 기록됩니다.</p>}
          </section>
          <details className="mf-options"><summary>최소 유지 수량·메모</summary><div>
            <label htmlFor={`${id}-minStockQty`} className="label">최소 유지 수량 <span className="font-normal text-gray-500">(선택)</span></label>
            <input {...fieldProps('minStockQty')} type="number" inputMode="decimal" min="0" max="999999999.999" step="0.001" placeholder="미입력 시 0" />
            {fieldError('minStockQty')}
            <p className="mt-1 text-xs text-gray-500">위에서 선택한 단위({form.unit})로 입력해 주세요.</p>
          </div>
          <div>
            <label htmlFor={`${id}-memo`} className="label">메모 <span className="font-normal text-gray-500">(선택)</span></label>
            <textarea {...fieldProps('memo')} rows={2} maxLength={255} placeholder="보관할 때 참고할 내용을 적어 주세요." />
            {fieldError('memo')}
          </div></details></section></div>
          <p className="text-xs text-gray-500">수량은 소수 셋째 자리까지 입력할 수 있습니다.</p>
          {stockIn.isError && <p role="alert" className="whitespace-pre-wrap break-all rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{getErrorMessage(stockIn.error)}</p>}
          <div className="flex justify-end gap-2 border-t border-gray-100 pt-4">
            <button type="button" onClick={onClose} className="btn-secondary min-h-11">취소</button>
            <button type="submit" className="btn-primary min-h-11">{stockIn.isPending ? '저장 중...' : recommendation.mode === 'recommended' ? '권장 날짜로 입고 저장' : form.ingredientName && form.quantity ? form.ingredientName + ' ' + form.quantity + form.unit + ' 등록하기' : '등록하기'}</button>
          </div>
        </fieldset>
      </form>
    </dialog>
  )
}
