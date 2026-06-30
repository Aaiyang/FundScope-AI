<script setup>
import { onMounted, ref } from 'vue'
import api, { errorMessage } from '../api/client'

const loading = ref(true)
const daily = ref(null)
const related = ref(null)
const impact = ref(null)
const backtest = ref(null)
const errors = ref([])

const rate = (value) => value === null || value === undefined ? '—' : `${Number(value) >= 0 ? '+' : ''}${(Number(value) * 100).toFixed(2)}%`
const pctPoint = (value) => value === null || value === undefined ? '—' : `${Number(value).toFixed(2)} 个百分点`
const impactClass = (direction) => {
  if (direction === 'positive') return 'positive'
  if (direction === 'negative') return 'negative'
  if (direction === 'mixed') return 'danger'
  return ''
}

async function loadBlock(label, request, target) {
  try {
    target.value = (await request()).data
  } catch (err) {
    errors.value.push(`${label}：${errorMessage(err)}`)
  }
}

async function loadAll() {
  loading.value = true
  errors.value = []
  await Promise.all([
    loadBlock('每日财经摘要', () => api.get('/news/daily-summary', { params: { limit_per_keyword: 3 }, timeout: 60000 }), daily),
    loadBlock('持仓相关新闻', () => api.get('/news/holding-related', { params: { limit_per_holding: 4 }, timeout: 60000 }), related),
    loadBlock('新闻影响分析', () => api.get('/news/impact-analysis', { params: { limit_per_holding: 4 }, timeout: 60000 }), impact),
    loadBlock('预估误差回测', () => api.get('/market/estimates/backtest', { params: { limit: 100 }, timeout: 60000 }), backtest),
  ])
  loading.value = false
}

onMounted(loadAll)
</script>

