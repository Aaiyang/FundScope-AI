<script setup>
import { computed, onMounted, ref } from 'vue'
import api, { errorMessage } from '../api/client'

const loading = ref(true)
const error = ref('')
const summary = ref(null)
const graph = ref(null)
const limit = ref(200)

const agentRows = computed(() => sortCounter(summary.value?.agent_counts))
const toolRows = computed(() => sortCounter(summary.value?.tool_counts))
const graphNodes = computed(() => [...(graph.value?.nodes || [])].sort((left, right) => (left.order || 0) - (right.order || 0)))
const recentFailures = computed(() => summary.value?.recent_failures || [])

function sortCounter(counter = {}) {
  return Object.entries(counter)
    .map(([name, count]) => ({ name, count }))
    .sort((left, right) => right.count - left.count || left.name.localeCompare(right.name))
}

function countRatio(count, rows) {
  const max = Math.max(...rows.map((item) => item.count), 1)
  return `${Math.max(6, Math.round((count / max) * 100))}%`
}

function statusClass(value) {
  if (value === 'completed' || value === 'success') return 'positive'
  if (value === 'failed' || value === 'llm_failed' || value === 'attention') return 'negative'
  return ''
}

async function loadMonitor() {
  loading.value = true
  error.value = ''
  try {
    const [summaryResponse, graphResponse] = await Promise.all([
      api.get('/agent/monitor/summary', { params: { limit: limit.value } }),
      api.get('/agent/graph'),
    ])
    summary.value = summaryResponse.data
    graph.value = graphResponse.data
  } catch (err) {
    error.value = errorMessage(err)
  } finally {
    loading.value = false
  }
}

onMounted(loadMonitor)
</script>

