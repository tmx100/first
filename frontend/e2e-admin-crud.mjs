/**
 * 管理后台文物 CRUD 端到端自检（开发期）：
 *   node e2e-admin-crud.mjs
 * 流程：管理员登录 → 新增文物（填写字段 + 上传 GLB 主模型 + 上传封面）→ 保存
 *       → 列表出现新文物 → 筛选查找 → 删除 → 列表消失
 * 另外验证：普通用户登录只能进展厅，访问 /admin 被重定向到 /403
 */
import { chromium } from 'playwright-core'
import { mkdirSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'

const BASE = process.env.SMOKE_BASE || 'http://127.0.0.1:5173'
const ROOT = resolve(process.cwd(), '..')
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const OUT = resolve(ROOT, 'assets/tmp/e2e')
mkdirSync(OUT, { recursive: true })

const ADMIN_USER = process.env.SMOKE_ADMIN_USER || 'admin'
const ADMIN_PASS = process.env.SMOKE_ADMIN_PASS || 'admin123'
const USER_USER = process.env.SMOKE_USER_USER || 'visitor'
const USER_PASS = process.env.SMOKE_USER_PASS || 'user123'

const logs = []
const browser = await chromium.launch({
  executablePath: CHROME,
  headless: true,
  args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--no-sandbox'],
})

async function login(page, username, password) {
  await page.goto(`${BASE}/login`, { waitUntil: 'networkidle' })
  await page.fill('input[placeholder="请输入用户名"]', username)
  await page.fill('input[placeholder="请输入密码"]', password)
  await page.click('button:has-text("进入星骸馆")')
}

try {
  // ============ 一、管理员：新增 → 查找 → 删除 ============
  const adminCtx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
  const page = await adminCtx.newPage()
  page.on('pageerror', (e) => logs.push(`[pageerror] ${e.message}`))
  page.on('console', (m) => {
    if (m.type() === 'error') logs.push(`[console.error] ${m.text()}`)
  })
  page.on('requestfailed', (r) => logs.push(`[requestfailed] ${r.url()} :: ${r.failure()?.errorText}`))

  await login(page, ADMIN_USER, ADMIN_PASS)
  await page.waitForURL('**/admin/**', { timeout: 15000 })

  await page.goto(`${BASE}/admin/artifacts/new`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(600)

  const CODE = 'R99_E2E_TEST'
  await page.fill('input[placeholder^="如 R-02"]', CODE)
  await page.fill('input[placeholder^="展示在展厅"]', '端到端测试碑')
  await page.fill('input[placeholder^="如 核心装置"]', '测试分类')
  await page.fill('input[placeholder^="如 星历"]', '星历 9999')
  await page.fill('textarea[placeholder^="列表与信息面板"]', '自动化测试用的临时文物。')
  await page.fill('textarea[placeholder^="点击文物后信息面板"]', '第一段：用于验证后台新增、上传与删除全流程。\n\n第二段：测试结束后本条目会被删除。')

  // 上传主模型（第一个 file input 绑定 modelInput）
  const fileInputs = page.locator('input[type=file]')
  await fileInputs.nth(0).setInputFiles(resolve(ROOT, 'assets/exports/R04_prism_obelisk.glb'))
  await page.waitForFunction(() => document.querySelectorAll('.file-chip').length >= 1, null, { timeout: 30000 })
  // 上传碎片模型（第二个 file input）
  await fileInputs.nth(1).setInputFiles(resolve(ROOT, 'assets/exports/R04_prism_obelisk_fragments.glb'))
  await page.waitForFunction(() => document.querySelectorAll('.file-chip').length >= 2, null, { timeout: 30000 })
  // 上传封面（第三个 file input）
  await fileInputs.nth(2).setInputFiles(resolve(ROOT, 'assets/review/artifacts/R04_prism_obelisk_whole.png'))
  await page.waitForSelector('.cover-preview', { timeout: 30000 })
  await page.waitForTimeout(500)
  await page.screenshot({ path: resolve(OUT, '21_admin_new_filled.png') })

  // 保存
  await page.click('button:has-text("创建文物")')
  await page.waitForURL('**/admin/artifacts', { timeout: 20000 })
  await page.waitForSelector(`tr:has-text("${CODE}")`, { timeout: 15000 })
  await page.waitForTimeout(600)
  await page.screenshot({ path: resolve(OUT, '22_admin_created_row.png') })
  logs.push('[test] create artifact OK')

  // 筛选查找
  await page.fill('input[placeholder^="搜索编号"]', CODE)
  await page.click('button:has-text("查询")')
  await page.waitForTimeout(900)
  const rowCount = await page.locator('tr:has-text("R99_E2E_TEST")').count()
  logs.push(`[test] filter rows: ${rowCount}`)

  // 删除
  await page.locator(`tr:has-text("${CODE}") .el-button:has-text("删除")`).first().click()
  await page.waitForTimeout(400)
  await page.screenshot({ path: resolve(OUT, '23_admin_delete_confirm.png') })
  await page.click('button:has-text("确认删除")')
  await page.waitForTimeout(1200)
  const afterDelete = await page.locator(`tr:has-text("${CODE}")`).count()
  logs.push(`[test] rows after delete: ${afterDelete}`)
  await page.screenshot({ path: resolve(OUT, '24_admin_after_delete.png') })
  await adminCtx.close()

  // ============ 二、普通用户：仅进展厅，访问后台被拒 ============
  const userCtx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
  const up = await userCtx.newPage()
  up.on('pageerror', (e) => logs.push(`[user pageerror] ${e.message}`))

  await login(up, USER_USER, USER_PASS)
  await up.waitForURL('**/exhibition', { timeout: 20000 })
  await up.waitForFunction(() => !!window.__museumEngine && window.__museumEngine.started, null, { timeout: 90000 })
  await up.waitForTimeout(800)
  const hasAdminBtn = await up.locator('button:has-text("管理后台")').count()
  logs.push(`[test] visitor landed on /exhibition; admin entry visible: ${hasAdminBtn > 0}`)
  await up.goto(`${BASE}/admin/artifacts`, { waitUntil: 'domcontentloaded' })
  await up.waitForTimeout(800)
  logs.push(`[test] visitor visiting /admin/artifacts → ${up.url()}`)
  await up.screenshot({ path: resolve(OUT, '25_visitor_forbidden.png') })
  await userCtx.close()

  console.log('--- test log ---')
  for (const l of logs) console.log(l)
} catch (err) {
  console.error('[crud-e2e] ERROR:', err.message)
  logs.push(`[crud-error] ${err.message}`)
  console.log('--- partial log ---')
  for (const l of logs) console.log(l)
  process.exitCode = 1
} finally {
  writeFileSync(resolve(OUT, 'crud-console.log'), logs.join('\n'), 'utf-8')
  await browser.close()
}
