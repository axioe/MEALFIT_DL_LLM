// [자세판별] MediaPipe tasks-vision 1.2.2는 사용 통계를 Google 로그 서버(odml.pa.googleapis.com)로 보낸다.
// 끄는 옵션이 없어서, 자세 판별 화면에서는 이 주소로 가는 fetch만 네트워크에 내보내지 않고 실패로 돌려준다.
// (QA-35 / NFR-SEC-05: 자세 판별 중 외부 호출 0건) 다른 주소의 요청은 그대로 통과시킨다. React·API import 금지.

/** 막는 호스트 (MediaPipe 사용 통계 수집 서버) */
export const POSE_BLOCKED_HOSTS = Object.freeze(['odml.pa.googleapis.com'])

/** fetch 첫 인자(문자열·URL·Request)에서 주소 문자열을 꺼낸다 */
function requestUrl(input) {
  if (typeof input === 'string') return input
  if (input && typeof input.href === 'string') return input.href
  if (input && typeof input.url === 'string') return input.url
  return ''
}

/** 막아야 하는 주소인지. 상대 경로·잘못된 주소는 막지 않는다 */
export function isBlockedPoseRequest(input) {
  const url = requestUrl(input)
  if (!/^https?:\/\//i.test(url)) return false
  try {
    return POSE_BLOCKED_HOSTS.includes(new URL(url).hostname.toLowerCase())
  } catch {
    return false
  }
}

/** 막는 주소는 네트워크에 내보내지 않고 거부하는 fetch를 만든다. 이미 감싼 fetch는 다시 감싸지 않는다 */
export function guardPoseFetch(fetchImpl) {
  if (typeof fetchImpl !== 'function' || fetchImpl.poseGuarded) return fetchImpl
  const guarded = function poseGuardedFetch(input, init) {
    if (isBlockedPoseRequest(input)) return Promise.reject(new TypeError('MediaPipe 사용 통계 전송을 막았어요'))
    return fetchImpl.call(this, input, init)
  }
  guarded.poseGuarded = true
  return guarded
}
