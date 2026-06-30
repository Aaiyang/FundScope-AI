<script setup>
import { computed, onMounted, ref } from 'vue'
import api, { errorMessage } from '../api/client'

const loading = ref(true)
const runningJob = ref('')
const error = ref('')
const status = ref(null)
const runs = ref([])
const notifications = ref([])
const runResult = ref(null)
const selectedJob = ref('')

const jobLabels = {
  daily_finance_news_summary: '每日财经摘要',
  daily_portfolio_estimate: '15:30 组合预估盈亏',
  daily_official_nav_update: '21:00 正式净值更新',
  major_announcement_scan: '重大公告扫描',
}

const jobRows = computed(() => Object.entries(status.value?.jobs || {}).map(([name, schedule]) => ({
  name,
  label: jobLabels[name] || name,
  schedule,
})))
const filteredRuns = computed(() => selectedJob.value ? runs.value.filter((item) => item.job_name === selectedJob.value) : runs.value)
const unreadCount = computed(() => notifications.value.filter((item) => !item.is_read).length)

function severityClass(severity) {
  if (severity === 'high' || severity === 'error') return 'negative'
  if (severity === 'medium' || severity === 'warning') return 'danger'
  return 'positive'
}

function statusClass(value) {
  if (value === 'success' || value === 'completed') return 'positive'
  if (value === 'failed') return 'negative'
  if (value === 'partial') return 'danger'
  return ''
}

async function loadAll() {
  loading.value = true
  error.value = ''
  try {
    const [statusResponse, runsResponse, notificationsResponse] = await Promise.all([
      api.get('/scheduler/status'),
      api.get('/scheduler/runs', { params: { limit: 100 } }),
      api.get('/notifications', { params: { limit: 100 } }),
    ])
    status.value = statusResponse.data
    runs.value = runsResponse.data
    notifications.value = notificationsResponse.data
  } catch (err) {
    error.value = errorMessage(err)
  } finally {
    loading.value = false
  }
}

async function runJob(jobName) {
  if (runningJob.value) return
  runningJob.value = jobName
  runResult.value = null
  error.value = ''
  try {
    runResult.value = (await api.post(`/scheduler/jobs/${jobName}/run`, null, { timeout: 120000 })).data
    await loadAll()
  } catch (err) {
    error.value = errorMessage(err)
  } finally {
    runningJob.value = ''
  }
}

async function markRead(item) {
  if (item.is_read) return
  try {
    const updated = (await api.post(`/notifications/${item.id}/read`)).data
    notifications.value = notifications.value.map((current) => current.id === item.id ? updated : current)
  } catch (err) {
    error.value = errorMessage(err)
  }
}

async function markAllRead() {
  try {
    await api.post('/notifications/read-all')
    notifications.value = notifications.value.map((item) => ({ ...item, is_read: true }))
  } catch (err) {
    error.value = errorMessage(err)
  }
}

onMounted(loadAll)
</script>

