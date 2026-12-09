import { useEffect, useRef } from 'react'
import { useBodyLabelMap } from '@/hooks/useBodyLabelMap'
import { muscleLayerPixels } from '@/models/workout'

function BodyView({ src, labelSrc, alt, highlight }) {
  const canvas = useRef(null)
  const labels = useBodyLabelMap(labelSrc)
  useEffect(() => {
    const target = canvas.current
    if (!target || !labels) return
    target.width = labels.width
    target.height = labels.height
    target.getContext('2d').putImageData(new ImageData(muscleLayerPixels(labels.data, highlight), labels.width, labels.height), 0, 0)
  }, [labels, highlight])
  return <div className="relative w-1/2">
    <img className="block h-auto w-full" src={src} alt={alt} />
    <canvas ref={canvas} className="pointer-events-none absolute inset-0 h-full w-full" style={{ mixBlendMode: 'multiply' }} aria-hidden="true" />
  </div>
}

/** [운동근육] 앞·뒤 근육 그림. highlight: { 근육: 'PRIMARY' | 'SECONDARY' }. 색은 그림의 근육 윤곽선 안쪽만 칠한다 (참고용 표시) */
export function BodyMuscleMap({ highlight }) {
  return <div className="mx-auto flex max-w-xs items-start gap-1">
    <BodyView src="/body-map/body-front.webp" labelSrc="/body-map/body-front-muscles.png" alt="몸 앞쪽 근육 그림" highlight={highlight} />
    <BodyView src="/body-map/body-back.webp" labelSrc="/body-map/body-back-muscles.png" alt="몸 뒤쪽 근육 그림" highlight={highlight} />
  </div>
}