<template>
  <div class="page-stack news-page">
    <div class="panel news-toolbar">
      <div>
        <p class="card-label">MARKET NEWS</p>
        <h2>资讯影响与估算回测</h2>
        <p class="muted">新闻来自真实财经新闻搜索；影响方向为规则初筛，估算回测只使用系统实际保存过的盘中估算快照。</p>
      </div>
      <button class="primary-button compact" type="button" :disabled="loading" @click="loadAll">
        {{ loading ? '刷新中…' : '刷新' }}
      </button>
    </div>

    <div v-if="errors.length" class="error-list">
      <p v-for="item in errors" :key="item" class="error-box">{{ item }}</p>
    </div>

    <section class="panel">
      <div class="panel-head">
        <div><p class="card-label">DAILY BRIEF</p><h3>每日财经摘要</h3></div>
        <span v-if="daily" class="data-tag">{{ daily.summary_date }}</span>
      </div>
      <div v-if="daily?.highlights?.length" class="news-grid">
        <a
          v-for="item in daily.highlights"
          :key="item.url || item.title"
          class="news-card"
          :href="item.url"
          target="_blank"
          rel="noreferrer"
        >
          <span>{{ item.keyword }} · {{ item.show_time || '—' }}</span>
          <b>{{ item.title }}</b>
          <small :class="impactClass(item.impact?.direction)">{{ item.impact?.label }} · {{ item.media_name || '东方财富' }}</small>
        </a>
      </div>
      <div v-else class="empty-state compact">{{ daily?.summary_text || (loading ? '正在加载财经摘要…' : '暂无摘要') }}</div>
      <p v-if="daily?.notice" class="disclaimer-mini">{{ daily.notice }}</p>
    </section>

    <section class="panel">
      <div class="panel-head">
        <div><p class="card-label">HOLDING NEWS</p><h3>持仓相关新闻关联</h3></div>
        <span v-if="related" class="data-tag">{{ related.holding_count }} 只持仓</span>
      </div>
      <div v-if="related?.groups?.length" class="holding-news-list">
        <div v-for="group in related.groups" :key="group.fund_code" class="holding-news-group">
          <div>
            <b>{{ group.fund_name }}</b>
            <small>{{ group.fund_code }} · 关键词：{{ group.keywords.join(' / ') }}</small>
          </div>
          <div v-if="group.items.length" class="mini-news-list">
            <a v-for="item in group.items" :key="item.url || item.title" :href="item.url" target="_blank" rel="noreferrer">
              <span :class="impactClass(item.impact?.direction)">{{ item.impact?.label }}</span>
              <b>{{ item.title }}</b>
              <small>{{ item.show_time || '—' }} · {{ item.media_name || '东方财富' }}</small>
            </a>
          </div>
          <p v-else class="muted">暂未检索到相关新闻。</p>
        </div>
      </div>
      <div v-else class="empty-state compact">{{ loading ? '正在关联持仓新闻…' : '暂无持仓相关新闻' }}</div>
    </section>

    <section class="panel">
      <div class="panel-head">
        <div><p class="card-label">NEWS IMPACT</p><h3>新闻影响分析 Agent</h3></div>
        <span v-if="impact" class="data-tag">{{ impact.news_count }} 条新闻</span>
      </div>
      <div v-if="impact" class="impact-layout">
        <div class="impact-summary">
          <div><span>偏利好</span><b class="positive">{{ impact.direction_counts?.positive || 0 }}</b></div>
          <div><span>偏利空</span><b class="negative">{{ impact.direction_counts?.negative || 0 }}</b></div>
          <div><span>多空交织</span><b>{{ impact.direction_counts?.mixed || 0 }}</b></div>
          <div><span>中性/不确定</span><b>{{ (impact.direction_counts?.neutral || 0) + (impact.direction_counts?.uncertain || 0) }}</b></div>
        </div>
        <div class="risk-chip-list">
          <span v-for="risk in impact.risk_flags" :key="risk">{{ risk }}</span>
        </div>
        <div v-if="impact.impacted_funds?.length" class="table-wrap">
          <table>
            <thead>
              <tr><th>基金</th><th>相关新闻</th><th>偏利好</th><th>偏利空</th><th>多空交织</th><th>中性/不确定</th></tr>
            </thead>
            <tbody>
              <tr v-for="item in impact.impacted_funds" :key="item.fund_code">
                <td><b>{{ item.fund_name }}</b><small>{{ item.fund_code }}</small></td>
                <td>{{ item.news_count }}</td>
                <td class="positive">{{ item.positive }}</td>
                <td class="negative">{{ item.negative }}</td>
                <td>{{ item.mixed }}</td>
                <td>{{ item.neutral_or_uncertain }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <div v-else class="empty-state compact">{{ loading ? '正在分析新闻影响…' : '暂无新闻影响分析' }}</div>
    </section>

    <section class="panel">
      <div class="panel-head">
        <div><p class="card-label">ESTIMATE BACKTEST</p><h3>预估误差回测</h3></div>
        <span v-if="backtest" class="data-tag">样本 {{ backtest.evaluated_count }}</span>
      </div>
      <div v-if="backtest" class="backtest-grid">
        <div class="metric-card compact-card">
          <p class="card-label">平均绝对误差</p>
          <h3>{{ pctPoint(backtest.mean_absolute_error_pct) }}</h3>
          <span>{{ backtest.notice }}</span>
        </div>
        <div class="metric-card compact-card">
          <p class="card-label">方向命中率</p>
          <h3>{{ backtest.direction_accuracy === null ? '—' : `${(backtest.direction_accuracy * 100).toFixed(1)}%` }}</h3>
          <span>只统计已有正式净值的估算日</span>
        </div>
        <div class="metric-card compact-card">
          <p class="card-label">待回测样本</p>
          <h3>{{ backtest.pending_count }}</h3>
          <span>等待正式净值入库</span>
        </div>
      </div>
      <div v-if="backtest?.items?.length" class="table-wrap">
        <table>
          <thead>
            <tr><th>基金</th><th>日期</th><th>预估涨幅</th><th>实际涨幅</th><th>误差</th><th>方向</th><th>覆盖率</th></tr>
          </thead>
          <tbody>
            <tr v-for="item in backtest.items" :key="`${item.fund_code}-${item.estimate_date}`">
              <td><b>{{ item.fund_name }}</b><small>{{ item.fund_code }}</small></td>
              <td>{{ item.estimate_date }}</td>
              <td :class="item.estimated_return >= 0 ? 'positive' : 'negative'">{{ rate(item.estimated_return) }}</td>
              <td :class="item.actual_return >= 0 ? 'positive' : 'negative'">{{ rate(item.actual_return) }}</td>
              <td>{{ pctPoint(item.error_pct) }}</td>
              <td>{{ item.direction_correct ? '命中' : '未命中' }}</td>
              <td>{{ rate(item.coverage_ratio) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-else class="empty-state compact">{{ loading ? '正在加载回测…' : (backtest?.notice || '暂无回测样本') }}</div>
    </section>
  </div>
</template>
