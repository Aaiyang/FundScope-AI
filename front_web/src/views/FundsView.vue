<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import echarts from '../charts/echarts'
import api, { errorMessage } from '../api/client'
import FormModal from '../components/FormModal.vue'

const funds = ref([])
const selected = ref(null)
const navs = ref([])
const report = ref(null)
const quote = ref(null)
const estimate = ref(null)
const error = ref('')
const modalError = ref('')
const loadingReport = ref(false)
const syncing = ref(false)
const ragDocuments = ref([])
const crawlingReports = ref(false)
const reportCrawlResult = ref(null)
const reportQuestion = ref('')
const reportAnswer = ref(null)
const askingReport = ref(false)
const embeddingStatus = ref(null)

const importModalOpen = ref(false)
const importKeyword = ref('')
const importResults = ref([])
const importSearching = ref(false)

const benchmarkData = ref(null)
const selectedBenchmark = ref('')
const selectedPeriod = ref('1y')
const loadingBenchmark = ref(false)

const watchlistGroups = ref([])
const watchlistGroupId = ref('')
const watchlistModalOpen = ref(false)
const watchlistNotes = ref('')
const addingWatchlist = ref(false)
const watchlistMessage = ref('')

const chartElement = ref()
let chart

const rate = (value) => `${(Number(value || 0) * 100).toFixed(2)}%`
const metricRate = (value) => value === null || value === undefined ? '—' : `${Number(value) >= 0 ? '+' : ''}${(Number(value) * 100).toFixed(2)}%`
const navValue = (value) => value === null || value === undefined ? '—' : Number(value).toFixed(4)
const periods = [
  { value: '1m', label: '近一月', months: 1 },
  { value: '3m', label: '近三月', months: 3 },
  { value: '6m', label: '近6月', months: 6 },
  { value: '1y', label: '近一年', months: 12 },
  { value: '3y', label: '近3年', months: 36 },
]
const benchmarks = [
  { value: '', label: '不对比' },
  { value: 'csi300', label: '沪深300' },
  { value: 'chinext', label: '创业板指数' },
  { value: 'szse', label: '深证指数' },
  { value: 'sse', label: '上证指数' },
]

const reportQuestionPresets = [
  '这只基金最新季报里提示了哪些主要风险？',
  '基金经理本期怎么看市场和持仓？',
  '这只基金的前十大持仓和行业集中度如何？',
]

async function selectFund(code) {
  error.value = ''
  report.value = null
  quote.value = null
  estimate.value = null
  try {
    const [detailResponse, navResponse, quoteResponse] = await Promise.all([
      api.get(`/funds/${code}`),
      api.get(`/funds/${code}/navs`),
      api.get(`/market/funds/${code}/quote`),
    ])
    selected.value = detailResponse.data
    navs.value = navResponse.data
    quote.value = quoteResponse.data
    reportCrawlResult.value = null
    reportAnswer.value = null
    reportQuestion.value = ''
    benchmarkData.value = null
    await loadEstimate(code)
    await loadRagDocuments(code)
    if (selectedBenchmark.value) await loadBenchmark()
    await nextTick()
    drawChart()
  } catch (err) {
    error.value = errorMessage(err)
  }
}

async function loadEstimate(code = selected.value?.fund_code) {
  if (!code) return
  try {
    estimate.value = (await api.get(`/market/funds/${code}/estimate`, { timeout: 60000 })).data
  } catch (err) {
    estimate.value = {
      available: false,
      estimate_status: 'failed',
      notice: errorMessage(err),
    }
  }
}

async function loadFunds() {
  funds.value = (await api.get('/funds')).data
}

async function loadWatchlistGroups() {
  watchlistGroups.value = (await api.get('/watchlist/groups')).data
  if (!watchlistGroupId.value && watchlistGroups.value.length) {
    watchlistGroupId.value = watchlistGroups.value[0].id
  }
}

