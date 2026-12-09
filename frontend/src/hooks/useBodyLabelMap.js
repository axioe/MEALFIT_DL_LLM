import { useEffect, useState } from 'react'

/**
 * [운동근육] 근육 라벨 지도 PNG를 한 번 읽어 { width, height, data(RGBA 바이트) }로 돌려준다.
 * 못 읽으면 null로 남아 그림만 보인다.
 */
export function useBodyLabelMap(src) {
  const [map, setMap] = useState(null)
  useEffect(() => {
    let alive = true
    const image = new Image()
    image.onload = () => {
      if (!alive) return
      const canvas = document.createElement('canvas')
      canvas.width = image.naturalWidth
      canvas.height = image.naturalHeight
      const context = canvas.getContext('2d', { willReadFrequently: true })
      context.drawImage(image, 0, 0)
      setMap({ width: canvas.width, height: canvas.height, data: context.getImageData(0, 0, canvas.width, canvas.height).data })
    }
    image.src = src
    return () => { alive = false }
  }, [src])
  return map
}
