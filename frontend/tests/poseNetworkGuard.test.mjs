import test from 'node:test'
import assert from 'node:assert/strict'
import { guardPoseFetch, isBlockedPoseRequest } from '../src/models/poseNetworkGuard.js'

test('MediaPipe 사용 통계 주소만 막는다', () => {
  assert.equal(isBlockedPoseRequest('https://odml.pa.googleapis.com/v1/log'), true)
  assert.equal(isBlockedPoseRequest(new URL('https://ODML.pa.googleapis.com/v1/log')), true)
  assert.equal(isBlockedPoseRequest({ url: 'https://odml.pa.googleapis.com/v1/log' }), true)
  assert.equal(isBlockedPoseRequest('/api/v1/workout/pose-analyses'), false)
  assert.equal(isBlockedPoseRequest('/models/pose/pose_landmarker_heavy.task'), false)
  assert.equal(isBlockedPoseRequest('https://example.com/odml.pa.googleapis.com'), false)
  assert.equal(isBlockedPoseRequest('blob:http://localhost:5173/abc'), false)
  assert.equal(isBlockedPoseRequest(undefined), false)
})

test('막는 주소는 네트워크로 보내지 않고 거부, 나머지는 그대로 보낸다', async () => {
  const calls = []
  const fake = async (input, init) => { calls.push([input, init]); return 'ok' }
  const guarded = guardPoseFetch(fake)
  await assert.rejects(guarded('https://odml.pa.googleapis.com/v1/log', { method: 'POST' }), TypeError)
  assert.equal(calls.length, 0)
  assert.equal(await guarded('/api/v1/workout/pose-analyses', { method: 'POST' }), 'ok')
  assert.deepEqual(calls, [['/api/v1/workout/pose-analyses', { method: 'POST' }]])
})

test('여러 번 불러도 한 번만 감싼다', () => {
  const guarded = guardPoseFetch(async () => 'ok')
  assert.equal(guardPoseFetch(guarded), guarded)
  assert.equal(guardPoseFetch(undefined), undefined)
})