async function loadRagDocuments(code = selected.value?.fund_code) {
  if (!code) return
  try {
    ragDocuments.value = (await api.get('/rag/documents', {
      params: {
        fund_code: code,
        doc_type: 'fund_periodic_report',
        limit: 20,
      },
    })).data
  } catch (err) {
    error.value = errorMessage(err)
  }
}

async function crawlFundReports() {
  if (!selected.value || crawlingReports.value) return
  crawlingReports.value = true
  reportCrawlResult.value = null
  error.value = ''
  try {
    embeddingStatus.value = (await api.get('/rag/embedding/status', { timeout: 60000 })).data
    if (!embeddingStatus.value.ok) {
      error.value = embeddingStatus.value.error || 'Embedding 服务不可用，请先启动或修复 Ollama。'
      return
    }
    reportCrawlResult.value = (await api.post('/rag/crawl/fund-reports', {
      fund_code: selected.value.fund_code,
      pages: 3,
      per_page: 20,
      max_documents: 6,
      report_only: true,
      force_refresh: false,
    }, { timeout: 120000 })).data
    await loadRagDocuments()
  } catch (err) {
    error.value = errorMessage(err)
  } finally {
    crawlingReports.value = false
  }
}

async function askReportRag(question = reportQuestion.value) {
  const query = question.trim()
  if (!selected.value || !query || askingReport.value) return
  reportQuestion.value = query
  askingReport.value = true
  reportAnswer.value = null
  error.value = ''
  try {
    reportAnswer.value = (await api.post('/rag/answer', {
      query,
      fund_code: selected.value.fund_code,
      doc_types: ['fund_periodic_report'],
      top_k: 6,
      include_sources: true,
    }, { timeout: 120000 })).data
  } catch (err) {
    error.value = errorMessage(err)
  } finally {
    askingReport.value = false
  }
}

function openImportModal() {
  importKeyword.value = ''
  importResults.value = []
  modalError.value = ''
  importModalOpen.value = true
}

function closeImportModal() {
  if (syncing.value || importSearching.value) return
  importModalOpen.value = false
}

async function searchMarket() {
  if (!importKeyword.value.trim()) return
  importSearching.value = true
  modalError.value = ''
  try {
    importResults.value = (await api.get('/market/funds/search', {
      params: { keyword: importKeyword.value.trim(), limit: 20 },
    })).data
  } catch (err) {
    modalError.value = errorMessage(err)
  } finally {
    importSearching.value = false
  }
}

async function syncFund(code = selected.value?.fund_code) {
  if (!code) return
  syncing.value = true
  error.value = ''
  modalError.value = ''
  try {
    await api.post(`/funds/${code}/sync`, null, { params: { history_days: 1095 } })
    await loadFunds()
    importResults.value = []
    importKeyword.value = ''
    importModalOpen.value = false
    await selectFund(code)
  } catch (err) {
    const message = errorMessage(err)
    if (importModalOpen.value) modalError.value = message
    else error.value = message
  } finally {
    syncing.value = false
  }
}

