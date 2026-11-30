// MealFit 블랙박스 테스트 설정
// - api: 화면 없이 HTTP로 경계값·권한·추천 결과를 확인
// - ui : 실제 Chrome으로 화면을 조작 (설치된 Chrome 사용 → 브라우저 내려받기 없음)
// 실행 전제: 백엔드(E2E_API_URL)와 프런트 개발 서버(E2E_WEB_URL)가 떠 있어야 한다. 실행 방법은 README.md
import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests',
  globalSetup: './global-setup.js',
  timeout: 90_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  outputDir: 'results/artifacts',
  reporter: [['list'], ['html', { outputFolder: 'results/html', open: 'never' }], ['json', { outputFile: 'results/results.json' }]],
  use: {
    baseURL: process.env.E2E_WEB_URL ?? 'http://localhost:15173',
    channel: 'chrome',
    locale: 'ko-KR',
    timezoneId: 'Asia/Seoul',
    screenshot: 'on',
    trace: 'retain-on-failure',
    viewport: { width: 1440, height: 900 },
  },
  projects: [
    { name: 'api', testMatch: /api\/.*\.spec\.js/ },
    { name: 'ui', testMatch: /ui\/.*\.spec\.js/ },
  ],
})
