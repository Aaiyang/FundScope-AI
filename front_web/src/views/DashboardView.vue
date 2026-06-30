<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import echarts from '../charts/echarts'
import { usePortfolio } from '../composables/usePortfolio'
import { errorMessage } from '../api/client'

const { summary, loadSummary } = usePortfolio()
const loading = ref(true)
const error = ref('')
const chartElement = ref()
let chart

const money = (value) => `¥${Number(value || 0).toLocaleString('zh-CN', { minimumFractionDigits: 2 })}`
const rate = (value) => `${(Number(value || 0) * 100).toFixed(2)}%`
const metricRate = (value) => value === null || value === undefined ? '—' : `${value >= 0 ? '+' : ''}${(value * 100).toFixed(2)}%`
const fundSize = (value) => value === null || value === undefined ? '—' : `${Number(value).toFixed(2)}亿`
const hhiScore = (value) => value === null || value === undefined ? '—' : Number(value).toFixed(3)
const dayReturnValue = (holding) => holding.estimated_return_today ?? holding.daily_return
const dayReturnDate = (holding) => holding.estimate_date || holding.daily_return_date || holding.nav_date || '—'
const dayReturnLabel = (holding) => {
  if (holding.estimate_status === 'estimated') return '预估'
  if (holding.estimate_status === 'actual_nav_available') return '实际'
  return ''
}
const profitClass = computed(() => Number(summary.value?.total_profit || 0) >= 0 ? 'positive' : 'negative')
const estimateProfitClass = computed(() => Number(summary.value?.estimated_profit || 0) >= 0 ? 'positive' : 'negative')

function drawChart() {
  if (!chartElement.value || !summary.value) return
  chart = echarts.init(chartElement.value)
  chart.setOption({
    tooltip: { trigger: 'item', formatter: '{b}<br/>¥{c} · {d}%' },
    color: ['#223a33', '#c68f4d', '#7c9a8d', '#d9c7a8', '#78909c'],
    series: [{
      type: 'pie',
      radius: ['58%', '82%'],
      center: ['50%', '50%'],
      label: { show: false },
      itemStyle: { borderColor: '#f7f5ef', borderWidth: 4, borderRadius: 5 },
      data: summary.value.holdings.map((item) => ({ value: item.market_value, name: item.fund_name })),
    }],
  })
}

function resize() { chart?.resize() }

onMounted(async () => {
  try {
    await loadSummary()
    await nextTick()
    drawChart()
    addEventListener('resize', resize)
  } catch (err) {
    error.value = errorMessage(err)
  } finally {
    loading.value = false
  }
})
onBeforeUnmount(() => {
  removeEventListener('resize', resize)
  chart?.dispose()
})
</script>