function drawChart() {
  if (!chartElement.value || !navs.value.length) return
  const fundPoints = filteredFundPoints()
  if (!fundPoints.length) return
  const comparing = Boolean(selectedBenchmark.value && benchmarkData.value?.points?.length)
  const fundBase = fundPoints[0].unit_nav
  const benchmarkPoints = comparing ? filteredBenchmarkPoints(fundPoints.at(-1).nav_date) : []
  const benchmarkBase = benchmarkPoints[0]?.close

  chart?.dispose()
  chart = echarts.init(chartElement.value)
  chart.setOption({
    grid: { top: comparing ? 42 : 20, right: 18, bottom: 28, left: 55 },
    legend: {
      show: comparing,
      top: 5,
      textStyle: { color: '#625f58', fontSize: 10 },
      data: comparing
        ? [selected.value.fund_name, benchmarkData.value.benchmark_name]
        : [selected.value.fund_name],
    },
    tooltip: {
      trigger: 'axis',
      formatter(params) {
        const lines = [params[0]?.axisValueLabel || '']
        for (const item of params) {
          const suffix = comparing ? '' : ' 净值'
          lines.push(`${item.marker}${item.seriesName}：${Number(item.value[1]).toFixed(comparing ? 2 : 4)}${suffix}`)
        }
        return lines.join('<br/>')
      },
    },
    xAxis: {
      type: 'time',
      axisLine: { lineStyle: { color: '#d8d5cc' } },
      axisLabel: { color: '#8a867d', formatter: '{MM}-{dd}' },
    },
    yAxis: {
      type: 'value',
      scale: true,
      splitLine: { lineStyle: { color: '#eeece5' } },
      axisLabel: {
        color: '#8a867d',
        formatter: comparing ? (value) => value.toFixed(0) : (value) => value.toFixed(3),
      },
    },
    series: [
      {
        name: selected.value.fund_name,
        data: fundPoints.map((item) => [
          item.nav_date,
          comparing ? Number((item.unit_nav / fundBase * 100).toFixed(4)) : item.unit_nav,
        ]),
        type: 'line',
        smooth: false,
        symbol: 'none',
        lineStyle: { color: '#223a33', width: 3 },
      },
      ...(comparing && benchmarkBase ? [{
        name: benchmarkData.value.benchmark_name,
        data: benchmarkPoints.map((item) => [
          item.date,
          Number((item.close / benchmarkBase * 100).toFixed(4)),
        ]),
        type: 'line',
        smooth: false,
        symbol: 'none',
        lineStyle: { color: '#bd8145', width: 2 },
      }] : []),
    ],
  })
}

function cutoffDate() {
  if (!navs.value.length) return ''
  const latest = new Date(`${navs.value.at(-1).nav_date}T00:00:00Z`)
  const months = periods.find((item) => item.value === selectedPeriod.value)?.months || 12
  latest.setUTCMonth(latest.getUTCMonth() - months)
  return latest.toISOString().slice(0, 10)
}

function filteredFundPoints() {
  const cutoff = cutoffDate()
  return navs.value.filter((item) => item.nav_date >= cutoff)
}

function filteredBenchmarkPoints(endDate) {
  const cutoff = cutoffDate()
  return (benchmarkData.value?.points || []).filter(
    (item) => item.date >= cutoff && item.date <= endDate,
  )
}

async function loadBenchmark() {
  if (!selectedBenchmark.value) {
    benchmarkData.value = null
    return
  }
  loadingBenchmark.value = true
  try {
    benchmarkData.value = (await api.get(
      `/market/benchmarks/${selectedBenchmark.value}/history`,
      { params: { period: selectedPeriod.value } },
    )).data
  } catch (err) {
    error.value = errorMessage(err)
    benchmarkData.value = null
  } finally {
    loadingBenchmark.value = false
  }
}

async function changePeriod(period) {
  selectedPeriod.value = period
  if (selectedBenchmark.value) await loadBenchmark()
  await nextTick()
  drawChart()
}

async function changeBenchmark() {
  await loadBenchmark()
  await nextTick()
  drawChart()
}

function openWatchlistModal() {
  if (!selected.value) return
  if (!watchlistGroupId.value && watchlistGroups.value.length) {
    watchlistGroupId.value = watchlistGroups.value[0].id
  }
  watchlistNotes.value = ''
  watchlistMessage.value = ''
  modalError.value = ''
  watchlistModalOpen.value = true
}

function closeWatchlistModal() {
  if (addingWatchlist.value) return
  watchlistModalOpen.value = false
}

async function addToWatchlist() {
  if (!selected.value || !watchlistGroupId.value) return
  addingWatchlist.value = true
  watchlistMessage.value = ''
  modalError.value = ''
  try {
    await api.post(`/watchlist/groups/${watchlistGroupId.value}/funds`, {
      fund_code: selected.value.fund_code,
      notes: watchlistNotes.value,
    })
    watchlistMessage.value = '已加入自选'
    watchlistModalOpen.value = false
    await loadWatchlistGroups()
  } catch (err) {
    modalError.value = errorMessage(err)
  } finally {
    addingWatchlist.value = false
  }
}

