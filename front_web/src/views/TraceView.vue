<script setup>
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import api, { errorMessage } from '../api/client'

const route = useRoute()
const traces = ref([])
const selected = ref(null)
const error = ref('')

async function loadTraces() {
  try {
    traces.value = (await api.get('/agent/traces')).data
    const id = route.query.id || traces.value[0]?.trace_id
    if (id) await selectTrace(id)
  } catch (err) { error.value = errorMessage(err) }
}

async function selectTrace(id) {
  try { selected.value = (await api.get(`/agent/traces/${id}`)).data }
  catch (err) { error.value = errorMessage(err) }
}

onMounted(loadTraces)
</script>

<template>
  <div class="trace-layout">
    <aside class="panel trace-list">
      <div class="panel-head"><div><p class="card-label">RUN HISTORY</p><h3>执行记录</h3></div></div>
      <button v-for="trace in traces" :key="trace.trace_id" :class="{ active: selected?.trace_id === trace.trace_id }" @click="selectTrace(trace.trace_id)">
        <span>{{ trace.intent }}</span>
        <b>{{ trace.user_query }}</b>
        <small>{{ trace.latency_ms }}ms · {{ new Date(trace.created_at).toLocaleString('zh-CN') }}</small>
      </button>
      <div v-if="!traces.length" class="empty-state">发起一次 AI 问答后，这里会出现 Trace。</div>
    </aside>

    <section v-if="selected" class="trace-detail">
      <div class="trace-summary">
        <div><p class="card-label">TRACE ID</p><code>{{ selected.trace_id }}</code></div>
        <div><span>意图</span><b>{{ selected.intent }}</b></div>
        <div><span>总耗时</span><b>{{ selected.latency_ms }} ms</b></div>
        <div><span>状态</span><b class="positive">{{ selected.status }}</b></div>
      </div>
      <div class="trace-summary trace-summary-wide">
        <div>
          <span>参与 Agent</span>
          <b>{{ selected.used_agents?.length || 0 }} 个</b>
          <small>{{ selected.used_agents?.join(' → ') }}</small>
        </div>
        <div>
          <span>调用工具</span>
          <b>{{ selected.used_tools?.length || 0 }} 个</b>
          <small>{{ selected.used_tools?.join('、') || '无' }}</small>
        </div>
        <div>
          <span>RAG 来源</span>
          <b>{{ selected.source_count || 0 }} 条</b>
          <small>来源片段已记录在 RAGResearchAgent 节点</small>
        </div>
      </div>
      <section class="panel">
        <div class="panel-head"><div><p class="card-label">USER QUERY</p><h3>{{ selected.user_query }}</h3></div></div>
        <div class="trace-steps">
          <article v-for="(step, index) in selected.steps" :key="`${step.node}-${index}`" class="trace-step">
            <div class="step-index">{{ String(index + 1).padStart(2, '0') }}</div>
            <div class="step-line"></div>
            <div class="step-card">
              <div><b>{{ step.node }}</b><span>{{ step.latency_ms }} ms</span></div>
              <p v-if="step.tool_name">Tool: {{ step.tool_name }}</p>
              <p v-if="step.error_message" class="negative">Error: {{ step.error_message }}</p>
              <details>
                <summary>输入</summary>
                <pre>{{ JSON.stringify(step.input, null, 2) }}</pre>
              </details>
              <details open>
                <summary>输出</summary>
                <pre>{{ JSON.stringify(step.output, null, 2) }}</pre>
              </details>
            </div>
          </article>
        </div>
      </section>
      <section class="panel">
        <div class="panel-head"><div><p class="card-label">FINAL OUTPUT</p><h3>最终回答</h3></div></div>
        <div class="report-copy">{{ selected.final_answer }}</div>
      </section>
      <section class="panel">
        <div class="panel-head">
          <div><p class="card-label">USER FEEDBACK</p><h3>用户反馈</h3></div>
          <span class="data-tag">{{ selected.feedback?.length || 0 }} 条</span>
        </div>
        <div v-if="selected.feedback?.length" class="feedback-list">
          <div v-for="item in selected.feedback" :key="item.id" class="feedback-item">
            <b>{{ item.feedback_type }} · {{ item.rating }} 分</b>
            <span>{{ new Date(item.created_at).toLocaleString('zh-CN') }}</span>
            <p>{{ item.comment || '无备注' }}</p>
          </div>
        </div>
        <div v-else class="empty-state compact">这个 Trace 暂无用户反馈。</div>
      </section>
    </section>
    <p v-if="error" class="error-box">{{ error }}</p>
  </div>
</template>
