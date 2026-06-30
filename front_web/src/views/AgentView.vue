<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'
import api, { errorMessage } from '../api/client'
import RichMessage from '../components/RichMessage.vue'

const message = ref('')
const loading = ref(false)
const error = ref('')
const feedbackError = ref('')
const chatElement = ref()
const toolCatalog = ref([])
const agentGraph = ref(null)
const messages = ref([
  {
    role: 'assistant',
    content: '你好，我是 FundScope 研究助手。我可以汇总组合、分析基础风险、查询基金代码、检索本地报告，并生成可追溯的分析。',
    tools: [],
    sources: [],
  },
])
const suggestions = ['我的组合风险高不高？', '分析 161725', '基金经理在季报里提示了哪些风险？', '生成 110022 分析报告']
const graphNodes = computed(() => [...(agentGraph.value?.nodes || [])].sort((left, right) => (left.order || 0) - (right.order || 0)))

const agentDescriptions = {
  MemoryAgent: '读取短期会话记忆与长期用户记忆',
  IntentRecognitionAgent: '识别意图、基金代码、主题和时间范围',
  PlannerAgent: '拆解任务并决定本轮需要哪些 Agent',
  SchedulerAgent: '查询后台定时任务状态和运行记录',
  FundDataAgent: '查询基金基础信息、净值、主题和股票行情',
  PortfolioAgent: '读取用户持仓和交易记录',
  FundEstimateAgent: '估算单基金或组合当日涨跌幅',
  MarketNewsAgent: '检索市场新闻并生成每日摘要',
  NewsImpactAnalysisAgent: '关联持仓相关新闻并初筛影响方向',
  RAGResearchAgent: '检索公告、季报和本地知识库来源',
  RiskAgent: '识别组合风险和合规风险',
  ReportAgent: '调用大模型整合多 Agent 输出',
  EvaluationMonitorAgent: '检查来源、失败链路和输出合规性',
  MemoryWriteAgent: '沉淀用户关注基金、主题和偏好',
}

function agentDescription(agentName) {
  return agentDescriptions[agentName] || 'LangGraph 工作流节点'
}

async function ask(text) {
  const value = (text || message.value).trim()
  if (!value || loading.value) return
  messages.value.push({ role: 'user', content: value })
  message.value = ''
  loading.value = true; error.value = ''
  await scrollToBottom()
  try {
    const { data } = await api.post(
      '/agent/chat',
      { session_id: 'web-mvp', message: value },
      { timeout: 120000 },
    )
    messages.value.push({
      role: 'assistant', content: data.answer, intent: data.intent,
      agents: data.used_agents, tools: data.used_tools, plan: data.task_plan,
      riskFlags: data.risk_flags, sources: data.sources, traceId: data.trace_id,
      generator: data.generator, generatorError: data.generator_error,
      feedbackStatus: '',
    })
  } catch (err) { error.value = errorMessage(err) }
  finally { loading.value = false; await scrollToBottom() }
}

async function sendFeedback(item, rating, feedbackType) {
  if (!item.traceId || item.feedbackStatus === 'submitting') return
  feedbackError.value = ''
  item.feedbackStatus = 'submitting'
  try {
    await api.post('/agent/feedback', {
      trace_id: item.traceId,
      rating,
      feedback_type: feedbackType,
      comment: feedbackType === 'useful' ? '前端快捷反馈：有用' : '前端快捷反馈：需要改进',
    })
    item.feedbackStatus = feedbackType
  } catch (err) {
    item.feedbackStatus = ''
    feedbackError.value = errorMessage(err)
  }
}

async function scrollToBottom() {
  await nextTick()
  chatElement.value?.scrollTo({ top: chatElement.value.scrollHeight, behavior: 'smooth' })
}

async function loadTools() {
  try {
    const { data } = await api.get('/agent/tools')
    const tools = Array.isArray(data) ? data : (data.tools || [])
    toolCatalog.value = tools.map((tool) => ({
      ...tool,
      status: tool.status || 'available',
    }))
  } catch (err) {
    // 工具目录只是展示辅助，不影响问答主流程。
  }
}

async function loadAgentGraph() {
  try {
    agentGraph.value = (await api.get('/agent/graph')).data
  } catch (err) {
    // Agent 图只是展示辅助，不影响问答主流程。
  }
}

onMounted(() => {
  loadTools()
  loadAgentGraph()
})
</script>