async function generateReport() {
  loadingReport.value = true
  try {
    report.value = (await api.get(`/funds/${selected.value.fund_code}/report`)).data
  } catch (err) {
    error.value = errorMessage(err)
  } finally {
    loadingReport.value = false
  }
}

onMounted(async () => {
  try {
    await Promise.all([loadFunds(), loadWatchlistGroups()])
    if (funds.value.length) await selectFund(funds.value[0].fund_code)
  } catch (err) {
    error.value = errorMessage(err)
  }
})
onBeforeUnmount(() => chart?.dispose())
</script>

<template>
  <div class="fund-layout">
    <aside class="panel fund-list-panel">
      <div class="panel-head">
        <div>
          <p class="card-label">LOCAL UNIVERSE</p>
          <h3>基金列表</h3>
        </div>
        <button class="secondary-button compact" type="button" @click="openImportModal">导入</button>
      </div>
      <button
        v-for="fund in funds"
        :key="fund.fund_code"
        class="fund-list-item"
        :class="{ active: selected?.fund_code === fund.fund_code }"
        type="button"
        @click="selectFund(fund.fund_code)"
      >
        <span>{{ fund.fund_code }}</span>
        <b>{{ fund.fund_name }}</b>
        <small>{{ fund.fund_type }} · {{ fund.risk_level }}</small>
      </button>
    </aside>

    <div v-if="selected" class="fund-detail">
      <section class="fund-hero">
        <div>
          <span class="data-tag">{{ selected.data_source === 'eastmoney' ? '真实净值' : '演示数据' }}</span>
          <h2>{{ selected.fund_name }}</h2>
          <p>{{ selected.fund_code }} · {{ selected.fund_company }} · {{ selected.manager_name }}</p>
        </div>
        <div class="quote-group">
          <div v-if="quote?.available" class="nav-quote market">
            <span>{{ quote.market }} 场内成交价</span>
            <strong>{{ quote.price?.toFixed(4) }}</strong>
            <small :class="quote.change_rate >= 0 ? 'positive' : 'negative'">
              {{ rate(quote.change_rate) }} · {{ quote.quote_time?.slice(5, 16).replace('T', ' ') }}
            </small>
          </div>
          <div v-else-if="quote?.degraded" class="nav-quote market unavailable">
            <span>场内行情</span>
            <strong>暂不可用</strong>
            <small>正式净值不受影响</small>
          </div>
          <div class="nav-quote">
            <span>最新正式净值</span>
            <strong>{{ selected.latest_nav?.toFixed(4) }}</strong>
            <small>{{ selected.nav_date }}</small>
          </div>
        </div>
      </section>

      <section class="metric-strip">
        <div>
          <span>{{ estimate?.is_estimate === false ? '实际当日涨幅' : '预估当日涨幅' }}</span>
          <b
            v-if="estimate?.available"
            :class="Number(estimate.estimated_return || 0) >= 0 ? 'positive' : 'negative'"
          >
            {{ metricRate(estimate.estimated_return) }}
          </b>
          <b v-else>不可估算</b>
          <small>{{ estimate?.daily_return_date || estimate?.estimate_date || estimate?.estimate_status || '—' }}</small>
        </div>
        <div>
          <span>{{ estimate?.is_estimate === false ? '正式当日净值' : '预估净值' }}</span>
          <b v-if="estimate?.available && estimate?.estimated_nav !== null && estimate?.estimated_nav !== undefined">
            {{ navValue(estimate.estimated_nav) }}
          </b>
          <b v-else>不可估算</b>
          <small>基准 {{ estimate?.estimated_nav_basis_date || estimate?.latest_nav_date || '—' }}</small>
        </div>
        <div><span>样例区间收益</span><b :class="selected.sample_period_return >= 0 ? 'positive' : 'negative'">{{ rate(selected.sample_period_return) }}</b></div>
        <div><span>最大回撤</span><b class="negative">{{ rate(selected.sample_max_drawdown) }}</b></div>
        <div><span>日收益波动率</span><b>{{ rate(selected.sample_volatility) }}</b></div>
        <div><span>简化夏普</span><b>{{ selected.sample_sharpe_ratio ?? '—' }}</b></div>
        <div><span>卡玛比率</span><b>{{ selected.sample_calmar_ratio ?? '—' }}</b></div>
        <div><span>风险等级</span><b>{{ selected.risk_level }}</b></div>
      </section>
      <p v-if="estimate?.notice" class="estimate-note">
        {{ estimate.notice }}
      </p>

      <section class="panel chart-panel">
        <div class="panel-head">
          <div><p class="card-label">NAV TREND</p><h3>净值走势</h3></div>
          <div class="panel-actions">
            <span class="muted">{{ selected.data_source === 'eastmoney' ? '正式披露净值' : '当前为演示数据' }}</span>
            <button class="secondary-button compact" type="button" :disabled="!watchlistGroups.length" @click="openWatchlistModal">
              加入自选
            </button>
            <button class="primary-button compact" type="button" :disabled="syncing" @click="syncFund()">
              {{ syncing ? '同步中…' : '同步真实数据' }}
            </button>
          </div>
        </div>
        <p v-if="watchlistMessage" class="inline-success">{{ watchlistMessage }}</p>
        <div class="chart-controls">
          <div class="period-tabs" role="group" aria-label="净值区间">
            <button
              v-for="period in periods"
              :key="period.value"
              type="button"
              :class="{ active: selectedPeriod === period.value }"
              @click="changePeriod(period.value)"
            >
              {{ period.label }}
            </button>
          </div>
          <label class="benchmark-select">
            <span>对比基准</span>
            <select v-model="selectedBenchmark" :disabled="loadingBenchmark" @change="changeBenchmark">
              <option v-for="item in benchmarks" :key="item.value" :value="item.value">{{ item.label }}</option>
            </select>
          </label>
        </div>
        <p v-if="selectedBenchmark" class="chart-note">
          对比曲线按所选区间首个可用交易日归一为 100，仅用于比较累计表现。
        </p>
        <div ref="chartElement" class="line-chart"></div>
      </section>

      <section class="panel report-panel">
        <div class="panel-head">
          <div><p class="card-label">AI REPORT</p><h3>单基金分析报告</h3></div>
          <button class="primary-button compact" type="button" :disabled="loadingReport" @click="generateReport">
            {{ loadingReport ? '生成中…' : '生成报告' }}
          </button>
        </div>
        <div v-if="report" class="report-copy">{{ report.report }}</div>
        <div v-else class="empty-state">
          点击生成报告，系统将整合基金指标与本地 RAG 资料。
        </div>
      </section>
      <section class="panel rag-report-panel">
        <div class="panel-head">
          <div>
            <p class="card-label">REPORT RAG</p>
            <h3>财报抓取与问答</h3>
          </div>
          <div class="panel-actions">
            <button class="secondary-button compact" type="button" @click="loadRagDocuments()">刷新列表</button>
            <button class="primary-button compact" type="button" :disabled="crawlingReports" @click="crawlFundReports">
              {{ crawlingReports ? '抓取中…' : '抓取最新财报' }}
            </button>
          </div>
        </div>
        <p v-if="reportCrawlResult" class="success-box">
          已发现 {{ reportCrawlResult.summary.discovered }} 篇，新增 {{ reportCrawlResult.summary.ingested }} 篇，
          跳过 {{ reportCrawlResult.summary.skipped }} 篇，失败 {{ reportCrawlResult.summary.failed }} 篇。
        </p>
        <div class="rag-report-grid">
          <div class="rag-documents">
            <h4>已入库财报</h4>
            <div v-if="ragDocuments.length" class="document-list">
              <a
                v-for="doc in ragDocuments"
                :key="doc.id"
                class="document-item"
                :href="doc.source_url"
                target="_blank"
                rel="noreferrer"
              >
                <span>{{ doc.publish_date || doc.created_at?.slice(0, 10) }}</span>
                <b>{{ doc.title }}</b>
                <small>{{ doc.chunk_count }} 个切片 · {{ doc.doc_type }}</small>
              </a>
            </div>
            <div v-else class="empty-state compact">
              还没有入库财报。点击“抓取最新财报”后，系统会自动写入 RAG。
            </div>
          </div>
          <div class="rag-question-box">
            <h4>基于财报提问</h4>
            <div class="suggestion-row report-suggestions">
              <button
                v-for="question in reportQuestionPresets"
                :key="question"
                type="button"
                @click="askReportRag(question)"
              >
                {{ question }}
              </button>
            </div>
            <form class="report-question-form" @submit.prevent="askReportRag()">
              <textarea
                v-model="reportQuestion"
                rows="3"
                placeholder="例如：这只基金最新季报里有哪些风险提示？"
              ></textarea>
              <button class="primary-button" :disabled="askingReport || !reportQuestion.trim()">
                {{ askingReport ? '检索生成中…' : '基于财报回答' }}
              </button>
            </form>
            <div v-if="reportAnswer" class="rag-answer">
              <div class="report-copy">{{ reportAnswer.answer }}</div>
              <div v-if="reportAnswer.sources?.length" class="source-list">
                <b>引用来源</b>
                <p v-for="(source, index) in reportAnswer.sources" :key="source.chunk_id">
                  [{{ index + 1 }}] {{ source.title }} · 相似度 {{ source.score }}
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>
    </div>
    <p v-if="error" class="error-box">{{ error }}</p>

    <FormModal :show="importModalOpen" title="搜索并导入基金" eyebrow="FUND IMPORT" wide @close="closeImportModal">
      <div class="stack-form">
        <form class="modal-search" @submit.prevent="searchMarket">
          <input v-model.trim="importKeyword" placeholder="代码 / 名称 / 拼音" />
          <button class="primary-button compact" :disabled="importSearching">{{ importSearching ? '搜索中…' : '搜索' }}</button>
        </form>
        <p v-if="modalError" class="error-box">{{ modalError }}</p>
        <div v-if="importResults.length" class="modal-results">
          <button
            v-for="fund in importResults"
            :key="fund.fund_code"
            type="button"
            :disabled="syncing"
            @click="syncFund(fund.fund_code)"
          >
            <span>{{ fund.fund_code }}</span>
            <b>{{ fund.fund_name }}</b>
            <small>{{ fund.fund_type }} · 点击同步并导入</small>
          </button>
        </div>
        <div v-else class="empty-state compact">输入关键词后搜索真实基金目录。</div>
      </div>
    </FormModal>

    <FormModal :show="watchlistModalOpen" title="加入自选基金" eyebrow="WATCHLIST FORM" @close="closeWatchlistModal">
      <form class="stack-form" @submit.prevent="addToWatchlist">
        <label>
          目标分组
          <select v-model="watchlistGroupId" required>
            <option v-for="group in watchlistGroups" :key="group.id" :value="group.id">{{ group.name }}</option>
          </select>
        </label>
        <label>
          自选备注
          <textarea v-model="watchlistNotes" rows="3" placeholder="可选：写下加入自选的原因或观察点"></textarea>
        </label>
        <p v-if="modalError" class="error-box">{{ modalError }}</p>
        <div class="modal-actions">
          <button class="secondary-button" type="button" :disabled="addingWatchlist" @click="closeWatchlistModal">取消</button>
          <button class="primary-button" :disabled="addingWatchlist">{{ addingWatchlist ? '加入中…' : '提交' }}</button>
        </div>
      </form>
    </FormModal>
  </div>
</template>