<template>
  <div v-if="loading" class="loading-state">正在汇总组合数据…</div>
  <div v-else-if="error" class="error-box">{{ error }}</div>
  <div v-else-if="summary" class="dashboard-grid">
    <section class="hero-card">
      <div>
        <p class="card-label">PORTFOLIO VALUE</p>
        <h2>{{ money(summary.total_market_value) }}</h2>
        <p class="muted">{{ summary.portfolio.name }} · {{ summary.holding_count }} 只基金</p>
      </div>
      <div class="hero-profit" :class="profitClass">
        <span>累计收益</span>
        <strong>{{ summary.total_profit >= 0 ? '+' : '' }}{{ money(summary.total_profit) }}</strong>
        <b>{{ summary.total_return_rate >= 0 ? '↑' : '↓' }} {{ rate(Math.abs(summary.total_return_rate)) }}</b>
      </div>
    </section>

    <section class="metric-card">
      <p class="card-label">持仓成本</p>
      <h3>{{ money(summary.total_cost) }}</h3>
      <span>当前剩余成本</span>
    </section>
    <section class="metric-card">
      <p class="card-label">浮动盈亏</p>
      <h3 :class="summary.floating_profit >= 0 ? 'positive' : 'negative'">{{ money(summary.floating_profit) }}</h3>
      <span>{{ summary.live_data ? '按最新正式净值计算' : '含演示净值数据' }}</span>
    </section>
    <section class="metric-card">
      <p class="card-label">预估收益</p>
      <h3 v-if="summary.estimated_profit !== null && summary.estimated_profit !== undefined" :class="estimateProfitClass">
        {{ summary.estimated_profit >= 0 ? '+' : '' }}{{ money(summary.estimated_profit) }}
      </h3>
      <h3 v-else>不可估算</h3>
      <span>{{ summary.estimate_date || '—' }} · {{ summary.estimate_notice || '等待交易时段或正式净值' }}</span>
    </section>

    <section class="panel contribution-panel">
      <div class="panel-head">
        <div><p class="card-label">CONTRIBUTION</p><h3>收益贡献与集中度</h3></div>
        <span class="data-tag">{{ summary.contribution_summary?.position_hhi_level || '—' }}</span>
      </div>
      <div class="contribution-grid">
        <div>
          <span>最大贡献</span>
          <b :class="(summary.contribution_summary?.top_profit_fund?.profit || 0) >= 0 ? 'positive' : 'negative'">
            {{ summary.contribution_summary?.top_profit_fund?.fund_name || '—' }}
          </b>
          <small>{{ money(summary.contribution_summary?.top_profit_fund?.profit) }}</small>
        </div>
        <div>
          <span>最大拖累</span>
          <b :class="(summary.contribution_summary?.worst_profit_fund?.profit || 0) >= 0 ? 'positive' : 'negative'">
            {{ summary.contribution_summary?.worst_profit_fund?.fund_name || '—' }}
          </b>
          <small>{{ money(summary.contribution_summary?.worst_profit_fund?.profit) }}</small>
        </div>
        <div>
          <span>仓位 HHI</span>
          <b>{{ hhiScore(summary.contribution_summary?.position_hhi) }}</b>
          <small>{{ summary.contribution_summary?.basis || '基于当前市值占比' }}</small>
        </div>
      </div>
    </section>

    <section class="panel allocation-panel">
      <div class="panel-head">
        <div><p class="card-label">ALLOCATION</p><h3>组合配置</h3></div>
        <span class="data-tag">{{ summary.live_data ? '真实净值' : '含演示数据' }}</span>
      </div>
      <div class="allocation-body">
        <div ref="chartElement" class="donut-chart"></div>
        <div class="legend-list">
          <div v-for="holding in summary.holdings" :key="holding.id" class="legend-row">
            <span class="legend-name">{{ holding.fund_name }}</span>
            <b>{{ rate(holding.position_ratio) }}</b>
            <small>{{ money(holding.market_value) }}</small>
          </div>
        </div>
      </div>
    </section>

    <section class="panel risk-panel">
      <div class="panel-head">
        <div><p class="card-label">RISK MONITOR</p><h3>组合风险雷达</h3></div>
        <router-link to="/agent" class="text-link">深入分析 →</router-link>
      </div>
      <div v-for="(risk, index) in summary.risk_flags" :key="risk" class="risk-item">
        <div class="risk-number">0{{ index + 1 }}</div>
        <div><b>{{ risk }}</b><p>基于当前仓位和基础集中度规则识别</p></div>
      </div>
      <div class="disclaimer-mini">{{ summary.data_notice }}</div>
    </section>

    <section class="panel holdings-panel">
      <div class="panel-head">
        <div><p class="card-label">POSITIONS</p><h3>主要持仓</h3></div>
        <router-link to="/holdings" class="text-link">管理持仓 →</router-link>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>基金</th><th>最新净值</th><th>当日涨幅</th>
              <th>本周</th><th>本月</th><th>近一年</th><th>近三年</th>
              <th>基金规模</th><th>市值</th><th>收益</th><th>仓位</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="holding in summary.holdings" :key="holding.id">
              <td><b>{{ holding.fund_name }}</b><small>{{ holding.fund_code }}</small></td>
              <td>{{ holding.latest_nav.toFixed(4) }}<small>{{ holding.nav_date }}</small></td>
              <td :class="dayReturnValue(holding) >= 0 ? 'positive' : 'negative'">
                {{ metricRate(dayReturnValue(holding)) }}
                <small>{{ dayReturnDate(holding) }} {{ dayReturnLabel(holding) }}</small>
              </td>
              <td :class="holding.week_return >= 0 ? 'positive' : 'negative'">{{ metricRate(holding.week_return) }}</td>
              <td :class="holding.month_return >= 0 ? 'positive' : 'negative'">{{ metricRate(holding.month_return) }}</td>
              <td :class="holding.one_year_return >= 0 ? 'positive' : 'negative'">{{ metricRate(holding.one_year_return) }}</td>
              <td :class="holding.three_year_return >= 0 ? 'positive' : 'negative'">{{ metricRate(holding.three_year_return) }}</td>
              <td>{{ fundSize(holding.fund_size) }}<small>{{ holding.scale_date || '' }}</small></td>
              <td>{{ money(holding.market_value) }}</td>
              <td :class="holding.profit >= 0 ? 'positive' : 'negative'">{{ money(holding.profit) }}<small>{{ rate(holding.return_rate) }}</small></td>
              <td>{{ rate(holding.position_ratio) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>
