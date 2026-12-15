/**
 * 端到端烟雾测试（仅开发期使用）：
 *   node e2e-smoke.mjs
 * 依赖 playwright-core（--no-save 安装）+ 本机 Chrome，无需下载浏览器。
 * 流程：登录管理员 → 后台各页面截图 → 进入 3D 展厅 → 点击“开启语音并进入漫游” → 截图
 * 输出：assets/tmp/e2e/*.png 与 console 日志
 */
import { chromium } from 'playwright-core'
import { mkdirSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'

const BASE = process.env.SMOKE_BASE || 'http://127.0.0.1:5173'
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const OUT = resolve(process.cwd(), '../assets/tmp/e2e')
mkdirSync(OUT, { recursive: true })

const logs = []
const shot = async (page, name) => {
  await page.screenshot({ path: resolve(OUT, name) })
  console.log('[shot]', name)
}

const browser = await chromium.launch({
  executablePath: CHROME,
  headless: true,
  args: [
    '--use-gl=angle',
    '--use-angle=swiftshader',
    '--enable-unsafe-swiftshader',
    '--ignore-gpu-blocklist',
    '--autoplay-policy=no-user-gesture-required',
    '--no-sandbox',
  ],
})
const context = await browser.newContext({ viewport: { width: 1440, height: 900 } })
const page = await context.newPage()
page.on('console', (m) => logs.push(`[console.${m.type()}] ${m.text()}`))
page.on('pageerror', (e) => logs.push(`[pageerror] ${e.message}`))
page.on('requestfailed', (r) => logs.push(`[requestfailed] ${r.url()} :: ${r.failure()?.errorText}`))

try {
  // 1. 登录页
  await page.goto(`${BASE}/login`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(600)
  await shot(page, '01_login.png')

  // 2. 管理员登录
  await page.fill('input[placeholder="请输入用户名"]', 'admin')
  await page.fill('input[placeholder="请输入密码"]', 'admin123')
  await page.click('button:has-text("进入星骸馆")')
  await page.waitForURL('**/admin/**', { timeout: 15000 })
  await page.waitForTimeout(1200)
  await shot(page, '02_admin_dashboard.png')

  // 3. 后台各页
  await page.goto(`${BASE}/admin/artifacts`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1000)
  await shot(page, '03_admin_artifacts.png')

  await page.goto(`${BASE}/admin/artifacts/1/edit`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1500)
  await shot(page, '04_admin_artifact_edit.png')

  await page.goto(`${BASE}/admin/audios`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1000)
  await shot(page, '05_admin_audios.png')

  await page.goto(`${BASE}/admin/users`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(900)
  await shot(page, '06_admin_users.png')

  // 4. 进入 3D 展厅
  await page.goto(`${BASE}/exhibition`, { waitUntil: 'domcontentloaded' })
  await page.waitForSelector('canvas', { timeout: 30000 })
  // 等待加载完成：出现“开启语音并进入漫游”提示，或已经自动进入（HUD 出现）
  await Promise.race([
    page.waitForSelector('button:has-text("开启语音并进入漫游")', { timeout: 90000 }),
    page.waitForSelector('text=点击展厅中的文物', { timeout: 90000 }),
    page.waitForSelector('text=展厅加载失败', { timeout: 90000 }),
  ])
  await page.waitForTimeout(1500)
  await shot(page, '07_exhibition_ready.png')

  const enterBtn = page.locator('button:has-text("开启语音并进入漫游")')
  if (await enterBtn.count()) {
    await enterBtn.first().click()
    await page.waitForTimeout(2000)
  }
  await shot(page, '08_exhibition_entered.png')
  // 模拟按住 W 向前走
  await page.keyboard.down('w')
  await page.waitForTimeout(1800)
  await page.keyboard.up('w')
  await page.waitForTimeout(800)
  await shot(page, '09_exhibition_walked.png')
  // 左移
  await page.keyboard.down('a')
  await page.waitForTimeout(900)
  await page.keyboard.up('a')
  await page.waitForTimeout(500)
  await shot(page, '10_exhibition_strafed.png')
} catch (err) {
  console.error('[smoke] ERROR:', err.message)
  logs.push(`[smoke-error] ${err.message}`)
  await shot(page, '99_error_state.png').catch(() => {})
} finally {
  writeFileSync(resolve(OUT, 'console.log'), logs.join('\n'), 'utf-8')
  console.log('--- console summary ---')
  for (const l of logs.filter((x) => /error|error|warn|MuseumEngine|\[smoke/.test(x))) console.log(l.slice(0, 300))
  await browser.close()
}
