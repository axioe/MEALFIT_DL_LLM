// 테스트 계정 준비: 회원가입 → (메일 발송은 범위 밖이라) 로컬 테스트 DB에서 이메일 인증 완료 처리 → 로그인
// 계정 정보는 .auth/users.json 에만 저장한다 (git 제외).
import { execFileSync } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { mkdirSync, writeFileSync } from 'node:fs'

const API = process.env.E2E_API_URL ?? 'http://localhost:18080'
export const ROLES = ['alg', 'ui1', 'rc1', 'rc2', 'rc3', 'rc4', 'rc5', 'ra', 'srch', 'other', 'dashboard', 'weight', 'quick',
  'wo', 'wonew', 'wosafe', 'wopain', 'wolog', 'wofit', 'woui', 'wouisafe', 'pose']
const DOMAIN = 'e2e.mealfit.test'

async function waitForApi() {
  for (let i = 0; i < 90; i++) {
    try {
      const r = await fetch(`${API}/api/v1/allergens`)
      if (r.status === 401) return
    } catch { /* 아직 기동 중 */ }
    await new Promise((ok) => setTimeout(ok, 2000))
  }
  throw new Error(`백엔드(${API})가 응답하지 않습니다`)
}

function markVerified() {
  const jar = process.env.E2E_H2_JAR
  const url = process.env.E2E_H2_URL
  if (!jar || !url) throw new Error('E2E_H2_JAR, E2E_H2_URL 이 필요합니다 (README 참고)')
  execFileSync('java', ['-cp', jar, 'org.h2.tools.Shell', '-url', url, '-user', 'sa', '-password', '',
    '-sql', `UPDATE users SET email_verified = TRUE, email_verified_at = CURRENT_TIMESTAMP WHERE email LIKE '%@${DOMAIN}'`])
}

export default async function globalSetup() {
  console.log('[setup] 백엔드 확인'); await waitForApi()
  const run = Date.now().toString(36)
  const password = `E2e!${randomBytes(9).toString('base64url')}`
  const users = {}
  for (const role of ROLES) {
    const email = `${role}.${run}@${DOMAIN}`
    const r = await fetch(`${API}/api/v1/auth/signup`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password, nickname: `e2e-${role}` }),
    })
    if (r.status !== 201) throw new Error(`회원가입 실패 ${role}: ${r.status} ${await r.text()}`)
    users[role] = { email, password }
  }
  console.log('[setup] 회원가입 완료 → 이메일 인증 처리'); markVerified(); console.log('[setup] 인증 처리 완료')
  for (const role of ROLES) {
    const r = await fetch(`${API}/api/v1/auth/login`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email: users[role].email, password }),
    })
    if (r.status !== 200) throw new Error(`로그인 실패 ${role}: ${r.status} ${await r.text()}`)
    users[role].token = (await r.json()).accessToken
  }
  mkdirSync('.auth', { recursive: true })
  writeFileSync('.auth/users.json', JSON.stringify(users, null, 2))
}
