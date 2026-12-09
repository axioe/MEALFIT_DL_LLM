import test from 'node:test'
import assert from 'node:assert/strict'
import { readdirSync, readFileSync } from 'node:fs'

// public/ 바로 아래 폴더가 화면 주소와 같으면, 운영 nginx(try_files $uri $uri/ /index.html)가
// 새로고침 요청을 그 폴더로 처리해 403이 난다 (public/workout/ 때문에 /workout 새로고침 403이 난 적 있음).
test('public 폴더 이름은 화면 주소 첫 마디와 겹치지 않는다', () => {
  const publicDir = new URL('../public/', import.meta.url)
  const folders = readdirSync(publicDir, { withFileTypes: true }).filter((entry) => entry.isDirectory()).map((entry) => entry.name)
  const router = readFileSync(new URL('../src/routes/router.jsx', import.meta.url), 'utf8')
  const routeHeads = [...router.matchAll(/path:\s*'\/([^/':]+)/g)].map((match) => match[1])

  assert.ok(routeHeads.includes('workout'), '라우터에서 화면 주소를 읽지 못했다')
  assert.deepEqual(folders.filter((name) => routeHeads.includes(name)), [])
})