<template>
  <div class="agent-layout">
    <section class="agent-main">
      <div ref="chatElement" class="chat-stream">
        <article v-for="(item, index) in messages" :key="index" class="chat-message" :class="item.role">
          <div class="chat-avatar">{{ item.role === 'assistant' ? 'F' : '你' }}</div>
          <div class="chat-bubble">
            <div class="chat-meta">{{ item.role === 'assistant' ? 'FundScope Agent' : 'You' }}<span v-if="item.intent">{{ item.intent }}</span></div>
            <RichMessage class="chat-copy" :content="item.content" />
            <div v-if="item.agents?.length" class="agent-row">
              <b>参与 Agent</b>
              <span v-for="agent in item.agents" :key="agent">{{ agent }}</span>
            </div>
            <div v-if="item.plan?.length" class="plan-list">
              <b>任务规划</b>
              <p v-for="step in item.plan" :key="`${step.step}-${step.agent}`">
                {{ step.step }}. {{ step.agent }} / {{ step.action }}
              </p>
            </div>
            <div v-if="item.tools?.length" class="tool-row">
              <span v-for="tool in item.tools" :key="tool">⌁ {{ tool }}</span>
            </div>
            <div v-if="item.riskFlags?.length" class="risk-chip-list">
              <span v-for="flag in item.riskFlags" :key="flag">风险：{{ flag }}</span>
            </div>
            <div v-if="item.sources?.length" class="source-list">
              <b>检索来源</b>
              <p v-for="(source, sourceIndex) in item.sources" :key="source.chunk_id || source.document_id">
                [{{ sourceIndex + 1 }}] {{ source.title }} · {{ source.publish_date || '未知日期' }} · 相似度 {{ source.score }}
              </p>
            </div>
            <p v-if="item.generatorError" class="generator-error">LLM：{{ item.generator }} · {{ item.generatorError }}</p>
            <div v-if="item.traceId" class="feedback-row">
              <router-link :to="`/traces?id=${item.traceId}`" class="trace-link">查看执行轨迹 →</router-link>
              <span v-if="item.feedbackStatus && item.feedbackStatus !== 'submitting'">已反馈：{{ item.feedbackStatus === 'useful' ? '有用' : '需改进' }}</span>
              <template v-else>
                <button type="button" :disabled="item.feedbackStatus === 'submitting'" @click="sendFeedback(item, 5, 'useful')">有用</button>
                <button type="button" :disabled="item.feedbackStatus === 'submitting'" @click="sendFeedback(item, 2, 'not_useful')">需改进</button>
              </template>
            </div>
          </div>
        </article>
        <article v-if="loading" class="chat-message assistant">
          <div class="chat-avatar">F</div><div class="typing"><i></i><i></i><i></i></div>
        </article>
      </div>

      <div class="chat-composer">
        <div class="suggestion-row">
          <button v-for="item in suggestions" :key="item" @click="ask(item)">{{ item }}</button>
        </div>
        <form @submit.prevent="ask()">
          <textarea v-model="message" rows="2" placeholder="输入你的基金研究问题…" @keydown.enter.exact.prevent="ask()"></textarea>
          <button class="send-button" :disabled="loading">↑</button>
        </form>
        <p v-if="error" class="error-box">{{ error }}</p>
        <p v-if="feedbackError" class="error-box">{{ feedbackError }}</p>
        <small>输出仅供学习研究，不构成投资建议。</small>
      </div>
    </section>

    <aside class="agent-side">
      <p class="card-label">WORKFLOW</p>
      <h3>当前 Agent 图</h3>
      <div v-if="graphNodes.length" class="workflow">
        <template v-for="(node, index) in graphNodes" :key="node.id">
          <div>
            <span>{{ String(index + 1).padStart(2, '0') }}</span>
            <b>{{ node.label }}</b>
            <small>{{ agentDescription(node.id) }}</small>
          </div>
          <i v-if="index < graphNodes.length - 1"></i>
        </template>
      </div>
      <div v-else class="empty-state compact dark">正在读取 LangGraph 节点…</div>
      <div class="tool-catalog" v-if="toolCatalog.length">
        <p class="card-label">TOOL CATALOG</p>
        <h4>可调用工具</h4>
        <div v-for="tool in toolCatalog" :key="tool.name" :class="['tool-catalog-item', tool.status]">
          <b>{{ tool.name }}</b>
          <small>{{ tool.description }}</small>
          <span>{{ tool.status || 'available' }}</span>
        </div>
      </div>
    </aside>
  </div>
</template>
