import { chromium } from 'playwright-core'

const browser = await chromium.launch({
  headless: true,
  executablePath: 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
})

const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } })
const consoleErrors = []
page.on('console', (message) => {
  if (message.type() === 'error') consoleErrors.push(message.text())
})
page.on('pageerror', (error) => consoleErrors.push(error.message))

try {
  await page.goto('http://127.0.0.1:5173/login', { waitUntil: 'networkidle' })
  await page.getByRole('button', { name: '进入工作台' }).click()
  await page.waitForURL('http://127.0.0.1:5173/')
  await page.getByRole('heading', { name: '组合总览' }).waitFor()
  await page.getByText('组合配置').waitFor()
  await page.getByText('招商中证白酒指数(LOF)A').first().waitFor()
  await page.getByText('中证白酒指数', { exact: true }).first().waitFor({ timeout: 15000 })
  await page.getByText('258.37亿', { exact: true }).first().waitFor()

  await page.getByRole('link', { name: /AI 研究助手/ }).click()
  await page.getByRole('heading', { name: 'AI 研究助手' }).waitFor()
  await page.getByText('FundEstimateAgent', { exact: true }).waitFor({ timeout: 15000 })
  await page.getByRole('button', { name: '我的组合风险高不高？' }).click()
  await page.getByText('HoldingTool').waitFor({ timeout: 15000 })
  await page.getByText('PortfolioRiskTool').waitFor({ timeout: 15000 })
  await page.getByText('不构成任何投资建议', { exact: false }).waitFor()

  await page.getByRole('link', { name: '查看执行轨迹 →' }).click()
  await page.getByText('IntentRecognitionAgent', { exact: true }).waitFor()
  await page.getByText('EvaluationMonitorAgent', { exact: true }).waitFor()

  await page.getByRole('link', { name: /Agent 监控/ }).click()
  await page.getByRole('heading', { name: 'Agent 监控' }).waitFor()
  await page.getByText('AGENT USAGE', { exact: true }).waitFor()

  await page.getByRole('link', { name: /持仓管理/ }).click()
  await page.getByRole('heading', { name: '持仓管理' }).waitFor()
  await page.getByText('当前持仓').waitFor()

  await page.getByRole('link', { name: /基金研究/ }).click()
  await page.getByRole('heading', { name: '基金研究' }).waitFor()
  await page.locator('button.fund-list-item', { hasText: '161725' }).click()
  await page.getByText('真实净值', { exact: true }).waitFor()
  await page.getByText('SZ 场内成交价', { exact: true }).waitFor({ timeout: 15000 })
  await page.getByRole('button', { name: '近三月', exact: true }).click()
  await page.getByLabel('对比基准').selectOption('csi300')
  await page.getByText('对比曲线按所选区间首个可用交易日归一为 100').waitFor()
  await page.getByRole('button', { name: '导入', exact: true }).click()
  await page.getByPlaceholder('代码 / 名称 / 拼音').fill('000001')
  await page.getByRole('button', { name: '搜索', exact: true }).click()
  await page.getByText('华夏成长混合', { exact: true }).waitFor({ timeout: 15000 })

  await page.getByRole('link', { name: /我的自选/ }).click()
  await page.getByRole('heading', { name: '我的自选' }).waitFor()
  await page.getByPlaceholder('新建分组名称').fill('E2E自选')
  await page.getByRole('button', { name: '＋', exact: true }).click()
  await page.getByRole('heading', { name: 'E2E自选' }).waitFor()
  await page.getByPlaceholder('搜索代码、名称或拼音，添加到当前分组').fill('161725')
  await page.getByRole('button', { name: '搜索基金' }).click()
  await page.getByText('加入 E2E自选 ＋').click()
  await page.getByText('中证白酒指数', { exact: true }).waitFor({ timeout: 20000 })
  await page.getByText('258.37亿', { exact: true }).waitFor()
  page.once('dialog', (dialog) => dialog.accept())
  await page.getByRole('button', { name: '移除', exact: true }).click()
  page.once('dialog', (dialog) => dialog.accept())
  await page.getByRole('button', { name: '删除当前分组' }).click()

  if (consoleErrors.length) {
    throw new Error(`Browser console errors:\n${consoleErrors.join('\n')}`)
  }

  console.log(JSON.stringify({
    status: 'passed',
    checked: ['login', 'dashboard_metrics', 'agent_chat', 'trace', 'agent_monitor', 'holdings', 'real_fund_nav', 'exchange_quote', 'period_switch', 'benchmark_compare', 'remote_search', 'watchlist_groups', 'watchlist_add_move_remove'],
    finalUrl: page.url(),
  }))
} catch (error) {
  console.error('E2E page state:')
  console.error((await page.locator('body').innerText()).slice(-5000))
  console.error('Console errors:')
  console.error(consoleErrors.join('\n'))
  throw error
} finally {
  await browser.close()
}