<template>
  <div class="page-stack task-page">
    <section class="panel news-toolbar">
      <div>
        <p class="card-label">SCHEDULER & NOTIFICATIONS</p>
        <h2>任务与提醒中心</h2>
        <p class="muted">查看后台自动任务状态、运行记录和持仓相关提醒。手动触发会调用真实后端任务，不使用替代任务。</p>
      </div>
      <button class="primary-button compact" type="button" :disabled="loading" @click="loadAll">
        {{ loading ? '刷新中…' : '刷新' }}
      </button>
    </section>

    <div v-if="loading" class="loading-state">正在读取任务和提醒…</div>
    <p v-else-if="error" class="error-box">{{ error }}</p>

    <template v-else>
      <section class="monitor-grid">
        <div class="metric-card compact-card">
          <p class="card-label">SCHEDULER</p>
          <h3 :class="status?.running ? 'positive' : 'negative'">{{ status?.running ? '运行中' : '未运行' }}</h3>
          <span>{{ status?.enabled ? '已启用' : '已禁用' }} · {{ status?.timezone }}</span>
        </div>
        <div class="metric-card compact-card">
          <p class="card-label">JOB COUNT</p>
          <h3>{{ jobRows.length }}</h3>
          <span>已注册后台任务</span>
        </div>
        <div class="metric-card compact-card">
          <p class="card-label">RUNS</p>
          <h3>{{ runs.length }}</h3>
          <span>最近运行记录</span>
        </div>
        <div class="metric-card compact-card">
          <p class="card-label">UNREAD</p>
          <h3 :class="unreadCount ? 'negative' : 'positive'">{{ unreadCount }}</h3>
          <span>未读提醒</span>
        </div>
        <div class="metric-card compact-card">
          <p class="card-label">ANN SCAN</p>
          <h3>{{ status?.last_announcement_scan_at ? '已扫描' : '待扫描' }}</h3>
          <span>{{ status?.last_announcement_scan_at || '暂无扫描时间' }}</span>
        </div>
        <div class="metric-card compact-card">
          <p class="card-label">MANUAL RUN</p>
          <h3>{{ runningJob ? '执行中' : '就绪' }}</h3>
          <span>支持立即触发任务</span>
        </div>
      </section>

      <section class="panel">
        <div class="panel-head">
          <div><p class="card-label">SCHEDULED JOBS</p><h3>后台任务</h3></div>
          <span class="data-tag">{{ status?.enabled ? 'enabled' : 'disabled' }}</span>
        </div>
        <div class="job-grid">
          <article v-for="job in jobRows" :key="job.name" class="job-card">
            <span>{{ job.name }}</span>
            <b>{{ job.label }}</b>
            <small>计划：{{ job.schedule }}</small>
            <button class="primary-button compact" type="button" :disabled="Boolean(runningJob)" @click="runJob(job.name)">
              {{ runningJob === job.name ? '执行中…' : '立即执行' }}
            </button>
          </article>
        </div>
        <pre v-if="runResult" class="json-preview">{{ JSON.stringify(runResult, null, 2) }}</pre>
      </section>

      <section class="panel">
        <div class="panel-head">
          <div><p class="card-label">JOB RUNS</p><h3>运行记录</h3></div>
          <select v-model="selectedJob" class="compact-select">
            <option value="">全部任务</option>
            <option v-for="job in jobRows" :key="job.name" :value="job.name">{{ job.label }}</option>
          </select>
        </div>
        <div v-if="filteredRuns.length" class="table-wrap">
          <table>
            <thead>
              <tr><th>任务</th><th>运行日期</th><th>状态</th><th>开始</th><th>结束</th><th>错误</th></tr>
            </thead>
            <tbody>
              <tr v-for="item in filteredRuns" :key="item.id">
                <td><b>{{ jobLabels[item.job_name] || item.job_name }}</b><small>{{ item.job_name }}</small></td>
                <td>{{ item.run_date }}</td>
                <td :class="statusClass(item.status)">{{ item.status }}</td>
                <td>{{ item.started_at ? new Date(item.started_at).toLocaleString('zh-CN') : '—' }}</td>
                <td>{{ item.finished_at ? new Date(item.finished_at).toLocaleString('zh-CN') : '—' }}</td>
                <td>{{ item.error_message || '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-else class="empty-state compact">暂无运行记录。</div>
      </section>

      <section class="panel">
        <div class="panel-head">
          <div><p class="card-label">NOTIFICATIONS</p><h3>用户提醒</h3></div>
          <button class="secondary-button compact" type="button" :disabled="!unreadCount" @click="markAllRead">全部已读</button>
        </div>
        <div v-if="notifications.length" class="notification-list">
          <article v-for="item in notifications" :key="item.id" :class="['notification-card', { unread: !item.is_read }]">
            <div>
              <span :class="severityClass(item.severity)">{{ item.severity }}</span>
              <b>{{ item.title }}</b>
              <small>{{ item.notification_type }} · {{ item.created_at ? new Date(item.created_at).toLocaleString('zh-CN') : '—' }}</small>
            </div>
            <p>{{ item.content }}</p>
            <div class="notification-actions">
              <a v-if="item.related_url" :href="item.related_url" target="_blank" rel="noreferrer">查看来源</a>
              <span v-if="item.related_fund_code">{{ item.related_fund_name || item.related_fund_code }}</span>
              <button v-if="!item.is_read" type="button" @click="markRead(item)">标记已读</button>
            </div>
          </article>
        </div>
        <div v-else class="empty-state compact">暂无提醒。</div>
      </section>
    </template>
  </div>
</template>
