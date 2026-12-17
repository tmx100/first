/**
 * 3D 展厅交互端到端脚本（开发期自检用）：
 *   node e2e-hall.mjs
 * 验证：引导语音提示 → 进入漫游（指针锁定）→ WASD 行走 → 选中文物（信息面板 + 讲解）
 *       → 按住 F 拾取并拖动 → 松开 F 放下 → B 破坏 → R 重置
 * 依赖 playwright-core（--no-save）+ 本机 Chrome；仅在 DEV 下通过 window.__museumEngine 驱动。
 */
import { chromium } from 'playwright-core'
import { mkdirSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'

const BASE = process.env.SMOKE_BASE || 'http://127.0.0.1:5173'
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const OUT = resolve(process.cwd(), '../assets/tmp/e2e')
mkdirSync(OUT, { recursive: true })

const logs = []
const browser = await chromium.launch({
  executablePath: CHROME,
  headless: true,
  args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--no-sandbox'],
})
const context = await browser.newContext({ viewport: { width: 1440, height: 900 } })
const page = await context.newPage()
page.on('console', (m) => {
  if (m.type() === 'error' || /MuseumEngine|FractureEffect|AudioManager/.test(m.text())) logs.push(`[console.${m.type()}] ${m.text()}`)
})
page.on('pageerror', (e) => logs.push(`[pageerror] ${e.message}`))
page.on('requestfailed', (r) => logs.push(`[requestfailed] ${r.url()} :: ${r.failure()?.errorText}`))

const shot = async (name) => {
  await page.screenshot({ path: resolve(OUT, name) })
  console.log('[shot]', name)
}
const camPos = () =>
  page.evaluate(() => {
    const e = window.__museumEngine
    // 相机位于 player.rig 内，玩家世界坐标以 rig.position 为准
    return e ? e.player.rig.position.toArray().map((v) => Math.round(v * 100) / 100) : null
  })
const locked = () => page.evaluate(() => document.pointerLockElement !== null)

try {
  // 1. 登录
  await page.goto(`${BASE}/login`, { waitUntil: 'networkidle' })
  const ADMIN_USER = process.env.SMOKE_ADMIN_USER || 'admin'
  const ADMIN_PASS = process.env.SMOKE_ADMIN_PASS || 'admin123'
  await page.fill('input[placeholder="请输入用户名"]', ADMIN_USER)
  await page.fill('input[placeholder="请输入密码"]', ADMIN_PASS)
  await page.click('button:has-text("进入星骸馆")')
  await page.waitForURL('**/admin/**', { timeout: 15000 })

  // 2. 进入展厅
  await page.goto(`${BASE}/exhibition`, { waitUntil: 'domcontentloaded' })
  await page.waitForSelector('canvas', { timeout: 30000 })
  await page.waitForFunction(() => !!window.__museumEngine && window.__museumEngine.started, null, { timeout: 90000 })
  await page.waitForTimeout(1500)

  const promptBtn = page.locator('button:has-text("开启语音并进入漫游")')
  const hasPrompt = await promptBtn.count()
  logs.push(`[test] guide prompt visible: ${hasPrompt > 0}`)
  await shot('11_prompt.png')

  if (hasPrompt > 0) {
    await promptBtn.first().click()
    await page.waitForTimeout(1200)
  }
  logs.push(`[test] pointer locked after enter: ${await locked()}`)
  await shot('12_entered.png')

  if (!(await locked())) {
    // 再尝试点击画布请求指针锁定
    await page.mouse.click(720, 450)
    await page.waitForTimeout(800)
    logs.push(`[test] pointer locked after canvas click: ${await locked()}`)
  }

  // 3. 行走测试
  const before = await camPos()
  await page.keyboard.down('w')
  await page.waitForTimeout(1300)
  await page.keyboard.up('w')
  await page.waitForTimeout(400)
  const afterW = await camPos()
  logs.push(`[test] cam before W: ${JSON.stringify(before)} → after W: ${JSON.stringify(afterW)}`)
  await shot('13_walked.png')

  // 4. 选中 1 号文物（零点核心）
  await page.evaluate(() => window.__museumEngine.selectArtifact(1))
  await page.waitForTimeout(1400)
  await shot('14_selected.png')

  // 5. 按住 F 拾取 → 拖动鼠标 → 松开 F 放下
  await page.mouse.move(720, 450)
  await page.keyboard.down('f')
  await page.waitForTimeout(700)
  await shot('15_picked.png')
  await page.mouse.move(930, 360, { steps: 14 })
  await page.waitForTimeout(700)
  await shot('16_dragged.png')
  await page.keyboard.up('f')
  await page.waitForTimeout(1600)
  await shot('17_dropped.png')

  // 6. 破坏（B）
  await page.keyboard.press('b')
  await page.waitForTimeout(220)
  await shot('18_fracture_early.png')
  await page.waitForTimeout(1800)
  await shot('19_fracture_settled.png')

  // 7. 重置（R）
  await page.keyboard.press('r')
  await page.waitForTimeout(1300)
  await shot('20_reset.png')

  const state = await page.evaluate(() => {
    const e = window.__museumEngine
    return e ? { selectedId: e.selectedId, heldId: e.heldId, fractured: [...e.runtimes.values()].filter((r) => r.fractured).length } : null
  })
  logs.push(`[test] final engine state: ${JSON.stringify(state)}`)
  console.log('--- test log ---')
  for (const l of logs) console.log(l)
} catch (err) {
  console.error('[hall-e2e] ERROR:', err.message)
  logs.push(`[hall-error] ${err.message}`)
  await shot('98_hall_error.png').catch(() => {})
} finally {
  writeFileSync(resolve(OUT, 'hall-console.log'), logs.join('\n'), 'utf-8')
  await browser.close()
}