<template>
  <div class="page-stack monitor-page">
    <section class="panel news-toolbar">
      <div>
        <p class="card-label">AGENT OBSERVABILITY</p>
        <h2>Agent 监控 Dashboard</h2>
        <p class="muted">展示最近 Trace 的 Agent/Tool 调用、失败链路、RAG 空来源、大模型失败和用户反馈。</p>
      </div>
      <button class="primary-button compact" type="button" :disabled="loading" @click="loadMonitor">
        {{ loading ? '刷新中…' : '刷新' }}
      </button>
    </section>

    <div v-if="loading" class="loading-state">正在读取 Agent 监控数据…</div>
    <p v-else-if="error" class="error-box">{{ error }}</p>

    <template v-else-if="summary">
      <section class="monitor-grid">
        <div class="metric-card compact-card">
          <p class="card-label">TRACE COUNT</p>
          <h3>{{ summary.trace_count }}</h3>
          <span>最近 {{ limit }} 条执行记录</span>
        </div>
        <div class="metric-card compact-card">
          <p class="card-label">COMPLETED</p>
          <h3 class="positive">{{ summary.completed_count }}</h3>
          <span>失败 {{ summary.failed_count }} 条</span>
        </div>
        <div class="metric-card compact-card">
          <p class="card-label">AVG LATENCY</p>
          <h3>{{ summary.avg_latency_ms }}ms</h3>
          <span>端到端平均耗时</span>
        </div>
        <div class="metric-card compact-card">
          <p class="card-label">LLM FAILED</p>
          <h3 :class="summary.report_llm_failed_count ? 'negative' : 'positive'">{{ summary.report_llm_failed_count }}</h3>
          <span>ReportAgent 大模型失败次数</span>
        </div>
        <div class="metric-card compact-card">
          <p class="card-label">RAG EMPTY</p>
          <h3 :class="summary.rag_no_source_count ? 'negative' : 'positive'">{{ summary.rag_no_source_count }}</h3>
          <span>需要 RAG 但无来源</span>
        </div>
        <div class="metric-card compact-card">
          <p class="card-label">FEEDBACK</p>
          <h3>{{ summary.avg_rating ?? '—' }}</h3>
          <span>{{ summary.feedback_count }} 条用户反馈</span>
        </div>
      </section>

      <section class="monitor-columns">
        <div class="panel">
          <div class="panel-head">
            <div><p class="card-label">LANGGRAPH</p><h3>当前工作流节点</h3></div>
            <span class="data-tag">{{ graphNodes.length }} 个节点</span>
          </div>
          <div class="graph-mini">
            <template v-for="(node, index) in graphNodes" :key="node.id">
              <div>
                <span>{{ String(index + 1).padStart(2, '0') }}</span>
                <b>{{ node.label }}</b>
              </div>
              <i v-if="index < graphNodes.length - 1"></i>
            </template>
          </div>
          <p class="disclaimer-mini">{{ graph?.note }}</p>
        </div>

        <div class="panel">
          <div class="panel-head">
            <div><p class="card-label">QUALITY CHECK</p><h3>质量风险统计</h3></div>
          </div>
          <div class="impact-summary">
            <div><span>失败/空结果</span><b :class="summary.tool_or_agent_failure_count ? 'negative' : 'positive'">{{ summary.tool_or_agent_failure_count }}</b></div>
            <div><span>监控关注</span><b :class="summary.monitor_attention_count ? 'negative' : 'positive'">{{ summary.monitor_attention_count }}</b></div>
            <div><span>LLM 失败</span><b :class="summary.report_llm_failed_count ? 'negative' : 'positive'">{{ summary.report_llm_failed_count }}</b></div>
            <div><span>RAG 无来源</span><b :class="summary.rag_no_source_count ? 'negative' : 'positive'">{{ summary.rag_no_source_count }}</b></div>
          </div>
        </div>
      </section>

      <section class="monitor-columns">
        <div class="panel">
          <div class="panel-head"><div><p class="card-label">AGENT USAGE</p><h3>Agent 调用次数</h3></div></div>
          <div v-if="agentRows.length" class="bar-list">
            <div v-for="item in agentRows" :key="item.name">
              <span>{{ item.name }}</span>
              <i><b :style="{ width: countRatio(item.count, agentRows) }"></b></i>
              <strong>{{ item.count }}</strong>
            </div>
          </div>
          <div v-else class="empty-state compact">暂无 Agent 调用记录。</div>
        </div>

        <div class="panel">
          <div class="panel-head"><div><p class="card-label">TOOL USAGE</p><h3>Tool 调用次数</h3></div></div>
          <div v-if="toolRows.length" class="bar-list">
            <div v-for="item in toolRows" :key="item.name">
              <span>{{ item.name }}</span>
              <i><b :style="{ width: countRatio(item.count, toolRows) }"></b></i>
              <strong>{{ item.count }}</strong>
            </div>
          </div>
          <div v-else class="empty-state compact">暂无 Tool 调用记录。</div>
        </div>
      </section>

      <section class="panel">
        <div class="panel-head">
          <div><p class="card-label">RECENT FAILURES</p><h3>最近失败或关注项</h3></div>
          <div class="panel-actions">
            <select v-model.number="limit" class="compact-select" @change="loadMonitor">
              <option :value="50">最近 50</option>
              <option :value="100">最近 100</option>
              <option :value="200">最近 200</option>
              <option :value="500">最近 500</option>
            </select>
            <router-link to="/traces" class="text-link">查看 Trace →</router-link>
          </div>
        </div>
        <div v-if="recentFailures.length" class="table-wrap">
          <table>
            <thead>
              <tr><th>Trace</th><th>Agent</th><th>状态</th><th>错误信息</th></tr>
            </thead>
            <tbody>
              <tr v-for="item in recentFailures" :key="`${item.trace_id}-${item.agent}-${item.status}-${item.error_message}`">
                <td><router-link class="text-link" :to="`/traces?id=${item.trace_id}`">{{ item.trace_id }}</router-link></td>
                <td>{{ item.agent }}</td>
                <td :class="statusClass(item.status)">{{ item.status || 'error' }}</td>
                <td>{{ item.error_message || '状态为空或无可用结果' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-else class="empty-state compact">最近没有失败或监控关注项，挺清爽。</div>
      </section>
    </template>
  </div>
</template>
